import { describe, expect, it, vi } from 'vitest'

import { resolveApiConfig } from '@/config/env'
import { installMockApi, MockNetworkError, readJsonBody } from '@/test/mockApi'

import { apiClient } from './client'
import { ApiError } from './errors'
import { subscribeToUnauthorized } from './interceptors'
import { tokenStorage } from './tokenStorage'

async function captureError(request: Promise<unknown>): Promise<ApiError> {
  try {
    await request
  } catch (error) {
    expect(error).toBeInstanceOf(ApiError)
    return error as ApiError
  }
  throw new Error('Expected the request to reject')
}

describe('API configuration', () => {
  it('uses documented defaults and normalises environment overrides', () => {
    expect(resolveApiConfig({})).toEqual({
      baseUrl: '/api/v1',
      timeoutMs: 15000,
    })
    expect(
      resolveApiConfig({
        VITE_API_BASE_URL: 'https://api.example.test/api/v1/',
        VITE_API_TIMEOUT_MS: '2500',
      }),
    ).toEqual({
      baseUrl: 'https://api.example.test/api/v1',
      timeoutMs: 2500,
    })
    expect(
      resolveApiConfig({
        VITE_API_BASE_URL: '  /proxy/api/v1//  ',
        VITE_API_TIMEOUT_MS: 'not-a-number',
      }),
    ).toEqual({
      baseUrl: '/proxy/api/v1',
      timeoutMs: 15000,
    })
    expect(resolveApiConfig({ VITE_API_TIMEOUT_MS: '-100' }).timeoutMs).toBe(
      15000,
    )
    expect(resolveApiConfig({ VITE_API_TIMEOUT_MS: '0' }).timeoutMs).toBe(
      15000,
    )
  })

  it('creates the shared Axios client with base URL, timeout and JSON headers', async () => {
    expect(apiClient.defaults.baseURL).toBe('/api/v1')
    expect(apiClient.defaults.timeout).toBe(15000)
    expect(apiClient.defaults.withCredentials).toBe(false)

    const api = installMockApi(() => ({ data: { status: 'ok' } }))
    await apiClient.get('/health/')

    const config = api.calls[0]!
    expect(config.baseURL).toBe('/api/v1')
    expect(config.timeout).toBe(15000)
    expect(config.headers.get('Accept')).toBe('application/json')
  })
})

describe('authentication interceptor', () => {
  it('attaches the DRF Token header to protected requests', async () => {
    tokenStorage.set('abc123')
    const api = installMockApi(() => ({ data: { id: 1 } }))

    await apiClient.get('/accounts/me/')

    expect(api.calls[0]!.headers.get('Authorization')).toBe('Token abc123')
  })

  it('omits the Authorization header when no token is stored', async () => {
    const api = installMockApi(() => ({ data: [] }))

    await apiClient.get('/datasets/')

    expect(api.calls[0]!.headers.get('Authorization')).toBeFalsy()
  })

  it('never sends a token to public login or register endpoints', async () => {
    tokenStorage.set('stale-token')
    const api = installMockApi(() => ({ data: { ok: true } }))

    await apiClient.post('/accounts/login/', {
      username: 'alice',
      password: 'secret',
    })
    await apiClient.post('/accounts/register/', {
      username: 'bob',
      email: 'bob@example.com',
      password: 'secret-password',
      password_confirm: 'secret-password',
    })

    expect(api.calls).toHaveLength(2)
    expect(api.calls[0]!.headers.get('Authorization')).toBeFalsy()
    expect(api.calls[1]!.headers.get('Authorization')).toBeFalsy()
    expect(
      readJsonBody<{ username: string; password: string }>(api.calls[0]!),
    ).toEqual({ username: 'alice', password: 'secret' })
    expect(tokenStorage.get()).toBe('stale-token')
  })

  it('clears the token and notifies listeners on a protected 401', async () => {
    tokenStorage.set('expired-token')
    const listener = vi.fn()
    const unsubscribe = subscribeToUnauthorized(listener)

    try {
      installMockApi(() => ({
        status: 401,
        data: { detail: 'Invalid token.' },
      }))

      const error = await captureError(apiClient.get('/accounts/me/'))

      expect(error).toBeInstanceOf(ApiError)
      expect(error.status).toBe(401)
      expect(error.message).toBe('Invalid token.')
      expect(tokenStorage.get()).toBeNull()
      expect(listener).toHaveBeenCalledTimes(1)
    } finally {
      unsubscribe()
    }
  })

  it('does not clear the token or notify for failed login attempts', async () => {
    tokenStorage.set('existing-token')
    const listener = vi.fn()
    const unsubscribe = subscribeToUnauthorized(listener)

    try {
      installMockApi(() => ({
        status: 401,
        data: { detail: 'Invalid username/email or password.' },
      }))

      const error = await captureError(
        apiClient.post('/accounts/login/', {
          username: 'alice',
          password: 'wrong',
        }),
      )

      expect(error.message).toBe('Invalid username/email or password.')
      expect(tokenStorage.get()).toBe('existing-token')
      expect(listener).not.toHaveBeenCalled()
    } finally {
      unsubscribe()
    }
  })
})

describe('error normalisation', () => {
  it('normalises DRF detail errors', async () => {
    installMockApi(() => ({
      status: 403,
      data: { detail: 'You do not have permission to perform this action.' },
    }))

    const error = await captureError(apiClient.get('/datasets/'))

    expect(error.status).toBe(403)
    expect(error.message).toBe(
      'You do not have permission to perform this action.',
    )
    expect(error.fieldErrors).toEqual({})
    expect(error.isNetworkError).toBe(false)
    expect(error.isTimeout).toBe(false)
  })

  it('normalises DRF field errors', async () => {
    installMockApi(() => ({
      status: 400,
      data: {
        username: ['A user with this username already exists.'],
        email: ['Enter a valid email address.'],
      },
    }))

    const error = await captureError(
      apiClient.post('/accounts/register/', {}),
    )

    expect(error.status).toBe(400)
    expect(error.fieldErrors).toEqual({
      username: ['A user with this username already exists.'],
      email: ['Enter a valid email address.'],
    })
    expect(error.message).toBe('A user with this username already exists.')
    expect(error.code).toBeNull()
  })

  it('normalises structured ASDE validation errors', async () => {
    const payload = {
      code: 'dataset_invalid',
      message: 'Dataset validation failed.',
      errors: [
        {
          code: 'inconsistent_column_count',
          message: 'Row has 4 field(s), but the header has 3.',
          row_number: 3,
        },
      ],
    }
    installMockApi(() => ({ status: 400, data: payload }))

    const error = await captureError(apiClient.post('/datasets/', {}))

    expect(error.status).toBe(400)
    expect(error.code).toBe('dataset_invalid')
    expect(error.message).toBe('Dataset validation failed.')
    expect(error.fieldErrors).toEqual({})
    expect(error.details).toEqual(payload)
  })

  it('falls back to a safe message for server errors without a usable body', async () => {
    installMockApi(() => ({ status: 500, data: null }))

    const error = await captureError(apiClient.get('/datasets/'))

    expect(error.status).toBe(500)
    expect(error.message).toBe(
      'The ASDE server encountered an error. Please try again.',
    )
  })

  it('does not treat a 503 health payload as field errors', async () => {
    installMockApi(() => ({
      status: 503,
      data: { status: 'unavailable', database: 'unavailable' },
    }))

    const error = await captureError(apiClient.get('/health/'))

    expect(error.status).toBe(503)
    expect(error.fieldErrors).toEqual({})
    expect(error.message).toBe(
      'The ASDE service is temporarily unavailable. Please try again shortly.',
    )
  })

  it('normalises network failures', async () => {
    installMockApi(() => {
      throw new MockNetworkError('ERR_NETWORK')
    })

    const error = await captureError(apiClient.get('/health/'))

    expect(error.isNetworkError).toBe(true)
    expect(error.isTimeout).toBe(false)
    expect(error.status).toBeNull()
    expect(error.message).toBe(
      'Unable to reach the ASDE server. Check your connection and try again.',
    )
  })

  it('normalises timeouts', async () => {
    installMockApi(() => {
      throw new MockNetworkError('ECONNABORTED')
    })

    const error = await captureError(apiClient.get('/health/'))

    expect(error.isTimeout).toBe(true)
    expect(error.isNetworkError).toBe(false)
    expect(error.status).toBeNull()
    expect(error.message).toBe(
      'The request timed out. Please check your connection and try again.',
    )
  })
})

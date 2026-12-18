import { act, screen, waitFor } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { tokenStorage } from '@/lib/api/tokenStorage'
import { HEALTHY_RESPONSE, TEST_TOKEN, TEST_USER } from '@/test/fixtures'
import {
  installMockApi,
  MockNetworkError,
  readJsonBody,
  type MockApiResult,
} from '@/test/mockApi'
import { renderApp } from '@/test/renderApp'

describe('LoginPage', () => {
  it('validates required fields without calling the API', async () => {
    const api = installMockApi(() => {
      throw new Error('No API request should be made')
    })
    const { user } = renderApp({ route: '/login' })

    expect(
      await screen.findByRole('heading', {
        level: 1,
        name: 'Sign in to ASDE',
      }),
    ).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Sign in' }))

    expect(
      await screen.findByText('Enter your username or email.'),
    ).toBeInTheDocument()
    expect(screen.getByText('Enter your password.')).toBeInTheDocument()
    expect(screen.getByLabelText('Username or email')).toHaveAttribute(
      'aria-invalid',
      'true',
    )
    expect(screen.getByLabelText('Password')).toHaveAttribute(
      'aria-invalid',
      'true',
    )
    expect(api.calls).toHaveLength(0)
  })

  it('signs in, shows a loading state and redirects to the workspace', async () => {
    let resolveLogin: ((result: MockApiResult) => void) | undefined
    const loginResponse = new Promise<MockApiResult>((resolve) => {
      resolveLogin = resolve
    })
    const api = installMockApi((config) => {
      if (config.method === 'post' && config.url === '/accounts/login/') {
        return loginResponse
      }
      if (config.method === 'get' && config.url === '/health/') {
        return { data: HEALTHY_RESPONSE }
      }
      throw new Error(`Unexpected request: ${config.method} ${config.url}`)
    })
    const { user, router } = renderApp({ route: '/login' })

    await screen.findByRole('heading', {
      level: 1,
      name: 'Sign in to ASDE',
    })

    await user.type(
      screen.getByLabelText('Username or email'),
      '  alice@example.com  ',
    )
    await user.type(
      screen.getByLabelText('Password'),
      'A-strong-password-123!',
    )
    await user.click(screen.getByRole('button', { name: 'Sign in' }))

    const loadingButton = await screen.findByRole('button', {
      name: 'Signing in...',
    })
    expect(loadingButton).toBeDisabled()
    expect(loadingButton).toHaveAttribute('aria-busy', 'true')
    expect(screen.getByLabelText('Username or email')).toBeDisabled()
    expect(screen.getByLabelText('Password')).toBeDisabled()

    await act(async () => {
      resolveLogin?.({ status: 200, data: { token: TEST_TOKEN, user: TEST_USER } })
      await loginResponse
    })

    expect(
      await screen.findByRole('heading', { level: 1, name: 'Overview' }),
    ).toBeInTheDocument()
    await waitFor(() => {
      expect(router.state.location.pathname).toBe('/overview')
    })

    expect(tokenStorage.get()).toBe(TEST_TOKEN)

    const loginCall = api.calls.find(
      (call) => call.url === '/accounts/login/',
    )
    expect(loginCall).toBeDefined()
    expect(loginCall!.headers.get('Authorization')).toBeFalsy()
    expect(readJsonBody(loginCall!)).toEqual({
      username: 'alice@example.com',
      password: 'A-strong-password-123!',
    })
  })

  it('shows the backend message for invalid credentials and stays on login', async () => {
    const api = installMockApi((config) => {
      if (config.method === 'post' && config.url === '/accounts/login/') {
        return {
          status: 401,
          data: { detail: 'Invalid username/email or password.' },
        }
      }
      throw new Error(`Unexpected request: ${config.method} ${config.url}`)
    })
    const { user, router } = renderApp({ route: '/login' })

    await screen.findByRole('heading', {
      level: 1,
      name: 'Sign in to ASDE',
    })
    await user.type(screen.getByLabelText('Username or email'), 'alice')
    await user.type(screen.getByLabelText('Password'), 'wrong-password')
    await user.click(screen.getByRole('button', { name: 'Sign in' }))

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('Invalid username/email or password.')
    expect(router.state.location.pathname).toBe('/login')
    expect(tokenStorage.get()).toBeNull()
    expect(screen.queryByText(/session has ended/i)).not.toBeInTheDocument()
    expect(screen.queryByRole('status')).not.toBeInTheDocument()
    expect(api.calls).toHaveLength(1)
    expect(screen.getByRole('button', { name: 'Sign in' })).toBeEnabled()
  })

  it('shows a normalised message when the server cannot be reached', async () => {
    installMockApi(() => {
      throw new MockNetworkError('ERR_NETWORK')
    })
    const { user, router } = renderApp({ route: '/login' })

    await screen.findByRole('heading', {
      level: 1,
      name: 'Sign in to ASDE',
    })
    await user.type(screen.getByLabelText('Username or email'), 'alice')
    await user.type(
      screen.getByLabelText('Password'),
      'A-strong-password-123!',
    )
    await user.click(screen.getByRole('button', { name: 'Sign in' }))

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Unable to reach the ASDE server. Check your connection and try again.',
    )
    expect(router.state.location.pathname).toBe('/login')
    expect(tokenStorage.get()).toBeNull()
    expect(screen.getByRole('button', { name: 'Sign in' })).toBeEnabled()
    expect(screen.getByLabelText('Username or email')).toHaveValue('alice')
  })
})

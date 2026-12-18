import { screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { tokenStorage } from '@/lib/api/tokenStorage'
import {
  HEALTHY_RESPONSE,
  TEST_TOKEN,
  TEST_USER,
} from '@/test/fixtures'
import { installMockApi, MockNetworkError } from '@/test/mockApi'
import { renderApp } from '@/test/renderApp'

describe('Authentication session flow', () => {
  it('redirects unauthenticated visitors from protected routes and returns after login', async () => {
    const api = installMockApi((config) => {
      if (config.method === 'post' && config.url === '/accounts/login/') {
        return {
          status: 200,
          data: { token: TEST_TOKEN, user: TEST_USER },
        }
      }
      if (config.method === 'get' && config.url === '/health/') {
        return { data: HEALTHY_RESPONSE }
      }
      throw new Error(`Unexpected request: ${config.method} ${config.url}`)
    })
    const { user, router } = renderApp({ route: '/settings' })

    expect(
      await screen.findByRole('heading', {
        level: 1,
        name: 'Sign in to ASDE',
      }),
    ).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/login')

    await user.type(screen.getByLabelText('Username or email'), 'alice')
    await user.type(
      screen.getByLabelText('Password'),
      'A-strong-password-123!',
    )
    await user.click(screen.getByRole('button', { name: 'Sign in' }))

    expect(
      await screen.findByRole('heading', { level: 1, name: 'Settings' }),
    ).toBeInTheDocument()
    await waitFor(() => {
      expect(router.state.location.pathname).toBe('/settings')
    })
    expect(tokenStorage.get()).toBe(TEST_TOKEN)
    expect(screen.getByText('alice@example.com')).toBeInTheDocument()
    expect(
      api.calls.filter((call) => call.url === '/accounts/login/'),
    ).toHaveLength(1)
  })

  it('restores a saved session with GET /accounts/me/ and the token header', async () => {
    const api = installMockApi((config) => {
      if (config.method === 'get' && config.url === '/accounts/me/') {
        return { data: TEST_USER }
      }
      throw new Error(`Unexpected request: ${config.method} ${config.url}`)
    })
    const { router } = renderApp({ route: '/settings', token: TEST_TOKEN })

    expect(
      await screen.findByRole('heading', { level: 1, name: 'Settings' }),
    ).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/settings')
    expect(tokenStorage.get()).toBe(TEST_TOKEN)

    const meCall = api.calls.find((call) => call.url === '/accounts/me/')
    expect(meCall).toBeDefined()
    expect(meCall!.headers.get('Authorization')).toBe(`Token ${TEST_TOKEN}`)
    expect(screen.getByText('alice@example.com')).toBeInTheDocument()
    expect(screen.getByText('ASDE Lab')).toBeInTheDocument()
  })

  it('clears an invalid saved token after a 401 and redirects to login', async () => {
    installMockApi((config) => {
      if (config.method === 'get' && config.url === '/accounts/me/') {
        return { status: 401, data: { detail: 'Invalid token.' } }
      }
      throw new Error(`Unexpected request: ${config.method} ${config.url}`)
    })
    const { router } = renderApp({
      route: '/settings',
      token: 'expired-token',
    })

    expect(
      await screen.findByRole('heading', {
        level: 1,
        name: 'Sign in to ASDE',
      }),
    ).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/login')
    expect(tokenStorage.get()).toBeNull()
    expect(screen.queryByText(/session has ended/i)).not.toBeInTheDocument()
  })

  it('keeps the token and shows a notice when session restore cannot reach the server', async () => {
    installMockApi((config) => {
      if (config.method === 'get' && config.url === '/accounts/me/') {
        throw new MockNetworkError('ERR_NETWORK')
      }
      throw new Error(`Unexpected request: ${config.method} ${config.url}`)
    })
    renderApp({ route: '/settings', token: TEST_TOKEN })

    expect(
      await screen.findByRole('heading', {
        level: 1,
        name: 'Sign in to ASDE',
      }),
    ).toBeInTheDocument()
    expect(screen.getByRole('status')).toHaveTextContent(
      /could not verify your saved session/i,
    )
    expect(tokenStorage.get()).toBe(TEST_TOKEN)
  })

  it('keeps authenticated users out of the login screen', async () => {
    installMockApi((config) => {
      if (config.method === 'get' && config.url === '/accounts/me/') {
        return { data: TEST_USER }
      }
      if (config.method === 'get' && config.url === '/health/') {
        return { data: HEALTHY_RESPONSE }
      }
      throw new Error(`Unexpected request: ${config.method} ${config.url}`)
    })
    const { router } = renderApp({ route: '/login', token: TEST_TOKEN })

    expect(
      await screen.findByRole('heading', { level: 1, name: 'Overview' }),
    ).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/overview')
  })

  it('logs out through the backend and clears the local session', async () => {
    const api = installMockApi((config) => {
      if (config.method === 'get' && config.url === '/accounts/me/') {
        return { data: TEST_USER }
      }
      if (config.method === 'get' && config.url === '/health/') {
        return { data: HEALTHY_RESPONSE }
      }
      if (config.method === 'post' && config.url === '/accounts/logout/') {
        return { status: 204, data: null }
      }
      throw new Error(`Unexpected request: ${config.method} ${config.url}`)
    })
    const { user, router } = renderApp({
      route: '/overview',
      token: TEST_TOKEN,
    })

    expect(
      await screen.findByRole('heading', { level: 1, name: 'Overview' }),
    ).toBeInTheDocument()

    const sidebar = screen.getByRole('complementary', {
      name: 'Workspace sidebar',
    })
    await user.click(within(sidebar).getByRole('button', { name: 'Sign out' }))

    expect(
      await screen.findByRole('heading', {
        level: 1,
        name: 'Sign in to ASDE',
      }),
    ).toBeInTheDocument()
    await waitFor(() => {
      expect(router.state.location.pathname).toBe('/login')
    })

    const logoutCall = api.calls.find(
      (call) => call.method === 'post' && call.url === '/accounts/logout/',
    )
    expect(logoutCall).toBeDefined()
    expect(logoutCall!.headers.get('Authorization')).toBe(
      `Token ${TEST_TOKEN}`,
    )
    expect(tokenStorage.get()).toBeNull()
    expect(
      screen.queryByRole('complementary', { name: 'Workspace sidebar' }),
    ).not.toBeInTheDocument()
  })

  it('still signs out locally when the logout request fails', async () => {
    const api = installMockApi((config) => {
      if (config.method === 'get' && config.url === '/accounts/me/') {
        return { data: TEST_USER }
      }
      if (config.method === 'get' && config.url === '/health/') {
        return { data: HEALTHY_RESPONSE }
      }
      if (config.method === 'post' && config.url === '/accounts/logout/') {
        return { status: 500, data: { detail: 'Logout failed.' } }
      }
      throw new Error(`Unexpected request: ${config.method} ${config.url}`)
    })
    const { user, router } = renderApp({
      route: '/overview',
      token: TEST_TOKEN,
    })

    await screen.findByRole('heading', { level: 1, name: 'Overview' })
    const sidebar = screen.getByRole('complementary', {
      name: 'Workspace sidebar',
    })
    await user.click(within(sidebar).getByRole('button', { name: 'Sign out' }))

    expect(
      await screen.findByRole('heading', {
        level: 1,
        name: 'Sign in to ASDE',
      }),
    ).toBeInTheDocument()
    await waitFor(() => {
      expect(router.state.location.pathname).toBe('/login')
    })
    expect(tokenStorage.get()).toBeNull()
    expect(
      api.calls.some((call) => call.url === '/accounts/logout/'),
    ).toBe(true)
  })
})

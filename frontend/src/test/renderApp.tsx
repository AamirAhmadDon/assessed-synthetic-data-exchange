import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter } from 'react-router'
import { RouterProvider } from 'react-router/dom'

import { routes } from '@/app/router'
import { AuthProvider } from '@/features/auth/context/AuthProvider'
import { AUTH_TOKEN_STORAGE_KEY } from '@/lib/api/tokenStorage'

export interface RenderAppOptions {
  route?: string
  token?: string | null
}

/**
 * Renders the real route tree with an in-memory router and real providers.
 * Tests install a mock Axios adapter before calling this helper.
 */
export function renderApp({ route = '/', token = null }: RenderAppOptions = {}) {
  window.localStorage.clear()
  if (token) {
    window.localStorage.setItem(AUTH_TOKEN_STORAGE_KEY, token)
  }

  const queryClient = new QueryClient({
    defaultOptions: {
      queries: {
        retry: false,
        refetchOnWindowFocus: false,
        staleTime: Infinity,
        gcTime: Infinity,
      },
      mutations: {
        retry: false,
      },
    },
  })

  const router = createMemoryRouter(routes, {
    initialEntries: [route],
  })
  const user = userEvent.setup()

  const view = render(
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <RouterProvider router={router} />
      </AuthProvider>
    </QueryClientProvider>,
  )

  return { ...view, router, queryClient, user }
}

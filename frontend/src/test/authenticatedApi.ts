import type { AuthUser } from '@/features/auth/types/auth'

import { TEST_USER } from './fixtures'
import { installMockApi, type MockApiHandler } from './mockApi'

/**
 * Installs the mock API adapter with the session restore endpoint handled so
 * tests can focus on feature endpoints while still exercising the real client,
 * interceptors, AuthProvider and protected routes.
 */
export function installAuthenticatedMockApi(
  handler: MockApiHandler,
  user: AuthUser = TEST_USER,
) {
  return installMockApi(async (config) => {
    if (config.method === 'get' && config.url === '/accounts/me/') {
      return { data: user }
    }
    return handler(config)
  })
}

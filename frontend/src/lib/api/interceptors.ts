import axios, { type AxiosInstance } from 'axios'

import { toApiError } from './errors'
import { tokenStorage } from './tokenStorage'

type UnauthorizedListener = () => void

const unauthorizedListeners = new Set<UnauthorizedListener>()

const AUTH_ATTEMPT_PATTERN = /\/accounts\/(?:login|register)\/?$/

/**
 * Subscribe to authentication failures on protected API requests (HTTP 401).
 * The Axios interceptor clears the stored token before notifying listeners.
 */
export function subscribeToUnauthorized(
  listener: UnauthorizedListener,
): () => void {
  unauthorizedListeners.add(listener)
  return () => {
    unauthorizedListeners.delete(listener)
  }
}

function notifyUnauthorized(): void {
  for (const listener of unauthorizedListeners) {
    listener()
  }
}

function isAuthAttempt(url: string | undefined): boolean {
  if (!url) return false
  return AUTH_ATTEMPT_PATTERN.test(url)
}

/**
 * Attaches the DRF token (`Authorization: Token <key>`) and resets auth state
 * when a protected request is rejected with HTTP 401.
 */
export function setupApiInterceptors(client: AxiosInstance): void {
  client.interceptors.request.use((config) => {
    const token = tokenStorage.get()
    // Public credential endpoints must not receive a stale/invalid token:
    // LoginView uses TokenAuthentication to produce 401 challenges, so a bad
    // Authorization header would reject the request before credentials run.
    if (token && !isAuthAttempt(config.url)) {
      config.headers.set('Authorization', `Token ${token}`)
    }
    return config
  })

  client.interceptors.response.use(
    (response) => response,
    (error: unknown) => {
      if (axios.isAxiosError(error)) {
        const status = error.response?.status
        if (status === 401 && !isAuthAttempt(error.config?.url)) {
          tokenStorage.clear()
          notifyUnauthorized()
        }
      }
      return Promise.reject(toApiError(error))
    },
  )
}

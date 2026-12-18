export const AUTH_TOKEN_STORAGE_KEY = 'asde.auth.token'

function getLocalStorage(): Storage | null {
  try {
    if (typeof window === 'undefined') return null
    return window.localStorage
  } catch {
    return null
  }
}

/**
 * Stores the DRF authentication token.
 *
 * The backend issues a non-expiring DRF token (Authorization: Token <key>).
 * localStorage is used so a session can be restored after a reload; see the
 * frontend README for the associated XSS/HTTPS requirements.
 */
export const tokenStorage = {
  get(): string | null {
    const storage = getLocalStorage()
    if (!storage) return null
    try {
      const token = storage.getItem(AUTH_TOKEN_STORAGE_KEY)
      return token && token.trim() ? token : null
    } catch {
      return null
    }
  },

  set(token: string): void {
    const storage = getLocalStorage()
    if (!storage) return
    try {
      storage.setItem(AUTH_TOKEN_STORAGE_KEY, token)
    } catch {
      // Storage may be unavailable (private mode / quota); auth stays in memory.
    }
  },

  clear(): void {
    const storage = getLocalStorage()
    if (!storage) return
    try {
      storage.removeItem(AUTH_TOKEN_STORAGE_KEY)
    } catch {
      // Ignore storage failures while clearing credentials.
    }
  },
}

const DEFAULT_POST_AUTH_PATH = '/overview'

export function isSafeInternalPath(path: string): boolean {
  if (!path.startsWith('/') || path.startsWith('//')) return false
  if (path.includes('\\')) return false
  if (path.startsWith('/login') || path.startsWith('/register')) return false
  return true
}

/**
 * Resolves the post-login destination from React Router location state.
 * Falls back to the workspace overview when no safe internal path is present.
 */
export function getPostAuthRedirect(state: unknown): string {
  if (state && typeof state === 'object' && 'from' in state) {
    const from = (state as { from?: unknown }).from
    if (typeof from === 'string' && isSafeInternalPath(from)) return from
  }
  return DEFAULT_POST_AUTH_PATH
}

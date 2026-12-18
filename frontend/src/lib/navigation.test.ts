import { describe, expect, it } from 'vitest'

import { getPostAuthRedirect, isSafeInternalPath } from './navigation'

describe('post-auth redirect handling', () => {
  it('defaults to /overview without a usable state', () => {
    expect(getPostAuthRedirect(null)).toBe('/overview')
    expect(getPostAuthRedirect({})).toBe('/overview')
    expect(getPostAuthRedirect({ from: 42 })).toBe('/overview')
  })

  it('keeps safe internal paths, including query strings', () => {
    expect(getPostAuthRedirect({ from: '/settings' })).toBe('/settings')
    expect(getPostAuthRedirect({ from: '/datasets?page=2' })).toBe(
      '/datasets?page=2',
    )
  })

  it.each([
    'https://evil.example/phish',
    '//evil.example/phish',
    '/login',
    '/register',
    '/login?next=/overview',
    '\\\\evil.example',
  ])('rejects unsafe redirect target %s', (target) => {
    expect(isSafeInternalPath(target)).toBe(false)
    expect(getPostAuthRedirect({ from: target })).toBe('/overview')
  })
})

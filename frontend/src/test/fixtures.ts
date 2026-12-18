import type { AuthUser } from '@/features/auth/types/auth'

export const TEST_TOKEN = '9944b09199c62bcf9418ad846dd0e4bbdfc6ee4b'

export const TEST_USER: AuthUser = {
  id: 2,
  username: 'alice',
  email: 'alice@example.com',
  first_name: 'Alice',
  last_name: 'Tester',
  role: 'member',
  organization: 'ASDE Lab',
  is_admin: false,
  is_staff: false,
  date_joined: '2026-12-15T11:00:00Z',
}

export function createTestUser(overrides: Partial<AuthUser> = {}): AuthUser {
  return { ...TEST_USER, ...overrides }
}

export const HEALTHY_RESPONSE = { status: 'ok', database: 'ok' }

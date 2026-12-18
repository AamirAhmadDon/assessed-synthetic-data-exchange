export type UserRole = 'member' | 'researcher' | 'admin'

export interface AuthUser {
  id: number
  username: string
  email: string
  first_name: string
  last_name: string
  role: UserRole
  organization: string
  is_admin: boolean
  is_staff: boolean
  date_joined: string
}

export interface AuthResponse {
  token: string
  user: AuthUser
}

export interface LoginCredentials {
  username: string
  password: string
}

export interface RegistrationPayload {
  username: string
  email: string
  password: string
  password_confirm: string
  first_name?: string
  last_name?: string
}

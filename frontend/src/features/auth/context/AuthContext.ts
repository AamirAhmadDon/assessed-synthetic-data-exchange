import { createContext } from 'react'

import type {
  AuthUser,
  LoginCredentials,
  RegistrationPayload,
} from '../types/auth'

export type AuthStatus = 'loading' | 'authenticated' | 'unauthenticated'

export interface AuthContextValue {
  status: AuthStatus
  user: AuthUser | null
  notice: string | null
  login: (credentials: LoginCredentials) => Promise<AuthUser>
  register: (payload: RegistrationPayload) => Promise<AuthUser>
  logout: () => Promise<void>
}

export const AuthContext = createContext<AuthContextValue | null>(null)

import { apiClient } from '@/lib/api/client'

import type {
  AuthResponse,
  AuthUser,
  LoginCredentials,
  RegistrationPayload,
} from '../types/auth'

/**
 * Account service backed by the existing DRF endpoints:
 * - POST /api/v1/accounts/register/
 * - POST /api/v1/accounts/login/
 * - GET  /api/v1/accounts/me/
 * - POST /api/v1/accounts/logout/
 */
export const authService = {
  async login(credentials: LoginCredentials): Promise<AuthResponse> {
    const { data } = await apiClient.post<AuthResponse>(
      '/accounts/login/',
      credentials,
    )
    return data
  },

  async register(payload: RegistrationPayload): Promise<AuthResponse> {
    const { data } = await apiClient.post<AuthResponse>(
      '/accounts/register/',
      payload,
    )
    return data
  },

  async getCurrentUser(): Promise<AuthUser> {
    const { data } = await apiClient.get<AuthUser>('/accounts/me/')
    return data
  },

  async logout(): Promise<void> {
    await apiClient.post('/accounts/logout/')
  },
}

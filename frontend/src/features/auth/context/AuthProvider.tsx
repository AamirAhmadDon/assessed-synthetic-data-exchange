import { useQueryClient } from '@tanstack/react-query'
import {
  useCallback,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react'

import { ApiError } from '@/lib/api/errors'
import { subscribeToUnauthorized } from '@/lib/api/interceptors'
import { tokenStorage } from '@/lib/api/tokenStorage'

import { authService } from '../services/authService'
import type {
  AuthUser,
  LoginCredentials,
  RegistrationPayload,
} from '../types/auth'
import {
  AuthContext,
  type AuthContextValue,
  type AuthStatus,
} from './AuthContext'

interface AuthState {
  status: AuthStatus
  user: AuthUser | null
  notice: string | null
}

const INITIAL_STATE: AuthState = {
  status: 'loading',
  user: null,
  notice: null,
}

const SESSION_ENDED_NOTICE = 'Your session has ended. Please sign in again.'
const SESSION_RESTORE_NOTICE =
  'We could not verify your saved session because the ASDE server could not be reached. You can sign in again when the server is available.'

interface AuthProviderProps {
  children: ReactNode
}

export function AuthProvider({ children }: AuthProviderProps) {
  const queryClient = useQueryClient()
  const [state, setState] = useState<AuthState>(INITIAL_STATE)

  // Restore a saved DRF token via GET /accounts/me/ on first load.
  useEffect(() => {
    let cancelled = false

    async function restoreSession() {
      if (!tokenStorage.get()) {
        if (!cancelled) {
          setState({ status: 'unauthenticated', user: null, notice: null })
        }
        return
      }

      try {
        const user = await authService.getCurrentUser()
        if (!cancelled) {
          setState({ status: 'authenticated', user, notice: null })
        }
      } catch (error) {
        if (cancelled) return
        if (error instanceof ApiError && error.status === 401) {
          tokenStorage.clear()
          setState({
            status: 'unauthenticated',
            user: null,
            notice: null,
          })
        } else {
          // Keep the stored token on transient failures so a later reload can
          // recover; the user may still sign in again.
          setState({
            status: 'unauthenticated',
            user: null,
            notice: SESSION_RESTORE_NOTICE,
          })
        }
      }
    }

    void restoreSession()
    return () => {
      cancelled = true
    }
  }, [])

  // Any protected request rejected with 401 ends the local session.
  useEffect(() => {
    return subscribeToUnauthorized(() => {
      queryClient.clear()
      setState((previous) => ({
        status: 'unauthenticated',
        user: null,
        notice:
          previous.status === 'authenticated'
            ? SESSION_ENDED_NOTICE
            : previous.notice,
      }))
    })
  }, [queryClient])

  const login = useCallback(
    async (credentials: LoginCredentials): Promise<AuthUser> => {
      const { token, user } = await authService.login(credentials)
      tokenStorage.set(token)
      setState({ status: 'authenticated', user, notice: null })
      return user
    },
    [],
  )

  const register = useCallback(
    async (payload: RegistrationPayload): Promise<AuthUser> => {
      const { token, user } = await authService.register(payload)
      tokenStorage.set(token)
      setState({ status: 'authenticated', user, notice: null })
      return user
    },
    [],
  )

  const logout = useCallback(async (): Promise<void> => {
    try {
      if (tokenStorage.get()) {
        await authService.logout()
      }
    } catch {
      // Local sign-out must succeed even if the server rejects the request or
      // is unreachable; the cached token is still discarded below.
    } finally {
      tokenStorage.clear()
      queryClient.clear()
      setState({ status: 'unauthenticated', user: null, notice: null })
    }
  }, [queryClient])

  const value = useMemo<AuthContextValue>(
    () => ({
      status: state.status,
      user: state.user,
      notice: state.notice,
      login,
      register,
      logout,
    }),
    [state.status, state.user, state.notice, login, register, logout],
  )

  return (
    <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
  )
}

import { useCallback, useState } from 'react'
import { useNavigate } from 'react-router'

import { useAuth } from '@/features/auth/hooks/useAuth'

/**
 * Signs out locally and on the server (best effort) and returns to /login.
 */
export function useSignOut() {
  const { logout } = useAuth()
  const navigate = useNavigate()
  const [isSigningOut, setIsSigningOut] = useState(false)

  const signOut = useCallback(async () => {
    setIsSigningOut(true)
    try {
      await logout()
      navigate('/login', { replace: true })
    } finally {
      setIsSigningOut(false)
    }
  }, [logout, navigate])

  return { signOut, isSigningOut }
}

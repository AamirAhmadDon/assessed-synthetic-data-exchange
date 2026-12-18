import { Suspense } from 'react'
import { Navigate, Outlet, useLocation } from 'react-router'

import { FullPageLoader } from '@/components/common/LoadingIndicator'

import { useAuth } from '../hooks/useAuth'

/**
 * Guards authenticated routes. While the saved token is being verified the
 * loader avoids flashing the login screen; unauthenticated visitors are sent
 * to /login with the attempted workspace path preserved for post-login return.
 */
export function ProtectedRoute() {
  const { status } = useAuth()
  const location = useLocation()

  if (status === 'loading') {
    return <FullPageLoader />
  }

  if (status === 'unauthenticated') {
    const from = `${location.pathname}${location.search}`
    return <Navigate to="/login" replace state={{ from }} />
  }

  return (
    <Suspense fallback={<FullPageLoader />}>
      <Outlet />
    </Suspense>
  )
}

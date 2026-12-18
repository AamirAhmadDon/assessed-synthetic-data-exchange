import { Suspense } from 'react'
import { Navigate, Outlet, useLocation } from 'react-router'

import { FullPageLoader } from '@/components/common/LoadingIndicator'
import { getPostAuthRedirect } from '@/lib/navigation'

import { useAuth } from '../hooks/useAuth'

/**
 * Keeps authenticated users away from /login and /register, redirecting to the
 * originally requested workspace path (or /overview) instead.
 */
export function PublicOnlyRoute() {
  const { status } = useAuth()
  const location = useLocation()

  if (status === 'loading') {
    return <FullPageLoader label="Checking your session..." />
  }

  if (status === 'authenticated') {
    return <Navigate to={getPostAuthRedirect(location.state)} replace />
  }

  return (
    <Suspense
      fallback={<FullPageLoader label="Loading sign-in..." />}
    >
      <Outlet />
    </Suspense>
  )
}

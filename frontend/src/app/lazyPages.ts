import { lazy } from 'react'

// Route components are code-split so the public sign-in experience does not
// download the workspace shell, placeholder pages or account screens.
export const AppLayout = lazy(() =>
  import('@/components/layout/AppLayout').then((module) => ({
    default: module.AppLayout,
  })),
)

export const LoginPage = lazy(() =>
  import('@/features/auth/pages/LoginPage').then((module) => ({
    default: module.LoginPage,
  })),
)

export const RegisterPage = lazy(() =>
  import('@/features/auth/pages/RegisterPage').then((module) => ({
    default: module.RegisterPage,
  })),
)

export const OverviewPage = lazy(() =>
  import('@/features/overview/pages/OverviewPage').then((module) => ({
    default: module.OverviewPage,
  })),
)

export const SettingsPage = lazy(() =>
  import('@/features/settings/pages/SettingsPage').then((module) => ({
    default: module.SettingsPage,
  })),
)

export const PlaceholderModulePage = lazy(() =>
  import('@/features/placeholders/pages/PlaceholderModulePage').then(
    (module) => ({ default: module.PlaceholderModulePage }),
  ),
)

export const NotFoundPage = lazy(() =>
  import('@/features/misc/pages/NotFoundPage').then((module) => ({
    default: module.NotFoundPage,
  })),
)

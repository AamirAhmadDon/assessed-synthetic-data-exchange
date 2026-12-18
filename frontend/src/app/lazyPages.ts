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

export const DatasetsPage = lazy(() =>
  import('@/features/datasets/pages/DatasetsPage').then((module) => ({
    default: module.DatasetsPage,
  })),
)

export const DatasetDetailPage = lazy(() =>
  import('@/features/datasets/pages/DatasetDetailPage').then((module) => ({
    default: module.DatasetDetailPage,
  })),
)

export const ProfilingPage = lazy(() =>
  import('@/features/profiling/pages/ProfilingPage').then((module) => ({
    default: module.ProfilingPage,
  })),
)

export const ProfilingDetailPage = lazy(() =>
  import('@/features/profiling/pages/ProfilingDetailPage').then((module) => ({
    default: module.ProfilingDetailPage,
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

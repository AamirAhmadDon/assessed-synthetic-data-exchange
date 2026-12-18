import {
  createBrowserRouter,
  Navigate,
  type RouteObject,
} from 'react-router'

import { ProtectedRoute } from '@/features/auth/components/ProtectedRoute'
import { PublicOnlyRoute } from '@/features/auth/components/PublicOnlyRoute'

import {
  AppLayout,
  DatasetDetailPage,
  DatasetsPage,
  LoginPage,
  NotFoundPage,
  OverviewPage,
  PlaceholderModulePage,
  ProfilingDetailPage,
  ProfilingPage,
  RegisterPage,
  SettingsPage,
} from './lazyPages'

export const routes: RouteObject[] = [
  {
    element: <PublicOnlyRoute />,
    children: [
      { path: '/login', element: <LoginPage /> },
      { path: '/register', element: <RegisterPage /> },
    ],
  },
  {
    element: <ProtectedRoute />,
    children: [
      {
        element: <AppLayout />,
        children: [
          {
            index: true,
            element: <Navigate to="/overview" replace />,
          },
          { path: 'overview', element: <OverviewPage /> },
          { path: 'datasets', element: <DatasetsPage /> },
          { path: 'datasets/:datasetId', element: <DatasetDetailPage /> },
          { path: 'profiling', element: <ProfilingPage /> },
          { path: 'profiling/:datasetId', element: <ProfilingDetailPage /> },
          {
            path: 'synthesis',
            element: <PlaceholderModulePage moduleId="synthesis" />,
          },
          {
            path: 'evaluation',
            element: <PlaceholderModulePage moduleId="evaluation" />,
          },
          {
            path: 'exchange',
            element: <PlaceholderModulePage moduleId="exchange" />,
          },
          { path: 'settings', element: <SettingsPage /> },
          { path: '*', element: <NotFoundPage /> },
        ],
      },
    ],
  },
]

export const router = createBrowserRouter(routes)

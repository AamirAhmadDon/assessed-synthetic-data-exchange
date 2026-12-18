import {
  ArrowLeftRight,
  BarChart3,
  Database,
  LayoutDashboard,
  Layers,
  Settings,
  ShieldCheck,
  type LucideIcon,
} from 'lucide-react'

export type ModuleStatus = 'available' | 'planned'
export type NavGroup = 'primary' | 'account'

export interface PlatformModule {
  id: string
  label: string
  path: string
  icon: LucideIcon
  navGroup: NavGroup
  status: ModuleStatus
  description: string
  detail?: string
}

export type PlaceholderModuleId =
  | 'datasets'
  | 'profiling'
  | 'synthesis'
  | 'evaluation'
  | 'exchange'

export const platformModules: PlatformModule[] = [
  {
    id: 'overview',
    label: 'Overview',
    path: '/overview',
    icon: LayoutDashboard,
    navGroup: 'primary',
    status: 'available',
    description: 'Workspace summary and account overview.',
  },
  {
    id: 'datasets',
    label: 'Datasets',
    path: '/datasets',
    icon: Database,
    navGroup: 'primary',
    status: 'planned',
    description: 'Upload, validate and manage tabular datasets.',
    detail:
      'Dataset upload, validation and metadata management screens are planned for a subsequent frontend sprint. The backend datasets API is already available.',
  },
  {
    id: 'profiling',
    label: 'Profiling',
    path: '/profiling',
    icon: BarChart3,
    navGroup: 'primary',
    status: 'planned',
    description:
      'Inspect dataset quality, distributions and sensitive-data candidates.',
    detail:
      'Profiling report views for dataset quality, column statistics and sensitive-data candidates are planned for a subsequent frontend sprint.',
  },
  {
    id: 'synthesis',
    label: 'Synthesis',
    path: '/synthesis',
    icon: Layers,
    navGroup: 'primary',
    status: 'planned',
    description: 'Generate synthetic tabular datasets from validated sources.',
    detail:
      'Synthetic dataset generation screens are planned for a subsequent frontend sprint, building on the existing synthesis API and isolated ML worker.',
  },
  {
    id: 'evaluation',
    label: 'Evaluation',
    path: '/evaluation',
    icon: ShieldCheck,
    navGroup: 'primary',
    status: 'planned',
    description: 'Assess privacy and utility of synthetic datasets.',
    detail:
      'Privacy and utility evaluation views are planned for a subsequent frontend sprint, using the existing evaluation metrics API.',
  },
  {
    id: 'exchange',
    label: 'Exchange',
    path: '/exchange',
    icon: ArrowLeftRight,
    navGroup: 'primary',
    status: 'planned',
    description: 'Request, review and deliver approved synthetic datasets.',
    detail:
      'Exchange requests, approval decisions, secure downloads and audit history are planned for a subsequent frontend sprint, using the existing exchange API.',
  },
  {
    id: 'settings',
    label: 'Settings',
    path: '/settings',
    icon: Settings,
    navGroup: 'account',
    status: 'available',
    description: 'Account details and workspace preferences.',
  },
]

export const primaryModules = platformModules.filter(
  (module) => module.navGroup === 'primary',
)

export const accountModules = platformModules.filter(
  (module) => module.navGroup === 'account',
)

export function getModuleById(id: string): PlatformModule | undefined {
  return platformModules.find((module) => module.id === id)
}

export function getModuleByPath(pathname: string): PlatformModule | undefined {
  return platformModules.find(
    (module) =>
      pathname === module.path || pathname.startsWith(`${module.path}/`),
  )
}

export function getPlaceholderModule(
  id: PlaceholderModuleId,
): PlatformModule {
  const module = getModuleById(id)
  if (!module) {
    throw new Error(`Unknown module: ${id}`)
  }
  return module
}

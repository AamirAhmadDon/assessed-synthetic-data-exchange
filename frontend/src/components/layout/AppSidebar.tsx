import { LogOut, X } from 'lucide-react'
import { NavLink } from 'react-router'

import { BrandMark } from '@/components/common/BrandMark'
import { Button } from '@/components/ui/button'
import {
  accountModules,
  primaryModules,
  type PlatformModule,
} from '@/config/modules'
import { useAuth } from '@/features/auth/hooks/useAuth'
import { useSignOut } from '@/features/auth/hooks/useSignOut'
import { getDisplayName, getInitials, getRoleLabel } from '@/lib/format'
import { cn } from '@/lib/utils'

interface NavigationLinkProps {
  module: PlatformModule
  onNavigate?: () => void
}

function NavigationLink({ module, onNavigate }: NavigationLinkProps) {
  const Icon = module.icon

  return (
    <li>
      <NavLink
        to={module.path}
        end
        onClick={onNavigate}
        className={({ isActive }) =>
          cn(
            'group relative flex items-center gap-3 rounded-md px-3 py-2.5 text-sm font-medium outline-none transition-colors duration-150 focus-visible:ring-2 focus-visible:ring-asde-gold',
            isActive
              ? 'bg-white/[0.08] text-asde-card'
              : 'text-asde-sidebar-muted-strong hover:bg-white/[0.05] hover:text-asde-card',
          )
        }
      >
        {({ isActive }) => (
          <>
            {isActive ? (
              <span
                aria-hidden="true"
                className="absolute inset-y-2 left-0 w-0.5 rounded-full bg-asde-copper"
              />
            ) : null}
            <Icon
              aria-hidden="true"
              className={cn(
                'h-[18px] w-[18px] shrink-0 transition-colors',
                isActive
                  ? 'text-asde-copper'
                  : 'text-asde-sidebar-muted group-hover:text-asde-sidebar-muted-strong',
              )}
            />
            <span className="flex-1">{module.label}</span>
            {module.status === 'planned' ? (
              <span className="rounded border border-white/10 px-1.5 py-0.5 text-[10px] font-medium uppercase tracking-[0.08em] text-asde-sidebar-muted">
                Planned
              </span>
            ) : null}
          </>
        )}
      </NavLink>
    </li>
  )
}

interface SidebarContentProps {
  onNavigate?: () => void
  onClose?: () => void
}

export function SidebarContent({ onNavigate, onClose }: SidebarContentProps) {
  const { user } = useAuth()
  const { signOut, isSigningOut } = useSignOut()

  const displayName = user ? getDisplayName(user) : 'ASDE member'
  const roleLabel = user ? getRoleLabel(user) : 'Member'
  const initials = user ? getInitials(user) : 'AS'

  return (
    <div className="flex h-full min-h-0 flex-col bg-asde-sidebar text-asde-card">
      <div className="flex h-16 shrink-0 items-center justify-between gap-3 border-b border-white/[0.08] px-5">
        <BrandMark surface="dark" />
        {onClose ? (
          <button
            type="button"
            onClick={onClose}
            aria-label="Close navigation menu"
            className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md text-asde-sidebar-muted-strong outline-none transition-colors hover:bg-white/[0.06] hover:text-asde-card focus-visible:ring-2 focus-visible:ring-asde-gold"
          >
            <X aria-hidden="true" className="h-5 w-5" />
          </button>
        ) : null}
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto px-3 py-5">
        <nav aria-label="Workspace modules">
          <p className="px-3 pb-2 text-[11px] font-semibold uppercase tracking-[0.18em] text-asde-sidebar-muted">
            Workspace
          </p>
          <ul className="space-y-1">
            {primaryModules.map((module) => (
              <NavigationLink
                key={module.id}
                module={module}
                onNavigate={onNavigate}
              />
            ))}
          </ul>
        </nav>

        <div className="my-5 border-t border-white/[0.08]" />

        <nav aria-label="Account">
          <p className="px-3 pb-2 text-[11px] font-semibold uppercase tracking-[0.18em] text-asde-sidebar-muted">
            Account
          </p>
          <ul className="space-y-1">
            {accountModules.map((module) => (
              <NavigationLink
                key={module.id}
                module={module}
                onNavigate={onNavigate}
              />
            ))}
          </ul>
        </nav>

        <p className="mt-6 px-3 text-[11px] leading-5 text-asde-sidebar-muted">
          Frontend Foundation · Sprint 1
        </p>
      </div>

      <div className="shrink-0 border-t border-white/[0.08] p-3">
        <div className="flex items-center gap-3 px-2 py-2">
          <span
            aria-hidden="true"
            className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md border border-white/10 bg-asde-charcoal text-xs font-semibold text-asde-card"
          >
            {initials}
          </span>
          <div className="min-w-0 flex-1">
            <p className="truncate text-sm font-medium text-asde-card">
              {displayName}
            </p>
            <p className="truncate text-xs text-asde-sidebar-muted">
              {roleLabel}
            </p>
          </div>
        </div>

        <Button
          type="button"
          variant="ghost"
          size="sm"
          className="mt-1 w-full justify-start text-asde-sidebar-muted-strong hover:bg-white/[0.06] hover:text-asde-card focus-visible:ring-asde-gold focus-visible:ring-offset-asde-sidebar"
          onClick={() => {
            void signOut()
          }}
          isLoading={isSigningOut}
          loadingText="Signing out..."
        >
          <LogOut aria-hidden="true" className="h-4 w-4" />
          Sign out
        </Button>
      </div>
    </div>
  )
}

export function AppSidebar() {
  return (
    <aside
      aria-label="Workspace sidebar"
      className="fixed inset-y-0 left-0 z-30 hidden w-64 border-r border-white/[0.08] bg-asde-sidebar lg:block"
    >
      <SidebarContent />
    </aside>
  )
}

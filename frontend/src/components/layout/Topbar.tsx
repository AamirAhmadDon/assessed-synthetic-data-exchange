import { ChevronDown, LogOut, Menu, Settings } from 'lucide-react'
import { Link } from 'react-router'

import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { useAuth } from '@/features/auth/hooks/useAuth'
import { useSignOut } from '@/features/auth/hooks/useSignOut'
import { getDisplayName, getInitials } from '@/lib/format'

interface TopbarProps {
  pageLabel: string
  onOpenNavigation: () => void
}

export function Topbar({ pageLabel, onOpenNavigation }: TopbarProps) {
  const { user } = useAuth()
  const { signOut } = useSignOut()

  const displayName = user ? getDisplayName(user) : 'Account'
  const email = user?.email ?? ''
  const initials = user ? getInitials(user) : 'U'

  return (
    <header className="sticky top-0 z-20 flex h-16 shrink-0 items-center gap-3 border-b border-asde-border bg-asde-workspace px-4 sm:px-6 lg:px-8">
      <button
        type="button"
        onClick={onOpenNavigation}
        aria-label="Open navigation menu"
        className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-md border border-asde-border bg-asde-card text-asde-ink outline-none transition-colors hover:border-asde-border-strong hover:bg-white/60 focus-visible:ring-2 focus-visible:ring-asde-copper lg:hidden"
      >
        <Menu aria-hidden="true" className="h-5 w-5" />
      </button>

      <div className="min-w-0 flex-1">
        <p className="truncate text-sm font-semibold text-asde-ink">
          {pageLabel}
        </p>
      </div>

      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <button
            type="button"
            aria-label="Open account menu"
            className="group inline-flex h-10 shrink-0 items-center gap-2 rounded-md border border-transparent px-1.5 outline-none transition-colors hover:border-asde-border hover:bg-asde-card/70 focus-visible:ring-2 focus-visible:ring-asde-copper"
          >
            <span
              aria-hidden="true"
              className="flex h-8 w-8 items-center justify-center rounded-md bg-asde-charcoal text-xs font-semibold text-asde-card"
            >
              {initials}
            </span>
            <span className="hidden max-w-[10rem] truncate text-sm font-medium text-asde-ink md:block">
              {displayName}
            </span>
            <ChevronDown
              aria-hidden="true"
              className="h-4 w-4 shrink-0 text-asde-muted-strong transition-transform duration-150 group-data-[state=open]:rotate-180"
            />
          </button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" className="w-64">
          <DropdownMenuLabel className="font-normal">
            <span className="block truncate text-sm font-semibold text-asde-ink">
              {displayName}
            </span>
            <span className="mt-0.5 block truncate text-xs font-normal text-asde-muted-strong">
              {email}
            </span>
          </DropdownMenuLabel>
          <DropdownMenuSeparator />
          <DropdownMenuItem asChild>
            <Link to="/settings">
              <Settings
                aria-hidden="true"
                className="h-4 w-4 text-asde-muted-strong"
              />
              Settings
            </Link>
          </DropdownMenuItem>
          <DropdownMenuItem
            variant="destructive"
            onSelect={() => {
              void signOut()
            }}
          >
            <LogOut aria-hidden="true" className="h-4 w-4" />
            Sign out
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
    </header>
  )
}

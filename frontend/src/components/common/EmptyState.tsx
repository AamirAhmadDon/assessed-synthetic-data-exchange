import type { LucideIcon } from 'lucide-react'
import type { ReactNode } from 'react'

import { cn } from '@/lib/utils'

interface EmptyStateProps {
  icon?: LucideIcon
  title: string
  description?: string
  action?: ReactNode
  className?: string
}

export function EmptyState({
  icon: Icon,
  title,
  description,
  action,
  className,
}: EmptyStateProps) {
  return (
    <div
      className={cn(
        'flex flex-col items-center justify-center px-6 py-12 text-center',
        className,
      )}
    >
      {Icon ? (
        <div className="mb-4 flex h-11 w-11 items-center justify-center rounded-lg border border-asde-border bg-asde-workspace/60 text-asde-copper-strong">
          <Icon aria-hidden="true" className="h-5 w-5" />
        </div>
      ) : null}
      <h2 className="text-base font-semibold text-asde-ink">{title}</h2>
      {description ? (
        <p className="mt-1.5 max-w-md text-sm leading-6 text-asde-muted-strong">
          {description}
        </p>
      ) : null}
      {action ? <div className="mt-5">{action}</div> : null}
    </div>
  )
}

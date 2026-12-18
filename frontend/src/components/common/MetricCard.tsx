import type { LucideIcon } from 'lucide-react'
import type { ReactNode } from 'react'

import { Card, CardContent } from '@/components/ui/card'
import { cn } from '@/lib/utils'

interface MetricCardProps {
  label: string
  value: ReactNode
  description?: string
  icon?: LucideIcon
  className?: string
}

export function MetricCard({
  label,
  value,
  description,
  icon: Icon,
  className,
}: MetricCardProps) {
  return (
    <Card className={cn('min-w-0', className)}>
      <CardContent className="p-5">
        <div className="flex items-start justify-between gap-3">
          <p className="text-xs font-semibold uppercase tracking-[0.08em] text-asde-muted-strong">
            {label}
          </p>
          {Icon ? (
            <Icon
              aria-hidden="true"
              className="h-4 w-4 shrink-0 text-asde-muted"
            />
          ) : null}
        </div>
        <div className="mt-2.5 text-2xl font-semibold tracking-tight text-asde-ink">
          {value}
        </div>
        {description ? (
          <p className="mt-1.5 text-xs leading-5 text-asde-muted-strong">
            {description}
          </p>
        ) : null}
      </CardContent>
    </Card>
  )
}

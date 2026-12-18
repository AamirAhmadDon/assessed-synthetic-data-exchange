import { cn } from '@/lib/utils'

interface BrandMarkProps {
  surface?: 'dark' | 'light'
  showSubtitle?: boolean
  className?: string
}

export function BrandMark({
  surface = 'dark',
  showSubtitle = true,
  className,
}: BrandMarkProps) {
  const isDark = surface === 'dark'

  return (
    <div className={cn('flex min-w-0 items-center gap-3', className)}>
      <span
        aria-hidden="true"
        className={cn(
          'flex h-9 w-9 shrink-0 items-center justify-center rounded-md border text-sm font-bold tracking-tight',
          isDark
            ? 'border-asde-copper/60 bg-asde-charcoal text-asde-card'
            : 'border-transparent bg-asde-primary text-asde-card',
        )}
      >
        A
      </span>
      <span className="min-w-0">
        <span
          className={cn(
            'block text-sm font-semibold uppercase tracking-[0.22em]',
            isDark ? 'text-asde-card' : 'text-asde-ink',
          )}
        >
          ASDE
        </span>
        {showSubtitle ? (
          <span
            className={cn(
              'mt-0.5 block text-[11px] leading-4',
              isDark ? 'text-asde-sidebar-muted' : 'text-asde-muted-strong',
            )}
          >
            Assessed Synthetic Data Exchange
          </span>
        ) : null}
      </span>
    </div>
  )
}

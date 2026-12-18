import { cn } from '@/lib/utils'

export type StatusTone = 'neutral' | 'success' | 'warning' | 'danger' | 'info'

const toneClasses: Record<StatusTone, { badge: string; dot: string }> = {
  neutral: {
    badge: 'border-asde-border bg-[#ece8e2] text-asde-muted-strong',
    dot: 'bg-asde-muted-strong',
  },
  success: {
    badge: 'border-asde-success/25 bg-asde-success-soft text-asde-success',
    dot: 'bg-asde-success',
  },
  warning: {
    badge: 'border-asde-warning/25 bg-asde-warning-soft text-asde-warning',
    dot: 'bg-asde-warning',
  },
  danger: {
    badge: 'border-asde-danger/25 bg-asde-danger-soft text-asde-danger',
    dot: 'bg-asde-danger',
  },
  info: {
    badge: 'border-asde-copper/25 bg-asde-copper-soft text-asde-copper-deep',
    dot: 'bg-asde-copper',
  },
}

interface StatusIndicatorProps {
  tone?: StatusTone
  label: string
  className?: string
}

export function StatusIndicator({
  tone = 'neutral',
  label,
  className,
}: StatusIndicatorProps) {
  const styles = toneClasses[tone]

  return (
    <span
      className={cn(
        'inline-flex items-center gap-1.5 whitespace-nowrap rounded-full border px-2.5 py-0.5 text-xs font-medium leading-5',
        styles.badge,
        className,
      )}
    >
      <span
        aria-hidden="true"
        className={cn('h-1.5 w-1.5 shrink-0 rounded-full', styles.dot)}
      />
      {label}
    </span>
  )
}

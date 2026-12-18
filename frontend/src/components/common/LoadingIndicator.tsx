import { LoaderCircle } from 'lucide-react'

import { BrandMark } from '@/components/common/BrandMark'
import { cn } from '@/lib/utils'

const sizeClasses = {
  sm: 'h-3.5 w-3.5',
  md: 'h-4 w-4',
  lg: 'h-5 w-5',
} as const

interface LoadingIndicatorProps {
  label?: string
  showLabel?: boolean
  size?: keyof typeof sizeClasses
  className?: string
}

export function LoadingIndicator({
  label = 'Loading...',
  showLabel = false,
  size = 'md',
  className,
}: LoadingIndicatorProps) {
  return (
    <span
      role="status"
      aria-live="polite"
      className={cn(
        'inline-flex items-center gap-2 text-sm text-asde-muted-strong',
        className,
      )}
    >
      <LoaderCircle
        aria-hidden="true"
        className={cn('animate-spin text-asde-copper-strong', sizeClasses[size])}
      />
      {showLabel ? <span>{label}</span> : <span className="sr-only">{label}</span>}
    </span>
  )
}

interface FullPageLoaderProps {
  label?: string
}

export function FullPageLoader({
  label = 'Loading your workspace...',
}: FullPageLoaderProps) {
  return (
    <div className="flex min-h-dvh flex-col items-center justify-center gap-5 bg-asde-workspace px-6 text-center">
      <BrandMark surface="light" />
      <LoadingIndicator label={label} showLabel />
    </div>
  )
}

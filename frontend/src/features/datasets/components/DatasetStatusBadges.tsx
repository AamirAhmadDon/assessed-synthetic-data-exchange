import { StatusIndicator } from '@/components/common/StatusIndicator'

import {
  getProfileStatusLabel,
  getProfileStatusTone,
  getValidationStatusLabel,
  getValidationStatusTone,
} from '../lib/datasetPresentation'

interface ProfileStatusBadgeProps {
  status: string
  label?: string
  className?: string
}

export function ProfileStatusBadge({
  status,
  label,
  className,
}: ProfileStatusBadgeProps) {
  return (
    <StatusIndicator
      tone={getProfileStatusTone(status)}
      label={label || getProfileStatusLabel(status)}
      className={className}
    />
  )
}

interface ValidationStatusBadgeProps {
  status: string
  label?: string
  className?: string
}

export function ValidationStatusBadge({
  status,
  label,
  className,
}: ValidationStatusBadgeProps) {
  return (
    <StatusIndicator
      tone={getValidationStatusTone(status)}
      label={label || getValidationStatusLabel(status)}
      className={className}
    />
  )
}

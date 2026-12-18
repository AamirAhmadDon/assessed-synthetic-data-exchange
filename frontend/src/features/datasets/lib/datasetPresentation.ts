import type { StatusTone } from '@/components/common/StatusIndicator'

export const PROFILE_STATUS_LABELS: Record<string, string> = {
  not_profiled: 'Not profiled',
  profiling: 'Profiling',
  completed: 'Completed',
  failed: 'Failed',
}

export const VALIDATION_STATUS_LABELS: Record<string, string> = {
  uploaded: 'Uploaded',
  validating: 'Validating',
  validated: 'Validated',
  failed: 'Failed',
}

export const DATA_TYPE_LABELS: Record<string, string> = {
  integer: 'Integer',
  float: 'Float',
  boolean: 'Boolean',
  datetime: 'Datetime',
  categorical: 'Categorical',
  string: 'String',
  unknown: 'Unknown',
}

export function getProfileStatusTone(status: string): StatusTone {
  switch (status) {
    case 'completed':
      return 'success'
    case 'failed':
      return 'danger'
    case 'profiling':
      return 'info'
    default:
      return 'neutral'
  }
}

export function getProfileStatusLabel(status: string): string {
  return PROFILE_STATUS_LABELS[status] ?? status
}

export function getValidationStatusTone(status: string): StatusTone {
  switch (status) {
    case 'validated':
      return 'success'
    case 'failed':
      return 'danger'
    case 'validating':
      return 'info'
    default:
      return 'neutral'
  }
}

export function getValidationStatusLabel(status: string): string {
  return VALIDATION_STATUS_LABELS[status] ?? status
}

export function formatDataType(dataType: string): string {
  return DATA_TYPE_LABELS[dataType] ?? dataType
}

export function formatFileFormat(fileFormat: string): string {
  const trimmed = fileFormat.trim()
  if (!trimmed) return '—'
  return trimmed.toUpperCase()
}

export function getFindingTone(severity: string): StatusTone {
  switch (severity) {
    case 'warning':
      return 'warning'
    case 'error':
    case 'critical':
      return 'danger'
    case 'info':
      return 'info'
    default:
      return 'neutral'
  }
}

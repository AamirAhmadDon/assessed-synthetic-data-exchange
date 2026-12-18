import type { AuthUser, UserRole } from '@/features/auth/types/auth'

const ROLE_LABELS: Record<UserRole, string> = {
  member: 'Member',
  researcher: 'Researcher',
  admin: 'Administrator',
}

export function getDisplayName(
  user: Pick<AuthUser, 'first_name' | 'last_name' | 'username'>,
): string {
  const fullName = [user.first_name, user.last_name]
    .map((part) => part.trim())
    .filter(Boolean)
    .join(' ')
  return fullName || user.username
}

export function getInitials(
  user: Pick<AuthUser, 'first_name' | 'last_name' | 'username'>,
): string {
  const name = getDisplayName(user)
  const words = name.trim().split(/\s+/).filter(Boolean)
  if (words.length === 0) return 'U'
  if (words.length === 1) return words[0]!.slice(0, 2).toUpperCase()
  return `${words[0]![0] ?? ''}${words[words.length - 1]![0] ?? ''}`.toUpperCase()
}

export function getRoleLabel(
  user: Pick<AuthUser, 'role' | 'is_admin'>,
): string {
  if (user.is_admin) return 'Administrator'
  return ROLE_LABELS[user.role] ?? 'Member'
}

export function formatDate(value: string): string {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'
  return new Intl.DateTimeFormat('en-US', {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    timeZone: 'UTC',
  }).format(date)
}

export function formatDateTime(value: string): string {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'
  return new Intl.DateTimeFormat('en-US', {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
    timeZone: 'UTC',
    timeZoneName: 'short',
  }).format(date)
}

const FILE_SIZE_UNITS = ['B', 'KB', 'MB', 'GB', 'TB'] as const

export function formatFileSize(
  bytes: number | null | undefined,
): string {
  if (bytes === null || bytes === undefined || !Number.isFinite(bytes)) {
    return '—'
  }
  if (bytes < 0) return '—'
  if (bytes === 0) return '0 B'

  let value = bytes
  let unitIndex = 0
  while (value >= 1024 && unitIndex < FILE_SIZE_UNITS.length - 1) {
    value /= 1024
    unitIndex += 1
  }

  const formatted =
    unitIndex === 0
      ? Math.round(value).toLocaleString('en-US')
      : new Intl.NumberFormat('en-US', {
          maximumFractionDigits: value >= 100 ? 0 : 1,
        }).format(value)
  return `${formatted} ${FILE_SIZE_UNITS[unitIndex]}`
}

export function formatNumber(
  value: number | null | undefined,
  options?: Intl.NumberFormatOptions,
): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return '—'
  }
  return new Intl.NumberFormat('en-US', options).format(value)
}

export function formatStatistic(value: number | null | undefined): string {
  return formatNumber(value, { maximumFractionDigits: 4 })
}

export function formatPercentage(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return '—'
  }
  return `${formatNumber(value, { maximumFractionDigits: 2 })}%`
}

export function formatDurationMs(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return '—'
  }
  if (value < 1000) {
    return `${formatNumber(Math.round(value))} ms`
  }
  return `${formatNumber(value / 1000, { maximumFractionDigits: 2 })} s`
}

export function getErrorMessage(error: unknown, fallback: string): string {
  if (error instanceof Error && error.message.trim()) {
    return error.message
  }
  return fallback
}

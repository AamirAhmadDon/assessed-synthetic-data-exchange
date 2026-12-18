import axios from 'axios'

interface ApiErrorInit {
  message: string
  status?: number | null
  code?: string | null
  fieldErrors?: Record<string, string[]>
  isNetworkError?: boolean
  isTimeout?: boolean
  isCanceled?: boolean
  details?: unknown
}

/**
 * Normalised error surfaced by the API layer.
 * Supports DRF `detail`, DRF field errors and ASDE `{code, message, errors}`
 * error bodies, plus network and timeout failures.
 */
export class ApiError extends Error {
  readonly status: number | null
  readonly code: string | null
  readonly fieldErrors: Record<string, string[]>
  readonly isNetworkError: boolean
  readonly isTimeout: boolean
  readonly isCanceled: boolean
  readonly details: unknown

  constructor(init: ApiErrorInit) {
    super(init.message)
    this.name = 'ApiError'
    this.status = init.status ?? null
    this.code = init.code ?? null
    this.fieldErrors = init.fieldErrors ?? {}
    this.isNetworkError = init.isNetworkError ?? false
    this.isTimeout = init.isTimeout ?? false
    this.isCanceled = init.isCanceled ?? false
    this.details = init.details
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function toStringArray(value: unknown): string[] {
  if (typeof value === 'string') {
    const trimmed = value.trim()
    return trimmed ? [trimmed] : []
  }
  if (Array.isArray(value)) {
    return value.flatMap((item) => toStringArray(item))
  }
  return []
}

export function extractFieldErrors(data: unknown): Record<string, string[]> {
  if (!isRecord(data)) return {}

  const ignoredKeys = new Set(['code', 'message', 'errors', 'detail'])
  const fieldErrors: Record<string, string[]> = {}

  for (const [key, value] of Object.entries(data)) {
    if (ignoredKeys.has(key)) continue
    const messages = toStringArray(value)
    if (messages.length > 0) {
      fieldErrors[key] = messages
    }
  }

  return fieldErrors
}

function defaultMessageForStatus(status: number | null): string {
  switch (status) {
    case 400:
      return 'The request could not be processed. Please review your input and try again.'
    case 401:
      return 'Your session is not valid. Please sign in again.'
    case 403:
      return 'You do not have permission to perform this action.'
    case 404:
      return 'The requested resource could not be found.'
    case 405:
      return 'This action is not supported by the server.'
    case 409:
      return 'The request could not be completed because the resource is in a conflicting state.'
    case 413:
      return 'The request is too large to process.'
    case 429:
      return 'Too many requests. Please wait a moment and try again.'
    case 503:
      return 'The ASDE service is temporarily unavailable. Please try again shortly.'
    case 504:
      return 'The ASDE service did not respond in time. Please try again.'
    default:
      if (status !== null && status >= 500) {
        return 'The ASDE server encountered an error. Please try again.'
      }
      return 'Something went wrong. Please try again.'
  }
}

function extractMessage(
  data: unknown,
  status: number | null,
  fieldErrors: Record<string, string[]>,
): string {
  if (isRecord(data)) {
    if (typeof data.message === 'string' && data.message.trim()) {
      return data.message.trim()
    }
    if (typeof data.detail === 'string' && data.detail.trim()) {
      return data.detail.trim()
    }
    const firstFieldMessage = Object.values(fieldErrors)[0]?.[0]
    if (firstFieldMessage) return firstFieldMessage
  }

  if (typeof data === 'string') {
    const trimmed = data.trim()
    if (trimmed && trimmed.length <= 300 && !trimmed.startsWith('<')) {
      return trimmed
    }
  }

  return defaultMessageForStatus(status)
}

export function toApiError(error: unknown): ApiError {
  if (error instanceof ApiError) return error

  if (axios.isAxiosError(error)) {
    if (axios.isCancel(error) || error.code === 'ERR_CANCELED') {
      return new ApiError({
        message: 'The request was cancelled.',
        code: error.code ?? 'ERR_CANCELED',
        isCanceled: true,
      })
    }

    const response = error.response
    const isTimeout = error.code === 'ECONNABORTED' || error.code === 'ETIMEDOUT'

    if (!response) {
      if (isTimeout) {
        return new ApiError({
          message:
            'The request timed out. Please check your connection and try again.',
          code: error.code ?? null,
          isTimeout: true,
        })
      }
      return new ApiError({
        message:
          'Unable to reach the ASDE server. Check your connection and try again.',
        code: error.code ?? null,
        isNetworkError: true,
      })
    }

    const status = response.status
    const data: unknown = response.data
    const fieldErrors =
      status >= 400 && status < 500 ? extractFieldErrors(data) : {}
    const record = isRecord(data) ? data : null
    const backendCode =
      record && typeof record.code === 'string' ? record.code : null

    return new ApiError({
      message: extractMessage(data, status, fieldErrors),
      status,
      code: backendCode,
      fieldErrors,
      details: data,
    })
  }

  return new ApiError({
    message: 'An unexpected error occurred. Please try again.',
    details: error,
  })
}

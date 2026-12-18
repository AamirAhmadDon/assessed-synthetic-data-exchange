export interface ApiConfig {
  baseUrl: string
  timeoutMs: number
}

export interface ApiEnv {
  VITE_API_BASE_URL?: string
  VITE_API_TIMEOUT_MS?: string
  VITE_MAX_UPLOAD_SIZE_BYTES?: string
}

export const DEFAULT_API_BASE_URL = '/api/v1'
export const DEFAULT_API_TIMEOUT_MS = 15_000
export const DEFAULT_MAX_UPLOAD_SIZE_BYTES = 25 * 1024 * 1024
export const DATASET_PAGE_SIZE = 20

function normalizeBaseUrl(value: string | undefined): string {
  const trimmed = value?.trim()
  if (!trimmed) return DEFAULT_API_BASE_URL
  return trimmed.replace(/\/+$/, '')
}

function parseTimeoutMs(value: string | undefined): number {
  if (!value) return DEFAULT_API_TIMEOUT_MS
  const parsed = Number(value)
  if (!Number.isFinite(parsed) || parsed <= 0) return DEFAULT_API_TIMEOUT_MS
  return Math.floor(parsed)
}

export function resolveApiConfig(env: ApiEnv): ApiConfig {
  return {
    baseUrl: normalizeBaseUrl(env.VITE_API_BASE_URL),
    timeoutMs: parseTimeoutMs(env.VITE_API_TIMEOUT_MS),
  }
}

export const apiConfig: ApiConfig = resolveApiConfig(import.meta.env)

export interface UploadConfig {
  maxFileSizeBytes: number
}

function parsePositiveInteger(value: string | undefined, fallback: number): number {
  if (!value) return fallback
  const parsed = Number(value)
  if (!Number.isFinite(parsed) || parsed <= 0) return fallback
  return Math.floor(parsed)
}

/**
 * Client-side mirror of the backend `ASDE_MAX_UPLOAD_SIZE_BYTES` setting.
 * The backend remains authoritative; this only prevents avoidable uploads.
 */
export function resolveUploadConfig(env: ApiEnv): UploadConfig {
  return {
    maxFileSizeBytes: parsePositiveInteger(
      env.VITE_MAX_UPLOAD_SIZE_BYTES,
      DEFAULT_MAX_UPLOAD_SIZE_BYTES,
    ),
  }
}

export const uploadConfig: UploadConfig = resolveUploadConfig(import.meta.env)

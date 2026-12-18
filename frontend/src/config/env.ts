export interface ApiConfig {
  baseUrl: string
  timeoutMs: number
}

export interface ApiEnv {
  VITE_API_BASE_URL?: string
  VITE_API_TIMEOUT_MS?: string
}

export const DEFAULT_API_BASE_URL = '/api/v1'
export const DEFAULT_API_TIMEOUT_MS = 15_000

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

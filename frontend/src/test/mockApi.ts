import {
  AxiosError,
  type AxiosResponse,
  type InternalAxiosRequestConfig,
} from 'axios'

import { apiClient } from '@/lib/api/client'

export interface MockApiResult {
  status?: number
  data?: unknown
  headers?: Record<string, string>
}

export type MockApiHandler = (
  config: InternalAxiosRequestConfig,
) => MockApiResult | Promise<MockApiResult>

export class MockNetworkError extends Error {
  readonly code: string

  constructor(code = 'ERR_NETWORK') {
    super(
      code === 'ECONNABORTED'
        ? 'timeout of 15000ms exceeded'
        : 'Network Error',
    )
    this.name = 'MockNetworkError'
    this.code = code
  }
}

let activeRestore: (() => void) | null = null

/**
 * Replaces the Axios adapter on the real `apiClient` so tests exercise the
 * actual request/response interceptors, error normalisation and services.
 */
export function installMockApi(handler: MockApiHandler) {
  restoreMockApi()

  const previousAdapter = apiClient.defaults.adapter
  const calls: InternalAxiosRequestConfig[] = []

  const adapter = async (
    config: InternalAxiosRequestConfig,
  ): Promise<AxiosResponse> => {
    calls.push(config)

    let result: MockApiResult
    try {
      result = await handler(config)
    } catch (error) {
      if (error instanceof MockNetworkError) {
        throw new AxiosError(error.message, error.code, config, null)
      }
      throw error
    }

    const status = result.status ?? 200
    const response: AxiosResponse = {
      data: result.data ?? null,
      status,
      statusText: status >= 200 && status < 300 ? 'OK' : 'Error',
      headers: result.headers ?? {},
      config,
    }

    if (status >= 200 && status < 300) {
      return response
    }

    throw new AxiosError(
      `Request failed with status code ${status}`,
      status >= 500 ? 'ERR_BAD_RESPONSE' : 'ERR_BAD_REQUEST',
      config,
      null,
      response,
    )
  }

  const restore = () => {
    apiClient.defaults.adapter = previousAdapter
    if (activeRestore === restore) {
      activeRestore = null
    }
  }

  activeRestore = restore
  apiClient.defaults.adapter = adapter

  return { calls, restore }
}

export function restoreMockApi(): void {
  activeRestore?.()
}

export function readJsonBody<T>(config: InternalAxiosRequestConfig): T {
  const body: unknown = config.data
  if (typeof body === 'string') {
    return JSON.parse(body) as T
  }
  return body as T
}

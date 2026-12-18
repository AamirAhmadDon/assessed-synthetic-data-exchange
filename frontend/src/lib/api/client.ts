import axios from 'axios'

import { apiConfig } from '@/config/env'

import { setupApiInterceptors } from './interceptors'

/**
 * Central Axios instance for the ASDE REST API.
 *
 * Endpoints are relative to `/api/v1` by default. In development the Vite
 * dev-server proxy forwards `/api` to the Django backend, so no CORS changes
 * are required. Set VITE_API_BASE_URL for same-origin production deployments
 * behind a reverse proxy or for a separately configured backend origin.
 */
export const apiClient = axios.create({
  baseURL: apiConfig.baseUrl,
  timeout: apiConfig.timeoutMs,
  withCredentials: false,
  headers: {
    Accept: 'application/json',
  },
})

setupApiInterceptors(apiClient)

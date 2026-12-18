import { apiClient } from '@/lib/api/client'
import type { HealthResponse } from '@/types/api'

export const overviewService = {
  async getHealth(): Promise<HealthResponse> {
    const { data } = await apiClient.get<HealthResponse>('/health/')
    return data
  },
}

import { apiClient } from '@/lib/api/client'

import type { ProfilingReport } from '../types/profiling'

function profilePath(datasetId: string): string {
  return `/datasets/${encodeURIComponent(datasetId)}/profile/`
}

export const profilingService = {
  async getLatestReport(
    datasetId: string,
    signal?: AbortSignal,
  ): Promise<ProfilingReport> {
    const { data } = await apiClient.get<ProfilingReport>(
      profilePath(datasetId),
      { signal },
    )
    return data
  },

  async generateReport(datasetId: string): Promise<ProfilingReport> {
    // POST /datasets/{id}/profile/ takes no request body. The backend validates
    // the dataset first when necessary, then computes and stores a new report
    // synchronously and returns it with HTTP 201.
    const { data } = await apiClient.post<ProfilingReport>(
      profilePath(datasetId),
    )
    return data
  },
}

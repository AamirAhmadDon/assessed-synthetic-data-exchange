import { useQuery } from '@tanstack/react-query'

import { profilingService } from '../services/profilingService'
import { profilingKeys } from './profilingKeys'

interface UseLatestProfileQueryOptions {
  enabled?: boolean
}

export function useLatestProfileQuery(
  datasetId: string | undefined,
  options: UseLatestProfileQueryOptions = {},
) {
  return useQuery({
    queryKey: profilingKeys.detail(datasetId ?? ''),
    queryFn: ({ signal }) =>
      profilingService.getLatestReport(datasetId ?? '', signal),
    enabled: Boolean(datasetId) && (options.enabled ?? true),
  })
}

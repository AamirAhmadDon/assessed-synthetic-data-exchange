import { useQuery } from '@tanstack/react-query'

import { overviewService } from '../services/overviewService'

export const healthQueryKey = ['overview', 'health'] as const

export function useHealthQuery() {
  return useQuery({
    queryKey: healthQueryKey,
    queryFn: () => overviewService.getHealth(),
    staleTime: 30_000,
    retry: false,
  })
}

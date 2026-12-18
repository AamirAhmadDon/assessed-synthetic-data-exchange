import { useMutation, useQueryClient } from '@tanstack/react-query'

import { datasetKeys } from '@/features/datasets/hooks/datasetKeys'

import { profilingService } from '../services/profilingService'
import { profilingKeys } from './profilingKeys'

export function useGenerateProfileMutation() {
  const queryClient = useQueryClient()

  const refreshDatasetQueries = async (datasetId: string) => {
    await Promise.all([
      queryClient.invalidateQueries({
        queryKey: datasetKeys.detail(datasetId),
      }),
      queryClient.invalidateQueries({ queryKey: datasetKeys.lists() }),
    ])
  }

  return useMutation({
    mutationFn: (datasetId: string) =>
      profilingService.generateReport(datasetId),
    onSuccess: async (report, datasetId) => {
      queryClient.setQueryData(profilingKeys.detail(datasetId), report)
      await refreshDatasetQueries(datasetId)
    },
    onError: async (_error, datasetId) => {
      // The backend records profile_status/profile_error on failure (and
      // validation status if it had to validate first), so refresh metadata.
      await refreshDatasetQueries(datasetId)
    },
  })
}

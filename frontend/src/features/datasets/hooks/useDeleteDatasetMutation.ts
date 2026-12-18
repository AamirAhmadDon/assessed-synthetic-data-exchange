import { useMutation, useQueryClient } from '@tanstack/react-query'

import { profilingKeys } from '@/features/profiling/hooks/profilingKeys'

import { datasetService } from '../services/datasetService'
import { datasetKeys } from './datasetKeys'

export function useDeleteDatasetMutation() {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (datasetId: string) => datasetService.deleteDataset(datasetId),
    onSuccess: async (_data, datasetId) => {
      queryClient.removeQueries({
        queryKey: datasetKeys.detail(datasetId),
      })
      queryClient.removeQueries({
        queryKey: profilingKeys.detail(datasetId),
      })
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: datasetKeys.lists() }),
        queryClient.invalidateQueries({ queryKey: profilingKeys.all }),
      ])
    },
  })
}

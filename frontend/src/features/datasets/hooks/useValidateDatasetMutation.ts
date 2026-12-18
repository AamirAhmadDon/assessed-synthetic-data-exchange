import { useMutation, useQueryClient } from '@tanstack/react-query'

import { profilingKeys } from '@/features/profiling/hooks/profilingKeys'

import { datasetService } from '../services/datasetService'
import { datasetKeys } from './datasetKeys'

export function useValidateDatasetMutation() {
  const queryClient = useQueryClient()

  const refreshDatasetQueries = async (datasetId: string) => {
    queryClient.removeQueries({
      queryKey: profilingKeys.detail(datasetId),
    })
    await Promise.all([
      queryClient.invalidateQueries({
        queryKey: datasetKeys.detail(datasetId),
      }),
      queryClient.invalidateQueries({ queryKey: datasetKeys.lists() }),
      queryClient.invalidateQueries({ queryKey: profilingKeys.all }),
    ])
  }

  return useMutation({
    mutationFn: (datasetId: string) =>
      datasetService.validateDataset(datasetId),
    onSuccess: async (dataset) => {
      queryClient.setQueryData(datasetKeys.detail(dataset.id), dataset)
      await refreshDatasetQueries(dataset.id)
    },
    onError: async (_error, datasetId) => {
      // A failed validation can change persisted dataset status and
      // validation_errors on the backend, so refresh the visible state.
      await refreshDatasetQueries(datasetId)
    },
  })
}

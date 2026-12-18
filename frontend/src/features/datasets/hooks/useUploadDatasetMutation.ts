import { useMutation, useQueryClient } from '@tanstack/react-query'

import { datasetKeys } from '@/features/datasets/hooks/datasetKeys'
import { profilingKeys } from '@/features/profiling/hooks/profilingKeys'

import { datasetService } from '../services/datasetService'
import type {
  UploadDatasetInput,
  UploadDatasetRequestOptions,
} from '../types/dataset'

export interface UploadDatasetVariables
  extends UploadDatasetInput,
    UploadDatasetRequestOptions {}

export function useUploadDatasetMutation() {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: ({ file, name, description, ...options }: UploadDatasetVariables) =>
      datasetService.uploadDataset({ file, name, description }, options),
    onSuccess: async (dataset) => {
      queryClient.setQueryData(datasetKeys.detail(dataset.id), dataset)
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: datasetKeys.lists() }),
        queryClient.invalidateQueries({ queryKey: profilingKeys.all }),
      ])
    },
  })
}

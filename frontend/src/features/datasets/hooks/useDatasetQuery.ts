import { useQuery } from '@tanstack/react-query'

import { datasetService } from '../services/datasetService'
import { datasetKeys } from './datasetKeys'

export function useDatasetQuery(datasetId: string | undefined) {
  return useQuery({
    queryKey: datasetKeys.detail(datasetId ?? ''),
    queryFn: ({ signal }) => datasetService.getDataset(datasetId ?? '', signal),
    enabled: Boolean(datasetId),
  })
}

import { useQuery } from '@tanstack/react-query'

import { DATASET_PAGE_SIZE } from '@/config/env'

import { datasetService } from '../services/datasetService'
import { datasetKeys } from './datasetKeys'

export function useDatasetsQuery(page = 1) {
  return useQuery({
    queryKey: datasetKeys.list(page),
    queryFn: ({ signal }) =>
      datasetService.listDatasets(
        { page, pageSize: DATASET_PAGE_SIZE },
        signal,
      ),
  })
}

import type {
  Dataset,
  DatasetListParams,
  DatasetValidationIssue,
  UploadDatasetInput,
  UploadDatasetRequestOptions,
} from '../types/dataset'

import { DATASET_PAGE_SIZE } from '@/config/env'
import { apiClient } from '@/lib/api/client'
import type { PaginatedResponse } from '@/types/api'

function datasetPath(datasetId: string): string {
  return `/datasets/${encodeURIComponent(datasetId)}/`
}

export const datasetService = {
  async listDatasets(
    params: DatasetListParams = {},
    signal?: AbortSignal,
  ): Promise<PaginatedResponse<Dataset>> {
    const { data } = await apiClient.get<PaginatedResponse<Dataset>>(
      '/datasets/',
      {
        params: {
          page: params.page ?? 1,
          page_size: params.pageSize ?? DATASET_PAGE_SIZE,
        },
        signal,
      },
    )
    return data
  },

  async getDataset(datasetId: string, signal?: AbortSignal): Promise<Dataset> {
    const { data } = await apiClient.get<Dataset>(datasetPath(datasetId), {
      signal,
    })
    return data
  },

  async uploadDataset(
    input: UploadDatasetInput,
    options: UploadDatasetRequestOptions = {},
  ): Promise<Dataset> {
    const formData = new FormData()
    formData.append('file', input.file)

    const name = input.name?.trim()
    if (name) formData.append('name', name)

    const description = input.description?.trim()
    if (description) formData.append('description', description)

    // No explicit Content-Type header: the browser/Axios must generate the
    // multipart boundary for FormData.
    const { data } = await apiClient.post<Dataset>('/datasets/', formData, {
      signal: options.signal,
      onUploadProgress: options.onUploadProgress
        ? (event) => {
            options.onUploadProgress?.({
              loaded: event.loaded,
              total: event.total,
            })
          }
        : undefined,
    })
    return data
  },

  async deleteDataset(datasetId: string): Promise<void> {
    await apiClient.delete(datasetPath(datasetId))
  },

  async validateDataset(datasetId: string): Promise<Dataset> {
    const { data } = await apiClient.post<Dataset>(
      `${datasetPath(datasetId)}validate/`,
    )
    return data
  },
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

/**
 * Extracts structured CSV validation issues from an ApiError.details body:
 * `{ code: "dataset_invalid", message, errors: [{ code, message, ... }] }`.
 */
export function extractDatasetValidationIssues(
  details: unknown,
): DatasetValidationIssue[] {
  if (!isRecord(details) || !Array.isArray(details.errors)) return []

  const issues: DatasetValidationIssue[] = []
  for (const item of details.errors) {
    if (!isRecord(item)) continue
    if (typeof item.code !== 'string' || typeof item.message !== 'string') {
      continue
    }
    const issue: DatasetValidationIssue = {
      code: item.code,
      message: item.message,
    }
    if (typeof item.row_number === 'number') {
      issue.row_number = item.row_number
    }
    if (typeof item.column === 'string') {
      issue.column = item.column
    }
    issues.push(issue)
  }
  return issues
}

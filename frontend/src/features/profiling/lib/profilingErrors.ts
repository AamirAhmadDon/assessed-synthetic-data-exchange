import { extractDatasetValidationIssues } from '@/features/datasets/services/datasetService'
import type { DatasetValidationIssue } from '@/features/datasets/types/dataset'
import { ApiError } from '@/lib/api/errors'

export interface MappedProfileRunError {
  formError: string
  validationIssues: DatasetValidationIssue[]
}

export function isNotFoundError(error: unknown): boolean {
  return error instanceof ApiError && error.status === 404
}

/**
 * POST /datasets/{id}/profile/ can fail with either a structured dataset
 * validation error (HTTP 400) or a safe profiling failure message (HTTP 500).
 */
export function mapProfileRunError(
  error: unknown,
  fallback = 'Profiling could not be completed. Please try again.',
): MappedProfileRunError {
  if (!(error instanceof ApiError)) {
    if (error instanceof Error && error.message.trim()) {
      return { formError: error.message, validationIssues: [] }
    }
    return { formError: fallback, validationIssues: [] }
  }

  return {
    formError: error.message || fallback,
    validationIssues: extractDatasetValidationIssues(error.details),
  }
}

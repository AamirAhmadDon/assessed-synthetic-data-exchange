import { ApiError } from '@/lib/api/errors'

import { extractDatasetValidationIssues } from '../services/datasetService'
import type { DatasetValidationIssue } from '../types/dataset'

export type UploadFieldName = 'file' | 'name' | 'description'

const UPLOAD_FIELDS: readonly UploadFieldName[] = [
  'file',
  'name',
  'description',
]

export interface MappedUploadError {
  fieldErrors: Partial<Record<UploadFieldName, string>>
  formError: string | null
  validationIssues: DatasetValidationIssue[]
}

/**
 * Maps normalised dataset upload errors onto the upload form. DRF serializer
 * field errors attach to their controls; structured CSV validation issues are
 * returned separately so every issue can be listed for the user.
 */
export function mapUploadServerError(error: unknown): MappedUploadError {
  if (!(error instanceof ApiError)) {
    return {
      fieldErrors: {},
      formError: 'Something went wrong while uploading. Please try again.',
      validationIssues: [],
    }
  }

  const validationIssues = extractDatasetValidationIssues(error.details)
  const fieldErrors: Partial<Record<UploadFieldName, string>> = {}
  const unmappedMessages: string[] = []

  for (const [key, messages] of Object.entries(error.fieldErrors)) {
    const message = messages[0]
    if (!message) continue
    if ((UPLOAD_FIELDS as readonly string[]).includes(key)) {
      fieldErrors[key as UploadFieldName] = message
    } else {
      unmappedMessages.push(message)
    }
  }

  const hasFieldErrors = Object.keys(fieldErrors).length > 0
  let formError: string | null
  if (validationIssues.length > 0) {
    formError = error.message
  } else if (unmappedMessages.length > 0) {
    formError = unmappedMessages.join(' ')
  } else if (hasFieldErrors) {
    formError = null
  } else {
    formError = error.message
  }

  return { fieldErrors, formError, validationIssues }
}

export function getDatasetErrorMessage(error: unknown, fallback: string): string {
  if (error instanceof ApiError) {
    return error.message || fallback
  }
  if (error instanceof Error && error.message.trim()) {
    return error.message
  }
  return fallback
}

export function getDatasetErrorStatus(error: unknown): number | null {
  return error instanceof ApiError ? error.status : null
}

export function isCanceledApiError(error: unknown): boolean {
  return error instanceof ApiError && error.isCanceled
}

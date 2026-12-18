export type DatasetStatus = 'uploaded' | 'validating' | 'validated' | 'failed'

export type ProfileStatus =
  | 'not_profiled'
  | 'profiling'
  | 'completed'
  | 'failed'

export type InferredDataType =
  | 'integer'
  | 'float'
  | 'boolean'
  | 'datetime'
  | 'categorical'
  | 'string'
  | 'unknown'

export interface DatasetColumnSchema {
  name: string
  position: number
  inferred_type: InferredDataType | string
  nullable: boolean
}

export interface DatasetValidationIssue {
  code: string
  message: string
  row_number?: number
  column?: string
}

export interface Dataset {
  id: string
  owner_username: string
  name: string
  description: string
  original_filename: string
  file_format: string
  file_size: number
  record_count: number | null
  column_count: number | null
  schema: DatasetColumnSchema[]
  status: DatasetStatus | string
  status_display: string
  validation_errors: DatasetValidationIssue[]
  profile_status: ProfileStatus | string
  profile_status_display: string
  profile_error: string
  created_at: string
  updated_at: string
}

export interface DatasetListParams {
  page?: number
  pageSize?: number
}

export interface UploadDatasetInput {
  file: File
  name?: string
  description?: string
}

export type UploadProgressHandler = (progress: {
  loaded: number
  total?: number
}) => void

export interface UploadDatasetRequestOptions {
  onUploadProgress?: UploadProgressHandler
  signal?: AbortSignal
}

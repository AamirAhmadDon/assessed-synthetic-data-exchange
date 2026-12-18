export interface PaginatedResponse<T> {
  count: number
  next: string | null
  previous: string | null
  results: T[]
}

export interface HealthResponse {
  status: string
  database: string
}

export interface StructuredErrorDetail {
  code: string
  message: string
}

export interface ProfileSummary {
  total_records: number
  total_columns: number
  duplicate_record_count: number
  duplicate_percentage: number | null
  total_missing_values: number
  missing_value_percentage: number | null
  rows_with_missing: number
  memory_usage_bytes: number
  memory_usage_human?: string
  file_size_bytes: number
  type_counts: Record<string, number>
  numeric_columns: number
  categorical_columns: number
  string_columns: number
  datetime_columns: number
  boolean_columns: number
  unknown_columns: number
  profiled_at: string
  engine_version: string
}

export interface ColumnSensitiveSummary {
  inferred_classifications?: string[]
  detected_entity_types?: string[]
  requires_manual_review?: boolean
  values_redacted_in_profile?: boolean
}

export interface ColumnTopValue {
  value: string
  count: number
  percentage: number | null
  truncated?: boolean
}

export interface ColumnMostFrequent {
  value: string
  count: number
  percentage: number | null
}

export interface ColumnStatistic {
  column: string
  position: number
  data_type: string
  pandas_dtype?: string
  non_null_count: number
  missing_count: number
  missing_percentage: number | null
  unique_count: number
  unique_percentage: number | null
  sensitive?: ColumnSensitiveSummary

  // Numeric statistics (absent when values are redacted for an identifier).
  non_finite_count?: number
  count?: number
  mean?: number | null
  median?: number | null
  std?: number | null
  min?: number | string | null
  max?: number | string | null
  q1?: number | null
  q3?: number | null
  iqr?: number | null
  zeros_count?: number
  negative_count?: number

  // Boolean statistics.
  true_count?: number
  false_count?: number
  true_percentage?: number | null
  false_percentage?: number | null
  parse_failures?: number

  // Datetime statistics.
  range_days?: number | null
  timezone?: string | null

  // Categorical/string statistics.
  top_values?: ColumnTopValue[]
  most_frequent?: ColumnMostFrequent | null
  values_redacted?: boolean
  cardinality_ratio?: number | null
}

export interface MissingColumn {
  column: string
  missing_count: number
  missing_percentage: number | null
}

export interface QualityFinding {
  code: string
  severity: string
  message: string
}

export interface QualityReport {
  total_cells: number
  missing_cells: number
  missing_percentage: number | null
  completeness_percentage: number | null
  rows_with_missing: number
  duplicate_record_count: number
  duplicate_percentage: number | null
  columns_with_missing: MissingColumn[]
  empty_columns: string[]
  constant_columns: string[]
  non_finite_numeric_values: number
  findings: QualityFinding[]
}

export interface SensitiveRuleMatch {
  category?: string
  term?: string
}

export interface SensitiveDetectedEntity {
  entity_type: string
  source?: string
  match_count?: number
  sample_size?: number
  match_ratio?: number | null
}

export interface SensitiveColumn {
  column: string
  inferred_classifications?: string[]
  matched_rules?: SensitiveRuleMatch[]
  detected_entities?: SensitiveDetectedEntity[]
  requires_manual_review?: boolean
  values_redacted_in_profile?: boolean
}

export interface SensitiveMethod {
  presidio_enabled?: boolean
  presidio_available?: boolean
  presidio_error?: boolean
  regex_fallback?: boolean
  regex_patterns?: string[]
  value_sample_limit?: number
  presidio_value_sample_limit?: number
  pii_worker_status?: string
  pii_worker_error_code?: string | null
  pii_worker_value_cap?: number
  pii_worker_engine?: Record<string, unknown> | null
  sampling?: Record<string, unknown> | null
}

export interface SensitiveData {
  method?: SensitiveMethod | null
  columns?: SensitiveColumn[] | null
  manual_review_columns?: string[] | null
  detected_entity_types?: string[] | null
  disclaimer?: string
  limitations?: string[] | null
  analysis_error?: string | null
}

export interface ProfilingReport {
  id: string
  dataset: string
  summary: ProfileSummary
  column_statistics: ColumnStatistic[]
  quality_report: QualityReport
  sensitive_data: SensitiveData
  engine_version: string
  duration_ms: number
  created_at: string
}

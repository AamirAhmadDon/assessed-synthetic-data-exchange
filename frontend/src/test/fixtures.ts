import type { AuthUser } from '@/features/auth/types/auth'
import type {
  Dataset,
  DatasetColumnSchema,
} from '@/features/datasets/types/dataset'
import type {
  ColumnStatistic,
  ProfilingReport,
} from '@/features/profiling/types/profiling'

export const TEST_TOKEN = '9944b09199c62bcf9418ad846dd0e4bbdfc6ee4b'
export const TEST_DATASET_ID = '7c1f6d7e-6c0e-4bb5-8a54-5a3e2f6e9a10'
export const TEST_PROFILE_ID = '3d6f9b2c-8d1a-4f61-9c6b-2b0c8e5d7f21'

export const TEST_USER: AuthUser = {
  id: 2,
  username: 'alice',
  email: 'alice@example.com',
  first_name: 'Alice',
  last_name: 'Tester',
  role: 'member',
  organization: 'ASDE Lab',
  is_admin: false,
  is_staff: false,
  date_joined: '2026-12-15T11:00:00Z',
}

export function createTestUser(overrides: Partial<AuthUser> = {}): AuthUser {
  return { ...TEST_USER, ...overrides }
}

export const HEALTHY_RESPONSE = { status: 'ok', database: 'ok' }

export const TEST_DATASET_SCHEMA: DatasetColumnSchema[] = [
  {
    name: 'customer_id',
    position: 0,
    inferred_type: 'integer',
    nullable: false,
  },
  { name: 'age', position: 1, inferred_type: 'integer', nullable: true },
  {
    name: 'country',
    position: 2,
    inferred_type: 'categorical',
    nullable: false,
  },
  { name: 'is_member', position: 3, inferred_type: 'boolean', nullable: false },
  { name: 'signup_date', position: 4, inferred_type: 'datetime', nullable: false },
  { name: 'email', position: 5, inferred_type: 'string', nullable: true },
]

export function createTestDataset(overrides: Partial<Dataset> = {}): Dataset {
  return {
    id: TEST_DATASET_ID,
    owner_username: 'alice',
    name: 'Customer survey 2026',
    description: 'Q4 customer survey responses used for profiling review.',
    original_filename: 'customer_survey_2026.csv',
    file_format: 'csv',
    file_size: 2048,
    record_count: 120,
    column_count: 6,
    schema: TEST_DATASET_SCHEMA,
    status: 'validated',
    status_display: 'Validated',
    validation_errors: [],
    profile_status: 'completed',
    profile_status_display: 'Completed',
    profile_error: '',
    created_at: '2026-12-16T10:15:00Z',
    updated_at: '2026-12-16T10:30:00Z',
    ...overrides,
  }
}

const TEST_COLUMN_STATISTICS: ColumnStatistic[] = [
  {
    column: 'customer_id',
    position: 0,
    data_type: 'integer',
    pandas_dtype: 'int64',
    non_null_count: 120,
    missing_count: 0,
    missing_percentage: 0,
    unique_count: 120,
    unique_percentage: 100,
    sensitive: {
      inferred_classifications: ['direct_identifier'],
      detected_entity_types: [],
      requires_manual_review: true,
      values_redacted_in_profile: true,
    },
    values_redacted: true,
  },
  {
    column: 'age',
    position: 1,
    data_type: 'integer',
    pandas_dtype: 'float64',
    non_null_count: 114,
    missing_count: 6,
    missing_percentage: 5,
    unique_count: 42,
    unique_percentage: 35,
    non_finite_count: 0,
    count: 114,
    mean: 41.2345,
    median: 40,
    std: 12.8,
    min: 18,
    max: 74,
    q1: 31,
    q3: 52,
    iqr: 21,
    zeros_count: 0,
    negative_count: 0,
  },
  {
    column: 'country',
    position: 2,
    data_type: 'categorical',
    pandas_dtype: 'object',
    non_null_count: 120,
    missing_count: 0,
    missing_percentage: 0,
    unique_count: 4,
    unique_percentage: 3.33,
    top_values: [
      { value: 'US', count: 60, percentage: 50, truncated: false },
      { value: 'GB', count: 30, percentage: 25, truncated: false },
      { value: 'NP', count: 20, percentage: 16.67, truncated: false },
      { value: 'CA', count: 10, percentage: 8.33, truncated: false },
    ],
    most_frequent: { value: 'US', count: 60, percentage: 50 },
    values_redacted: false,
    cardinality_ratio: 0.0333,
  },
  {
    column: 'is_member',
    position: 3,
    data_type: 'boolean',
    pandas_dtype: 'bool',
    non_null_count: 120,
    missing_count: 0,
    missing_percentage: 0,
    unique_count: 2,
    unique_percentage: 1.67,
    true_count: 84,
    false_count: 36,
    true_percentage: 70,
    false_percentage: 30,
    parse_failures: 0,
  },
  {
    column: 'signup_date',
    position: 4,
    data_type: 'datetime',
    pandas_dtype: 'datetime64[ns, UTC]',
    non_null_count: 120,
    missing_count: 0,
    missing_percentage: 0,
    unique_count: 90,
    unique_percentage: 75,
    min: '2025-01-02T00:00:00+00:00',
    max: '2026-11-20T00:00:00+00:00',
    range_days: 687,
    parse_failures: 0,
    timezone: 'UTC',
  },
  {
    column: 'email',
    position: 5,
    data_type: 'string',
    pandas_dtype: 'object',
    non_null_count: 108,
    missing_count: 12,
    missing_percentage: 10,
    unique_count: 108,
    unique_percentage: 90,
    sensitive: {
      inferred_classifications: ['contact_information'],
      detected_entity_types: ['EMAIL_ADDRESS'],
      requires_manual_review: true,
      values_redacted_in_profile: true,
    },
    top_values: [
      { value: '[redacted]', count: 108, percentage: 90, truncated: false },
    ],
    most_frequent: { value: '[redacted]', count: 108, percentage: 90 },
    values_redacted: true,
    cardinality_ratio: 1,
  },
]

export const TEST_PROFILE_COLUMN_STATISTICS = TEST_COLUMN_STATISTICS

export function createTestProfileReport(
  overrides: Partial<ProfilingReport> = {},
): ProfilingReport {
  return {
    id: TEST_PROFILE_ID,
    dataset: TEST_DATASET_ID,
    summary: {
      total_records: 120,
      total_columns: 6,
      duplicate_record_count: 2,
      duplicate_percentage: 1.67,
      total_missing_values: 18,
      missing_value_percentage: 2.5,
      rows_with_missing: 14,
      memory_usage_bytes: 15360,
      memory_usage_human: '15.0 KB',
      file_size_bytes: 2048,
      type_counts: {
        boolean: 1,
        categorical: 1,
        datetime: 1,
        integer: 2,
        string: 1,
      },
      numeric_columns: 2,
      categorical_columns: 1,
      string_columns: 1,
      datetime_columns: 1,
      boolean_columns: 1,
      unknown_columns: 0,
      profiled_at: '2026-12-16T10:30:00Z',
      engine_version: '1.0.0',
    },
    column_statistics: TEST_COLUMN_STATISTICS,
    quality_report: {
      total_cells: 720,
      missing_cells: 18,
      missing_percentage: 2.5,
      completeness_percentage: 97.5,
      rows_with_missing: 14,
      duplicate_record_count: 2,
      duplicate_percentage: 1.67,
      columns_with_missing: [
        {
          column: 'email',
          missing_count: 12,
          missing_percentage: 10,
        },
        {
          column: 'age',
          missing_count: 6,
          missing_percentage: 5,
        },
      ],
      empty_columns: [],
      constant_columns: [],
      non_finite_numeric_values: 0,
      findings: [
        {
          code: 'missing_values',
          severity: 'info',
          message: '18 of 720 cells are missing.',
        },
        {
          code: 'duplicate_records',
          severity: 'warning',
          message: '2 duplicate record(s) were detected.',
        },
        {
          code: 'sensitive_data_candidates',
          severity: 'warning',
          message:
            'Potential identifiers or sensitive columns were flagged for manual review. This is not an anonymisation guarantee.',
        },
      ],
    },
    sensitive_data: {
      method: {
        presidio_enabled: true,
        presidio_available: true,
        presidio_error: false,
        regex_fallback: true,
        regex_patterns: ['email', 'phone', 'ssn'],
        value_sample_limit: 200,
        presidio_value_sample_limit: 50,
        pii_worker_status: 'completed',
        pii_worker_error_code: null,
        pii_worker_value_cap: 200,
        pii_worker_engine: {
          engine: 'presidio',
          spacy_model: 'en_core_web_sm',
          presidio_version: '2.2.0',
        },
        sampling: {
          method: 'deterministic',
          max_values_per_column: 200,
          sampled_columns: 6,
        },
      },
      columns: [
        {
          column: 'customer_id',
          inferred_classifications: ['direct_identifier'],
          matched_rules: [{ category: 'identifier', term: 'customer_id' }],
          detected_entities: [],
          requires_manual_review: true,
          values_redacted_in_profile: true,
        },
        {
          column: 'email',
          inferred_classifications: ['contact_information'],
          matched_rules: [{ category: 'contact', term: 'email' }],
          detected_entities: [
            {
              entity_type: 'EMAIL_ADDRESS',
              source: 'regex',
              match_count: 48,
              sample_size: 50,
              match_ratio: 0.96,
            },
          ],
          requires_manual_review: true,
          values_redacted_in_profile: true,
        },
      ],
      manual_review_columns: ['customer_id', 'email'],
      detected_entity_types: ['EMAIL_ADDRESS'],
      disclaimer:
        'These are heuristic candidates for manual review, not proof that a column contains sensitive information. Detection is sampled, and passing this check does not guarantee anonymisation or prevent re-identification.',
      limitations: [
        'Column-name rules are configurable heuristics and may over- or under-flag columns.',
        'Value detection is sampled and may miss rare or obfuscated identifiers.',
        'No detection result is a guarantee of anonymity or non-identifiability.',
      ],
      analysis_error: null,
    },
    engine_version: '1.0.0',
    duration_ms: 1450,
    created_at: '2026-12-16T10:30:00Z',
    ...overrides,
  }
}

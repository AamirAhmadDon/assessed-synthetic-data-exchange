# ASDE Database Design (Sprint 1 + Sprint 2 Stages A–C)

## 1. Overview

Sprint 1 uses **PostgreSQL** as the system of record for accounts, dataset
metadata and profiling reports. Uploaded CSV bytes are deliberately **not**
stored in the database; they live in private Django file storage and are
referenced by a relative path.

Design goals:

- Relational ownership and lifecycle state.
- UUID public identifiers for datasets and reports.
- Immutable profiling snapshots with retained history.
- Flexible, versioned JSON results without schema churn.
- Explicit indexes for the common list/filter paths.

## 2. Entity-relationship diagram

```mermaid
erDiagram
    AUTH_USER ||--|| ACCOUNTS_USERPROFILE : "profile"
    AUTH_USER ||--o| AUTOTOKEN_TOKEN : "api token"
    AUTH_USER ||--o{ DATASETS_DATASET : "owns"
    DATASETS_DATASET ||--o{ PROFILING_PROFILINGREPORT : "has reports"
    DATASETS_DATASET ||--o{ SYNTHESIS_SYNTHETICDATASET : "has generated outputs"

    AUTH_USER {
        int id PK
        varchar username UK
        varchar email
        varchar password
        boolean is_staff
        boolean is_superuser
        boolean is_active
        timestamp date_joined
    }

    ACCOUNTS_USERPROFILE {
        bigint id PK
        int user_id FK,UK
        varchar role
        varchar organization
        timestamp created_at
        timestamp updated_at
    }

    DATASETS_DATASET {
        uuid id PK
        int owner_id FK
        varchar name
        text description
        varchar original_filename
        varchar file
        varchar file_format
        bigint file_size
        varchar checksum_sha256
        int record_count
        int column_count
        jsonb schema
        varchar status
        jsonb validation_errors
        varchar profile_status
        text profile_error
        timestamp created_at
        timestamp updated_at
    }

    PROFILING_PROFILINGREPORT {
        uuid id PK
        uuid dataset_id FK
        jsonb summary
        jsonb column_statistics
        jsonb quality_report
        jsonb sensitive_data
        varchar engine_version
        int duration_ms
        timestamp created_at
    }

    SYNTHESIS_SYNTHETICDATASET {
        uuid id PK
        uuid source_dataset_id FK
        varchar name
        varchar model_type
        bigint random_seed
        jsonb generation_config
        jsonb generation_metadata
        jsonb schema
        int row_count
        int column_count
        varchar file
        bigint file_size
        varchar checksum_sha256
        int duration_ms
        timestamp created_at
    }
```

## 3. Tables

### 3.1 `auth_user` (Django built-in)

Unmodified Django authentication table. ASDE does not fork or replace the user
model, so password hashing, password validators, permissions and admin
integration remain standard.

Relevant fields:

| Column | Type | Notes |
|---|---|---|
| `id` | integer PK | Surrogate key. |
| `username` | varchar(150) | Unique, required. |
| `email` | varchar(254) | Not unique at database level; case-insensitive uniqueness is enforced by the registration serializer. |
| `password` | varchar(128) | Django password hash. |
| `is_staff`, `is_superuser`, `is_active` | boolean | Standard Django flags. |
| `date_joined` | timestamptz | Set on creation. |

### 3.2 `accounts_userprofile`

One-to-one extension for non-credential ASDE metadata.

| Column | Type | Constraints |
|---|---|---|
| `id` | bigint PK | Auto field. |
| `user_id` | integer | `UNIQUE`, `NOT NULL`, FK → `auth_user(id)` `ON DELETE CASCADE`. |
| `role` | varchar(20) | `NOT NULL`, indexed, choices `member`, `researcher`, `admin`, default `member`. |
| `organization` | varchar(255) | `NOT NULL`, blank allowed. |
| `created_at` | timestamptz | `auto_now_add`. |
| `updated_at` | timestamptz | `auto_now`. |

A `post_save` signal on `User` creates the profile automatically, so users
created via registration, the admin or `createsuperuser` always have one.

Role semantics in Sprint 1:

- `member` / `researcher`: normal authenticated user; owns datasets.
- `admin`: recognised as an administrative role in addition to Django's
  `is_staff`. Dataset visibility also grants staff users access.

### 3.3 `datasets_dataset`

Core dataset metadata and processing state.

| Column | Type | Constraints / notes |
|---|---|---|
| `id` | uuid PK | `uuid4`, non-sequential public identifier. |
| `owner_id` | integer | `NOT NULL`, FK → `auth_user(id)` `ON DELETE CASCADE`, related name `datasets`. |
| `name` | varchar(200) | Display name; defaults to the filename stem. |
| `description` | text | `NOT NULL`, blank allowed. |
| `original_filename` | varchar(255) | User-supplied metadata; never used as the storage path. |
| `file` | varchar(500) | Relative path in Django file storage. Stored name is generated (`datasets/YYYY/MM/<uuid>.csv`). |
| `file_format` | varchar(10) | Choices limited to `csv` in Sprint 1. |
| `file_size` | bigint | `CHECK (file_size >= 0)`, not null, default 0. |
| `checksum_sha256` | varchar(64) | SHA-256 of the stored bytes; blank until hashed during upload. |
| `record_count` | integer | Null until validated. |
| `column_count` | integer | Null until validated. |
| `schema` | jsonb | Inferred schema array (see §4.1). |
| `status` | varchar(20) | Indexed. `uploaded`, `validating`, `validated`, `failed`. |
| `validation_errors` | jsonb | Structured issue array; retained on failure. |
| `profile_status` | varchar(20) | Indexed. `not_profiled`, `profiling`, `completed`, `failed`. |
| `profile_error` | text | Safe failure message, blank otherwise. |
| `created_at` | timestamptz | Indexed; default ordering is newest first. |
| `updated_at` | timestamptz | Updated automatically. |

Indexes:

| Name | Columns | Purpose |
|---|---|---|
| `datasets_dataset_pkey` | `id` | Primary key. |
| `ds_owner_created_idx` | `owner_id`, `created_at DESC` | Owner-scoped list ordered by recency. |
| `ds_status_idx` | `status` | Filtering by validation state. |
| `ds_profile_status_idx` | `profile_status` | Filtering by profiling state. |

ForeignKey indexes (`owner_id`) are created by Django in addition to the
composite index.

Constraint:

```sql
CHECK (file_size >= 0)
```

The original file is preserved byte-for-byte; validation and profiling open it
read-only. Replacing the underlying file is not supported through the API.

### 3.4 `profiling_profilingreport`

Immutable profiling snapshot. A dataset can have many reports.

| Column | Type | Constraints / notes |
|---|---|---|
| `id` | uuid PK | `uuid4`. |
| `dataset_id` | uuid | `NOT NULL`, FK → `datasets_dataset(id)` `ON DELETE CASCADE`, related name `profiling_reports`. |
| `summary` | jsonb | Dataset-level statistics (see §4.2). |
| `column_statistics` | jsonb | Array of per-column statistics. |
| `quality_report` | jsonb | Completeness/duplicate/quality findings. |
| `sensitive_data` | jsonb | Detected-entity and inferred-classification summary. |
| `engine_version` | varchar(50) | Default `1.0.0`; allows future interpretation of old reports. |
| `duration_ms` | integer | Non-negative profiling duration in milliseconds (application-enforced). |
| `created_at` | timestamptz | Indexed, newest-first ordering. |

Indexes:

| Name | Columns | Purpose |
|---|---|---|
| `profiling_profilingreport_pkey` | `id` | Primary key. |
| `profile_dataset_created_idx` | `dataset_id`, `created_at DESC` | Latest-report retrieval per dataset. |

There is no uniqueness constraint on `dataset_id`: history is intentional.
The API's `GET /api/v1/datasets/{id}/profile/` orders by `created_at DESC` and
returns the newest report. Reports are never updated after creation.

### 3.5 `synthesis_syntheticdataset`

Generated synthetic artifact with provenance to one source dataset. It is a
separate table from `datasets_dataset` because generation has different
lifecycle, ownership and deletion semantics.

| Column | Type | Constraints / notes |
|---|---|---|
| `id` | uuid PK | `uuid4`, non-sequential public identifier. |
| `source_dataset_id` | uuid | `NOT NULL`, FK → `datasets_dataset(id)` `ON DELETE CASCADE`, related name `synthetic_datasets`. |
| `name` | varchar(200) | Display name; defaults to `"<source name> synthetic"`. |
| `model_type` | varchar(30) | Choices `gaussian_copula`, `ctgan`. |
| `random_seed` | bigint | Effective seed, including a server-generated seed. Non-negative. |
| `generation_config` | jsonb | Effective model options, row count, seed, limits (see §4.6). |
| `generation_metadata` | jsonb | Safe aggregate worker metadata, checksums and warnings (see §4.6). |
| `schema` | jsonb | Source schema snapshot (see §4.1). |
| `row_count` | integer | Requested/generated data rows (excluding header), non-negative. |
| `column_count` | integer | Generated columns, non-negative. |
| `file` | varchar(500) | Relative path in private Django file storage (`synthetic/YYYY/MM/<uuid>.csv`). Never exposed by the API. |
| `file_size` | bigint | Generated CSV bytes, `CHECK (file_size >= 0)`. |
| `checksum_sha256` | varchar(64) | SHA-256 of the generated CSV bytes. |
| `duration_ms` | integer | End-to-end service duration in milliseconds, non-negative. |
| `created_at` | timestamptz | Indexed; default ordering is newest first. |

Indexes:

| Name | Columns | Purpose |
|---|---|---|
| `synthesis_syntheticdataset_pkey` | `id` | Primary key. |
| `syn_source_created_idx` | `source_dataset_id`, `created_at DESC` | List outputs for one source ordered by recency. |

ForeignKey indexes (`source_dataset_id`) are created by Django in addition to
the composite index. Deleting a source dataset cascades to its generated rows;
a `post_delete` signal removes each generated file after the transaction commits.

## 4. JSON document shapes

JSON columns are documented here because they are part of the external API
contract. All numbers are plain JSON numbers; non-finite floats and
Pandas/NumPy-only values are converted before persistence.

### 4.1 `datasets_dataset.schema`

An array in original column order:

```json
[
  {
    "name": "age",
    "position": 1,
    "inferred_type": "float",
    "nullable": true
  },
  {
    "name": "city",
    "position": 2,
    "inferred_type": "categorical",
    "nullable": false
  }
]
```

`inferred_type` values: `integer`, `float`, `boolean`, `datetime`,
`categorical`, `unknown`. Inference uses a bounded sample of records, so it is a
best-effort hint rather than a formal type system.

### 4.2 `profiling_profilingreport.summary`

```json
{
  "total_records": 4,
  "total_columns": 7,
  "duplicate_record_count": 1,
  "duplicate_percentage": 25.0,
  "total_missing_values": 1,
  "missing_value_percentage": 3.5714,
  "rows_with_missing": 1,
  "memory_usage_bytes": 1234,
  "memory_usage_human": "1.2 KB",
  "file_size_bytes": 234,
  "type_counts": {"boolean": 1, "categorical": 2, "datetime": 1, "float": 1, "integer": 2},
  "numeric_columns": 3,
  "categorical_columns": 2,
  "string_columns": 0,
  "datetime_columns": 1,
  "boolean_columns": 1,
  "unknown_columns": 0,
  "profiled_at": "2026-12-15T11:00:02+00:00",
  "engine_version": "1.0.0"
}
```

### 4.3 `profiling_profilingreport.column_statistics`

One object per column. Common fields:

```json
{
  "column": "city",
  "position": 2,
  "data_type": "categorical",
  "pandas_dtype": "str",
  "non_null_count": 4,
  "missing_count": 0,
  "missing_percentage": 0.0,
  "unique_count": 2,
  "unique_percentage": 50.0,
  "sensitive": {
    "inferred_classifications": ["quasi_identifier"],
    "detected_entity_types": [],
    "requires_manual_review": true,
    "values_redacted_in_profile": false
  },
  "top_values": [{"value": "Paris", "count": 3, "percentage": 75.0, "truncated": false}],
  "most_frequent": {"value": "Paris", "count": 3, "percentage": 75.0},
  "values_redacted": false,
  "cardinality_ratio": 0.5
}
```

Numeric columns add: `count`, `mean`, `median`, `std`, `min`, `max`, `q1`,
`q3`, `iqr`, `zeros_count`, `negative_count`, `non_finite_count`.

Boolean columns add: `true_count`, `false_count`, `true_percentage`,
`false_percentage`, `parse_failures`.

Datetime columns add: `min`, `max`, `range_days`, `parse_failures`, `timezone`
(ISO-formatted strings).

Categorical columns add: `top_values`, `most_frequent`, `values_redacted`,
`cardinality_ratio`. Values are capped at `ASDE_PROFILE_TOP_VALUES`.
Direct identifiers have their categorical frequencies redacted and their
numeric summaries (mean, range, quartiles) suppressed; only missingness and
cardinality remain.

### 4.4 `profiling_profilingreport.quality_report`

```json
{
  "total_cells": 28,
  "missing_cells": 1,
  "missing_percentage": 3.5714,
  "completeness_percentage": 96.4286,
  "rows_with_missing": 1,
  "duplicate_record_count": 1,
  "duplicate_percentage": 25.0,
  "columns_with_missing": [
    {"column": "age", "missing_count": 1, "missing_percentage": 25.0}
  ],
  "empty_columns": [],
  "constant_columns": [],
  "non_finite_numeric_values": 0,
  "findings": [
    {
      "code": "duplicate_records",
      "severity": "warning",
      "message": "1 duplicate record(s) were detected."
    }
  ]
}
```

### 4.5 `profiling_profilingreport.sensitive_data`

```json
{
  "method": {
    "presidio_enabled": true,
    "presidio_available": true,
    "presidio_error": false,
    "regex_fallback": true,
    "regex_patterns": ["EMAIL_ADDRESS", "PHONE_NUMBER", "UK_NI_NUMBER", "US_PASSPORT", "US_SSN"],
    "value_sample_limit": 100,
    "presidio_value_sample_limit": 20,
    "pii_worker_status": "ok",
    "pii_worker_error_code": null,
    "pii_worker_value_cap": 2000,
    "pii_worker_engine": {
      "presidio_version": "2.2.366",
      "spacy_version": "3.8.21",
      "spacy_model": "en_core_web_sm",
      "spacy_model_version": "3.8.0",
      "phonenumbers_version": "9.0.45",
      "python_version": "3.12.10"
    },
    "sampling": {
      "strategy": "first_non_null_values_round_robin",
      "regex_value_sample_limit": 100,
      "worker_per_column_sample_limit": 20,
      "worker_value_cap": 2000,
      "worker_columns_submitted": 1,
      "worker_values_submitted": 2,
      "worker_values_omitted_by_cap": 0,
      "worker_incomplete_coverage": false,
      "dataset_value_coverage_incomplete": false
    }
  },
  "columns": [
    {
      "column": "email",
      "inferred_classifications": ["direct_identifier"],
      "matched_rules": [{"category": "direct_identifier", "term": "email"}],
      "detected_entities": [
        {
          "entity_type": "EMAIL_ADDRESS",
          "source": "regex",
          "match_count": 2,
          "sample_size": 2,
          "match_ratio": 1.0
        },
        {
          "entity_type": "EMAIL_ADDRESS",
          "source": "presidio",
          "match_count": 2,
          "sample_size": 2,
          "match_ratio": 1.0
        }
      ],
      "requires_manual_review": true,
      "values_redacted_in_profile": true
    }
  ],
  "manual_review_columns": ["email"],
  "detected_entity_types": ["EMAIL_ADDRESS"],
  "disclaimer": "These are heuristic candidates for manual review, not proof that a column contains sensitive information. Detection is sampled, and passing this check does not guarantee anonymisation or prevent re-identification.",
  "limitations": [
    "Column-name rules are configurable heuristics and may over- or under-flag columns.",
    "Value detection is sampled and may miss rare or obfuscated identifiers.",
    "Worker PII detection is bounded by per-column and total value caps; coverage is incomplete.",
    "Presidio uses the English-only spaCy model; Devanagari/Nepali-script values are not analysed as text PII.",
    "Nepal citizenship numbers have no dedicated value recognizer and are unsupported by default.",
    "Nepal PAN detection is context-gated (nine digits plus PAN/tax context) and has no checksum validation.",
    "Presidio is optional; with fallback enabled, worker/model unavailability leaves only regex and column-name heuristics.",
    "No detection result is a guarantee of anonymity or non-identifiability."
  ]
}
```

Two concepts are intentionally separate:

- `detected_entities` / `detected_entity_types`: value-level entity detection.
- `inferred_classifications`: column-name/role heuristics.

`manual_review_columns` is a list of column names. No matched raw values, spans
or worker text are stored. `pii_worker_status` records `ok`, `disabled`,
`skipped`, `analysis_error` or a safe failure status (`unavailable`, `timeout`,
`command_error`, `failed`, `protocol_error`, `invalid_result`);
`pii_worker_error_code` is a sanitized worker code for `command_error`.
`pii_worker_engine` is populated only when the worker completed successfully,
and `sampling` records the deterministic round-robin strategy and incomplete
coverage flags. Neither detection nor classification is a legal anonymisation
determination. Stage C adds no model or migration changes; it extends this JSON
document shape only.

### 4.6 `synthesis_syntheticdataset.generation_config` and `generation_metadata`

`generation_config` records what was requested and the effective bounded values:

```json
{
  "model_type": "ctgan",
  "row_count": 500,
  "random_seed": 123456,
  "model": {"epochs": 100, "batch_size": 500},
  "training_row_limit": 10000,
  "max_output_rows": 50000,
  "max_output_bytes": 52428800
}
```

Gaussian Copula records `"model": {}`; any non-empty config is rejected before
the worker runs.

`generation_metadata` contains only safe aggregate values from the worker plus
service-side integrity fields:

```json
{
  "source_row_count": 48842,
  "training_row_count": 10000,
  "warnings": ["training_rows_capped"],
  "column_sdtypes": {"age": "numerical", "city": "categorical"},
  "engine": {
    "sdv_version": "2.2.0",
    "ctgan_version": "0.13.0",
    "pandas_version": "2.3.3",
    "python_version": "3.12.10"
  },
  "worker": {
    "version": "0.3.0",
    "protocol_version": 1,
    "duration_ms": 18342
  },
  "source_checksum_sha256": "<sha256>",
  "source_checksum_configured": true,
  "source_checksum_verified": true,
  "source_size_bytes": 3974305,
  "output_size_bytes": 18234
}
```

No source data values, full SDV metadata, category lists, filesystem paths or
generated rows are stored in either document. Warning strings come from a
controlled set such as `training_rows_capped`, `all_null_column:<name>`,
`constant_column:<name>` and `high_cardinality_text:<name>`.

## 5. Lifecycle and state transitions

### 5.1 Validation status

```text
uploaded --(validation starts)--> validating
validating --(pass)--> validated
validating --(structural issue)--> failed (dataset normally deleted)
uploaded/validated --(re-validate)--> validating -> validated | failed
```

State is persisted around processing so a crashed worker leaves a visible
`validating` state rather than a committed-looking dataset. Re-validation is
permitted for `validated` and `failed` datasets.

### 5.2 Profiling status

```text
not_profiled --(start)--> profiling
profiling --(success)--> completed
profiling --(failure)--> failed
completed/failed --(retry)--> profiling
```

Profiling status is independent of validation status, but profiling requires a
`validated` dataset. A profiling failure does not delete a valid dataset or
report; it records `profile_error` and allows retry.

### 5.3 Deletion

`Dataset.delete()` cascades to all `ProfilingReport` and `SyntheticDataset`
rows. The source file and generated files are removed after the surrounding
transaction commits, so a rolled-back deletion does not destroy files. If
database persistence of a new synthetic row fails after its file is written, the
service idempotently removes the uncommitted candidate file. Deleting a user
cascades to their datasets, reports, generated rows and API tokens.

### 5.4 Retention

- Dataset rows and reports persist until the owner or an administrator deletes
  the dataset.
- Refusing a structurally invalid upload deletes both its row and its stored
  file; invalid files are not retained.
- Reports are immutable snapshots; re-profiling appends rather than overwrites.

## 6. Access-control model

- Dataset list/detail/validate/profile/delete queries are scoped by
  `owner = request.user`. Synthetic dataset queries are scoped by
  `source_dataset__owner = request.user`; generation requires the same access
  to the source dataset.
- Staff users (`is_staff`) and users with the ASDE `admin` role may access all
  datasets through the API.
- Cross-user access returns **404**, not 403, to avoid disclosing existence.
- The object permission class documents intent, while the queryset scoping is
  the enforcing mechanism.
- API tokens are per-user rows in `authtoken_token`; logout deletes the token.

## 7. Migration and operations notes

- Migrations: `apps/accounts/migrations/0001_initial.py`,
  `apps/datasets/migrations/0001_initial.py`,
  `apps/profiling/migrations/0001_initial.py`,
  `apps/synthesis/migrations/0001_initial.py`, plus Django/DRF built-ins.
- Apply with `python manage.py migrate`.
- Verify no model drift with `python manage.py makemigrations --check --dry-run`.
- JSON columns use PostgreSQL `jsonb`, queried via Django `JSONField`.
- Timestamps are timezone-aware UTC (`USE_TZ=True`).
- Tests run against PostgreSQL (`test_<POSTGRES_DB>`), not SQLite, so JSONB and
  constraint behaviour are exercised realistically.
- File storage is local by default (`MEDIA_ROOT`). For multi-instance
  deployment, replace it with shared/object storage and keep uploads private.
- The database role used by tests requires `CREATEDB`. A production runtime
  role does not.

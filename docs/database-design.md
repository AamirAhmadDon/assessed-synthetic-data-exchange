# ASDE Database Design (Sprint 1 + Sprint 2 Stages A–D + Sprint 3 Stages A–B)

## 1. Overview

Sprint 1 uses **PostgreSQL** as the system of record for accounts, dataset
metadata and profiling reports. Stage B adds generated-dataset provenance
metadata, Stage D adds persisted evaluation jobs with aggregate metrics,
Sprint 3 Stage A adds persisted exchange requests and owner/administrator
decisions, and Stage 3B adds an append-only exchange audit-event table. Uploaded
CSV bytes and temporary evaluation input copies are deliberately **not** stored
in the database; uploaded/generated CSVs live in private Django file storage and
are referenced by a relative path. Audit metadata stores only small validated
JSON identifiers/counts/statuses, never dataset contents or storage paths.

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
    AUTH_USER ||--o{ EVALUATION_EVALUATIONJOB : "owns"
    DATASETS_DATASET ||--o{ EVALUATION_EVALUATIONJOB : "source"
    SYNTHESIS_SYNTHETICDATASET ||--o{ EVALUATION_EVALUATIONJOB : "evaluated in"
    AUTH_USER ||--o{ EXCHANGE_EXCHANGEREQUEST : "requests"
    AUTH_USER ||--o{ EXCHANGE_EXCHANGEREQUEST : "owns"
    AUTH_USER |o--o{ EXCHANGE_EXCHANGEREQUEST : "decides"
    SYNTHESIS_SYNTHETICDATASET ||--o{ EXCHANGE_EXCHANGEREQUEST : "requested in"
    AUTH_USER |o--o{ EXCHANGE_EXCHANGEAUDITEVENT : "acts in"
    EXCHANGE_EXCHANGEREQUEST |o--o{ EXCHANGE_EXCHANGEAUDITEVENT : "audits"
    SYNTHESIS_SYNTHETICDATASET |o--o{ EXCHANGE_EXCHANGEAUDITEVENT : "provenance"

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

    EVALUATION_EVALUATIONJOB {
        uuid id PK
        int owner_id FK
        uuid source_dataset_id FK
        uuid synthetic_dataset_id FK
        varchar status
        jsonb configuration
        jsonb metrics
        jsonb metadata
        varchar failure_code
        text failure_message
        timestamp started_at
        timestamp completed_at
        int duration_ms
        timestamp created_at
        timestamp updated_at
    }

    EXCHANGE_EXCHANGEREQUEST {
        uuid id PK
        int requester_id FK
        uuid synthetic_dataset_id FK
        int owner_id FK
        varchar status
        text justification
        int decided_by_id FK
        timestamptz decided_at
        timestamptz created_at
        timestamptz updated_at
    }

    EXCHANGE_EXCHANGEAUDITEVENT {
        uuid id PK
        int actor_id FK
        uuid exchange_request_id FK
        uuid synthetic_dataset_id FK
        varchar event_type
        jsonb metadata
        timestamptz created_at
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

### 3.6 `evaluation_evaluationjob`

Persisted privacy/utility evaluation job with provenance to one source dataset
and one synthetic dataset. Aggregate metrics only are stored; temporary worker
input copies are stored outside the database and removed after each run.

| Column | Type | Constraints / notes |
|---|---|---|
| `id` | uuid PK | `uuid4`, non-sequential public identifier. |
| `owner_id` | int | `NOT NULL`, FK → `auth_user(id)` `ON DELETE CASCADE`, related name `evaluation_jobs`. Copied from the source dataset owner at creation. |
| `source_dataset_id` | uuid | `NOT NULL`, FK → `datasets_dataset(id)` `ON DELETE CASCADE`, related name `evaluation_jobs`. |
| `synthetic_dataset_id` | uuid | `NOT NULL`, FK → `synthesis_syntheticdataset(id)` `ON DELETE CASCADE`, related name `evaluation_jobs`. |
| `status` | varchar(20) | Indexed. Choices `pending`, `running`, `completed`, `failed`; default `pending`. |
| `configuration` | jsonb | Effective target/task/seed and bounded limits (see §4.7). |
| `metrics` | jsonb | Validated aggregate metrics and static limitations for completed jobs; empty otherwise (see §4.7). |
| `metadata` | jsonb | Safe worker/engine versions, warnings and private input checksums/sizes (see §4.7). |
| `failure_code` | varchar(100) | Stable safe error code for failed jobs; empty on success. |
| `failure_message` | text | Safe error message for failed jobs; empty on success. Never contains worker internals or dataset values. |
| `started_at` | timestamptz | Set when the job is recorded as `running`. |
| `completed_at` | timestamptz | Set when the job reaches `completed` or `failed`. |
| `duration_ms` | integer | Non-negative service duration in milliseconds. |
| `created_at` | timestamptz | Indexed; default ordering is newest first. |
| `updated_at` | timestamptz | Updated when status/metrics/metadata are persisted. |

Indexes and constraints:

| Name | Columns / definition | Purpose |
|---|---|---|
| `evaluation_evaluationjob_pkey` | `id` | Primary key. |
| `eval_owner_created_idx` | `owner_id`, `created_at DESC` | User evaluation list. |
| `eval_synthetic_created_idx` | `synthetic_dataset_id`, `created_at DESC` | Evaluations for one synthetic dataset. |
| `eval_source_created_idx` | `source_dataset_id`, `created_at DESC` | Evaluations for one source dataset. |
| `evaluation_duration_non_negative` | `CHECK (duration_ms >= 0)` | Non-negative duration. |

ForeignKey indexes are also created by Django. Deleting a source dataset,
synthetic dataset or user cascades to evaluation rows. No source or synthetic
rows, category labels, raw values, worker stderr or internal paths are stored in
`evaluation_evaluationjob`.

### 3.7 `exchange_exchangerequest`

Persisted request for access to another user's synthetic dataset and its
owner/administrator decision metadata. No dataset contents, files or internal
paths are stored.

| Column | Type | Constraints / notes |
|---|---|---|
| `id` | uuid PK | `uuid4`, non-sequential public identifier. |
| `requester_id` | int | `NOT NULL`, FK → `auth_user(id)` `ON DELETE CASCADE`, related name `exchange_requests`. |
| `synthetic_dataset_id` | uuid | `NOT NULL`, FK → `synthesis_syntheticdataset(id)` `ON DELETE CASCADE`, related name `exchange_requests`. |
| `owner_id` | int | `NOT NULL`, FK → `auth_user(id)` `ON DELETE CASCADE`, related name `owned_exchange_requests`. Snapshot of `synthetic_dataset.source_dataset.owner` at request creation. |
| `status` | varchar(20) | Indexed. Choices `pending`, `approved`, `rejected`, `cancelled`; default `pending`. |
| `justification` | text | `NOT NULL`, blank allowed; optional, trimmed, maximum 2,000 characters (enforced by serializer/service and model validation). |
| `decided_by_id` | int | Nullable FK → `auth_user(id)` `ON DELETE SET NULL`, related name `exchange_decisions`. Actor for terminal decision (owner/admin for approve/reject, requester for cancel). |
| `decided_at` | timestamptz | Null while pending; set for terminal decisions. |
| `created_at` | timestamptz | Indexed; default ordering is newest first. |
| `updated_at` | timestamptz | Updated automatically. |

Indexes and constraints:

| Name | Columns / definition | Purpose |
|---|---|---|
| `exchange_exchangerequest_pkey` | `id` | Primary key. |
| `exreq_requester_created_idx` | `requester_id`, `created_at DESC` | Requester's request list ordered by recency. |
| `exreq_owner_created_idx` | `owner_id`, `created_at DESC` | Incoming requests for an owner's synthetic datasets. |
| `exreq_synthetic_created_idx` | `synthetic_dataset_id`, `created_at DESC` | Requests for one synthetic dataset. |
| `exchange_valid_status` | `CHECK (status IN ('pending','approved','rejected','cancelled'))` | Only supported lifecycle statuses. |
| `exchange_requester_not_owner` | `CHECK (requester_id <> owner_id)` | A user cannot request access to their own dataset. |
| `exchange_decision_consistent` | `CHECK ((status='pending' AND decided_at IS NULL AND decided_by_id IS NULL) OR (status<>'pending' AND decided_at IS NOT NULL))` | Pending rows have no decision metadata; terminal rows have a decision timestamp. `decided_by_id` may become null after actor deletion. |
| `exchange_unique_pending` | `UNIQUE (requester_id, synthetic_dataset_id) WHERE status='pending'` | At most one pending request per requester and synthetic dataset; permits a new request after any terminal decision. |

ForeignKey indexes are also created by Django. Deleting a requester, owner,
synthetic dataset or its source dataset cascades to exchange requests. Deleting
the decision actor sets `decided_by_id` to null while preserving the terminal
status and `decided_at`. No delete endpoint is exposed for exchange requests in
Stages 3A–3B.

### 3.8 `exchange_exchangeauditevent`

Append-only audit record for exchange lifecycle, successful delivery and
successful report access. New rows are inserted only by the audit service; model
`save()`/`delete()` guards reject updates/deletes and Django admin is read-only.
No raw dataset rows, file contents, storage paths, credentials, justification or
session identifiers are stored.

| Column | Type | Constraints / notes |
|---|---|---|
| `id` | uuid PK | `uuid4`, non-sequential public identifier. |
| `actor_id` | int | Nullable FK → `auth_user(id)` `ON DELETE SET NULL`, related name `exchange_audit_events`. User who performed the action; `NULL` allowed for a system event or after actor deletion. |
| `exchange_request_id` | uuid | Nullable FK → `exchange_exchangerequest(id)` `ON DELETE SET NULL`, related name `audit_events`. Request whose activity is recorded; becomes `NULL` if the request is later deleted. |
| `synthetic_dataset_id` | uuid | Nullable FK → `synthesis_syntheticdataset(id)` `ON DELETE SET NULL`, related name `exchange_audit_events`. Provenance dataset; becomes `NULL` if the synthetic dataset is later deleted. |
| `event_type` | varchar(40) | Indexed. Choices `request_created`, `request_approved`, `request_rejected`, `request_cancelled`, `dataset_downloaded`, `evaluation_report_accessed`. |
| `metadata` | jsonb | `NOT NULL`, default `{}`. Small validated safe metadata object (see §4.8); never raw content or sensitive keys. |
| `created_at` | timestamptz | Indexed; inserted automatically; default ordering newest first. |

Indexes and constraints:

| Name | Columns / definition | Purpose |
|---|---|---|
| `exchange_exchangeauditevent_pkey` | `id` | Primary key. |
| `exaudit_request_created_idx` | `exchange_request_id`, `created_at DESC` | Audit history for one exchange request. |
| `exaudit_synthetic_created_idx` | `synthetic_dataset_id`, `created_at DESC` | Audit history for one synthetic dataset. |
| `exaudit_actor_created_idx` | `actor_id`, `created_at DESC` | Audit history by acting user. |
| `exaudit_event_created_idx` | `event_type`, `created_at DESC` | Audit history by event type. |
| `exchange_audit_valid_event` | `CHECK (event_type IN ('request_created','request_approved','request_rejected','request_cancelled','dataset_downloaded','evaluation_report_accessed'))` | Reject unsupported event types even via direct ORM/SQL. |

ForeignKey indexes are also created by Django. Because all three foreign keys
use `ON DELETE SET NULL`, audit events survive deletion of the request,
synthetic dataset or actor. Deleted-request events are retained for explicit
administrators only (see §6). Audit writes are atomic with lifecycle transitions
or abort successful delivery/report responses on failure.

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
    "version": "0.4.0",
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

### 4.7 `evaluation_evaluationjob.configuration`, `metrics` and `metadata`

`configuration` stores the validated request plus effective seed and bounded
limits. `task_type` defaults to `classification` when a target is supplied and
is `null` when no target is configured:

```json
{
  "target_column": "income",
  "task_type": "classification",
  "random_seed": 123456,
  "limits": {
    "max_input_bytes": 26214400,
    "max_rows": 50000,
    "max_columns": 200,
    "tstr_max_rows": 10000,
    "mia_max_rows": 5000,
    "dcr_max_rows": 1000,
    "dcr_near_duplicate_threshold": 0.05
  }
}
```

`metrics` is populated only for `completed` jobs. It contains whitelisted
aggregate values and a static `limitations` array; category labels and row
values are never included:

```json
{
  "summary": {
    "columns": ["age", "city", "income"],
    "column_count": 3,
    "source_rows_read": 500,
    "source_rows_used": 500,
    "source_rows_truncated": false,
    "synthetic_rows_read": 500,
    "synthetic_rows_used": 500,
    "synthetic_rows_truncated": false,
    "target_column": "income",
    "task_type": "classification"
  },
  "statistical_utility": {
    "score": 0.91,
    "mean_missing_rate_difference": 0.0,
    "columns": [
      {
        "column": "age",
        "column_type": "numeric",
        "missing_rate_source": 0.0,
        "missing_rate_synthetic": 0.0,
        "missing_rate_difference": 0.0,
        "similarity": 0.95,
        "numeric": {
          "source_mean": 38.2,
          "synthetic_mean": 38.4,
          "mean_difference": 0.2,
          "source_std": 12.1,
          "synthetic_std": 12.3,
          "std_difference": 0.2,
          "similarity": 0.95
        },
        "categorical": null
      },
      {
        "column": "city",
        "column_type": "categorical",
        "missing_rate_source": 0.0,
        "missing_rate_synthetic": 0.0,
        "missing_rate_difference": 0.0,
        "similarity": 0.90,
        "numeric": null,
        "categorical": {
          "total_variation_distance": 0.10,
          "category_coverage": 1.0,
          "similarity": 0.90
        }
      }
    ]
  },
  "tstr": {
    "status": "completed",
    "reason": null,
    "target_column": "income",
    "task_type": "classification",
    "train_rows": 500,
    "test_rows": 125,
    "metrics": {
      "accuracy": 0.80,
      "balanced_accuracy": 0.75,
      "macro_f1": 0.74,
      "class_count": 2
    }
  },
  "mia": {
    "status": "completed",
    "reason": null,
    "method": "distinguishability_logistic_regression",
    "attack_auc": 0.55,
    "attack_accuracy": 0.52,
    "balanced_accuracy": 0.51,
    "member_rows": 500,
    "non_member_rows": 500,
    "train_rows": 750,
    "test_rows": 250
  },
  "dcr": {
    "status": "completed",
    "reason": null,
    "method": "euclidean_scaled",
    "direction": "synthetic_to_source",
    "source_reference_rows": 500,
    "synthetic_query_rows": 500,
    "mean_distance": 0.42,
    "median_distance": 0.40,
    "min_distance": 0.10,
    "p05_distance": 0.15,
    "p95_distance": 0.80,
    "exact_match_count": 0,
    "exact_match_rate": 0.0,
    "near_duplicate_threshold": 0.05,
    "near_duplicate_count": 0,
    "near_duplicate_rate": 0.0
  },
  "limitations": [
    "Statistical utility compares aggregate column distributions ..."
  ]
}
```

TSTR regression metrics contain `mae`, `rmse` and nullable `r2`. When no
target is configured, `tstr.status` is `not_configured` with zero rows and null
metrics. Insufficient rows/classes or an unusable encoding yield `unavailable`
with a controlled `reason` (for example `insufficient_rows`,
`insufficient_target_classes`, `synthetic_insufficient_target_classes`,
`no_feature_columns`); MIA and DCR follow the same `status`/`reason` pattern.
Unavailable numeric metric fields are `null`.

`metadata` is populated for completed jobs with safe worker/engine versions,
controlled warnings and private-copy checksums/sizes:

```json
{
  "worker": {"version": "0.4.0", "protocol_version": 1, "duration_ms": 4210},
  "engine": {
    "sklearn_version": "1.10.0",
    "pandas_version": "2.3.3",
    "numpy_version": "2.4.6",
    "python_version": "3.12.10"
  },
  "warnings": ["mia_rows_capped"],
  "source": {
    "checksum_sha256": "<sha256>",
    "checksum_configured": true,
    "checksum_verified": true,
    "size_bytes": 3974305
  },
  "synthetic": {
    "checksum_sha256": "<sha256>",
    "checksum_configured": true,
    "checksum_verified": true,
    "size_bytes": 18234
  }
}
```

Allowed warnings are `source_rows_truncated`, `synthetic_rows_truncated`,
`tstr_rows_capped`, `mia_rows_capped` and `dcr_rows_capped`. Engine version
fields in `metadata.engine` (and the worker version) must be numeric dotted
versions such as `1.10.0` or `3.12.10`; arbitrary strings are rejected rather
than persisted. DCR exact matches are detected with canonical raw row keys
(after numeric/categorical coercion) as well as the encoded distance matrix, so
floating-point rounding cannot hide identical rows; exact matches have nearest
distance `0.0` and are included in near-duplicate counts under the recorded
`0.05` threshold. Stages A–D do not store evaluation input copies in file
storage; the service uses a private temporary directory per run and deletes it
on every outcome.

### 4.8 `exchange_exchangeauditevent.metadata`

Small, explicitly constructed JSON object validated by
`apps.exchange.services.audit` before insert. Limits: JSON object only, nesting
depth ≤ 4, ≤50 items per object or array, strings ≤500 characters, only JSON
scalars/lists/dicts with finite numbers. Forbidden keys are rejected by name
(including `path`/storage/path variants, `raw`/`rows`/`records`/`content`/`file`
variants, tokens/passwords/secrets/authorization/cookies/session IDs,
justification, and email/phone/address). Event metadata shapes:

```json
{"status": "pending"}
{"previous_status": "pending", "new_status": "approved"}
{"previous_status": "pending", "new_status": "rejected"}
{"previous_status": "pending", "new_status": "cancelled"}
{"file_size": 18234, "checksum_verified": true}
{
  "evaluation_id": "5b0c2c54-65d9-4b9e-9a8a-4b8c2e6e1f23",
  "selection": "latest_completed",
  "evaluation_status": "completed"
}
```

No metadata field contains raw dataset rows, file bytes, storage paths,
credentials, session identifiers, justification or evaluation metrics. Actor
usernames are not stored in metadata; the API derives the actor username from
the linked user or returns `null` after actor deletion.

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

### 5.3 Evaluation job status

```text
(pending -- reserved for future async queue)
request validation succeeds -> running
running --(worker metrics validated and persisted)--> completed
running --(conflict/worker/protocol/timeout/invalid metrics)--> failed
```

Evaluation is synchronous in Stage D. Request-configuration validation errors
occur before a row is created. Once a job row exists, conflicts (unvalidated
source, unreadable/empty/oversized input or checksum mismatch), worker
unavailable/timeout/failure and invalid worker output transition it to `failed`
with a safe `failure_code`/`failure_message`. Failed jobs remain visible in the
API but `GET .../results/` returns 409 `evaluation_not_completed`.

### 5.4 Exchange request status

```text
request validation succeeds -> pending
pending --(owner or admin approves)--> approved
pending --(owner or admin rejects)--> rejected
pending --(requester cancels)--> cancelled
```

Only `pending` requests can transition. Every terminal transition sets
`status`, `decided_by` (owner/admin for approve/reject, requester for cancel)
and `decided_at` atomically inside `transaction.atomic()` with a row lock
(`SELECT ... FOR UPDATE`). Terminal decisions are immutable and subsequent
action attempts return 409 `exchange_not_pending`. Because the partial unique
constraint applies only to `pending`, a requester may create a new pending
request after a previous request is approved, rejected or cancelled.
Approval re-checks synthetic-dataset eligibility and returns 409 if the source
is no longer validated, dimensions are non-positive or the private file is
missing. No row is created when request/eligibility validation fails.

Each create/approve/reject/cancel persists its corresponding
`ExchangeAuditEvent` inside the same `transaction.atomic()`; if the audit insert
fails, the request row/transition rolls back and the API returns safe 500
`exchange_audit_failed`. An approved request can be downloaded by its requester
(download does not change request status) and can have its persisted evaluation
report retrieved; those operations write `dataset_downloaded` /
`evaluation_report_accessed` events only on success. Failed download/report
attempts do not change request state and create no audit event.

### 5.5 Deletion

`Dataset.delete()` cascades to all `ProfilingReport`, `SyntheticDataset`,
`EvaluationJob` (as source) and `ExchangeRequest` (through synthetic datasets)
rows. Deleting a `SyntheticDataset` cascades to its `EvaluationJob` and
`ExchangeRequest` rows. Deleting a requester or dataset owner cascades to their
exchange requests; deleting a decision actor sets `decided_by_id` to null while
preserving the terminal status and `decided_at`. `ExchangeAuditEvent` rows are
**not** cascaded: their actor, exchange-request and synthetic-dataset foreign
keys use `ON DELETE SET NULL`, so event type, safe metadata and timestamp survive
with null provenance. The source file and generated files are removed after the
surrounding transaction commits, so a rolled-back deletion does not destroy
files. If database persistence of a new synthetic row fails after its file is
written, the service idempotently removes the uncommitted candidate file.
Deleting a user cascades to their datasets, reports, generated rows, evaluation
jobs, exchange requests and API tokens, while exchange audit events attributed
to the user remain with `actor_id` null.

### 5.6 Retention

- Dataset rows, reports, synthetic datasets, evaluation jobs and exchange
  requests persist until the owner or an administrator deletes the relevant
  dataset or user.
- Refusing a structurally invalid upload deletes both its row and its stored
  file; invalid files are not retained.
- Reports are immutable snapshots; re-profiling appends rather than overwrites.
- Evaluation jobs are append-only; each evaluation request creates a new row.
  Temporary evaluation input copies are deleted at the end of the run.
- Exchange requests are append-only records whose only updates are pending →
  terminal decision transitions; terminal decisions are not editable via the
  API. There is no exchange-request delete endpoint in Stages 3A–3B.
- Exchange audit events are append-only and retained indefinitely after
  request/dataset/actor deletion via nullable provenance. There is no API or
  admin delete/edit path; application model guards reject instance updates and
  deletes. Failed/unauthenticated download and report attempts are not stored.
  Events whose request was deleted remain visible to administrators only.

## 6. Access-control model

- Dataset list/detail/validate/profile/delete queries are scoped by
  `owner = request.user`. Synthetic dataset queries are scoped by
  `source_dataset__owner = request.user`; generation and evaluation creation
  require the same access to the source dataset.
- Evaluation job queries are scoped by `owner = request.user` (copied from the
  source dataset owner at creation); creating an evaluation also requires access
  to the synthetic dataset and its source.
- Exchange request queries are scoped to `requester = request.user OR owner =
  request.user`; explicit administrators see all requests. Only the requester
  may cancel, and only the owner or an explicit administrator may approve or
  reject. Creating a request requires the target synthetic dataset to exist and
  to be owned by another user (the ability to request access does not grant
  visibility of the synthetic dataset record or its file).
- Exchange history uses the same request visibility scoping and filters. Audit
  event queries are scoped first: explicit administrators see all events;
  non-administrators see only events whose non-deleted exchange request has
  them as requester or owner. Events with deleted/null requests are
  administrator-only. Audit API is read-only; no write methods are exposed.
- Exchange download (`GET .../download/`) is requester-only and requires
  `status = approved`; owners/administrators use the existing synthetic download
  path and receive 404 here. The service re-checks eligibility and verifies
  checksum/size before streaming.
- Exchange report retrieval (`GET .../evaluation-report/`) allows unrelated
  users to receive 404; the requester must have `approved` status, while the
  dataset owner or explicit administrator retains existing evaluation access.
  Only persisted `EvaluationJob` rows for the exchange's synthetic dataset are
  eligible; the ML worker is never called.
- Staff users (`is_staff`) and users with the ASDE `admin` role may access all
  datasets, synthetic datasets, evaluation jobs and exchange requests through
  the API.
- Cross-user access returns **404**, not 403, to avoid disclosing existence.
- The object permission class documents intent, while the queryset scoping is
  the enforcing mechanism.
- API tokens are per-user rows in `authtoken_token`; logout deletes the token.

## 7. Migration and operations notes

- Migrations: `apps/accounts/migrations/0001_initial.py`,
  `apps/datasets/migrations/0001_initial.py`,
  `apps/profiling/migrations/0001_initial.py`,
  `apps/synthesis/migrations/0001_initial.py`,
  `apps/evaluation/migrations/0001_initial.py`,
  `apps/exchange/migrations/0001_initial.py`,
  `apps/exchange/migrations/0002_exchangeauditevent.py`, plus Django/DRF
  built-ins. The Stage 3B migration adds only `exchange_exchangeauditevent`,
  its indexes and event-type check constraint; no existing tables are altered.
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

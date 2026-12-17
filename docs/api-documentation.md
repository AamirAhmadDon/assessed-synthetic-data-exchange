# ASDE API Documentation (Sprint 1 + Sprint 2 Stages A–D + Sprint 3 Stages A–B)

Base URL: `http://127.0.0.1:8000`

- OpenAPI schema: `GET /api/schema/` (append `?format=json` for JSON; YAML is the default)
- Swagger UI: `GET /api/docs/`
- API root: `GET /api/v1/`
- Health check: `GET /api/v1/health/`

All request and response bodies are JSON unless noted. File upload uses
`multipart/form-data`. Timestamps are ISO 8601 UTC.

## 1. Authentication

Two DRF authentication mechanisms are enabled:

| Mechanism | Header / session | CSRF |
|---|---|---|
| Token (preferred for API clients) | `Authorization: Token <key>` | Not required |
| Session (browser) | Django `sessionid` cookie | Required for unsafe methods |

Obtain a token from registration or login, then send it on every protected
request:

```http
Authorization: Token 9944b09199c62bcf9418ad846dd0e4bbdfc6ee4b
```

DRF token keys are bearer credentials. Always use HTTPS outside local
development. Tokens do not expire automatically in Sprint 1; logout deletes the
current token.

Unauthenticated requests to protected endpoints return **401** with
`WWW-Authenticate: Token`.

## 2. Common response contracts

### 2.1 Pagination

List responses such as datasets, evaluations, exchange requests, exchange
history and exchange audit events are page-number paginated:

```json
{
  "count": 42,
  "next": "http://127.0.0.1:8000/api/v1/datasets/?page=2",
  "previous": null,
  "results": []
}
```

Query parameters: `page` (default 1) and `page_size` (default 20, maximum 100).

### 2.2 Dataset object

```json
{
  "id": "3f54f7c8-2f7a-4a4d-9d1a-3b7b3f9a1c22",
  "owner_username": "alice",
  "name": "Adult Census",
  "description": "Benchmark subset",
  "original_filename": "adult.csv",
  "file_format": "csv",
  "file_size": 3974305,
  "record_count": 48842,
  "column_count": 15,
  "schema": [
    {"name": "age", "position": 0, "inferred_type": "integer", "nullable": false}
  ],
  "status": "validated",
  "status_display": "Validated",
  "validation_errors": [],
  "profile_status": "completed",
  "profile_status_display": "Completed",
  "profile_error": "",
  "created_at": "2026-12-15T11:00:00Z",
  "updated_at": "2026-12-15T11:00:02Z"
}
```

`file` and any filesystem path are never returned. `validation_errors` is a
list; `profile_error` is a safe message, not an exception trace.

### 2.3 Structured validation error (HTTP 400)

```json
{
  "code": "dataset_invalid",
  "message": "Dataset validation failed.",
  "errors": [
    {
      "code": "inconsistent_column_count",
      "message": "Row has 4 field(s), but the header has 3.",
      "row_number": 3
    }
  ]
}
```

Known issue codes:

| Code | Meaning |
|---|---|
| `empty_file` | Uploaded file has zero bytes. |
| `unsupported_format` | Filename is not `.csv`. |
| `file_too_large` | Exceeds `ASDE_MAX_UPLOAD_SIZE_BYTES`. |
| `invalid_encoding` | Not valid UTF-8 / UTF-8 BOM. |
| `nul_byte` | File contains NUL bytes. |
| `empty_header` | No header row. |
| `empty_column_name` | A header name is empty or whitespace. |
| `column_name_too_long` | Header name exceeds 255 characters. |
| `duplicate_column_name` | Header has duplicate names (case-insensitive after trimming). |
| `inconsistent_column_count` | A row has the wrong number of fields. |
| `malformed_csv` | Invalid quoting/delimiter structure. |
| `no_records` | Header exists but no non-empty data records. |
| `too_many_records` | Exceeds `ASDE_MAX_DATASET_RECORDS`. |
| `too_many_columns` | Exceeds `ASDE_MAX_DATASET_COLUMNS`. |
| `too_many_cells` | Exceeds `ASDE_MAX_DATASET_CELLS`. |
| `schema_inference_failed` | Pandas could not parse a schema sample. |
| `schema_mismatch` | The parsed sample disagrees with the header width. |
| `unreadable_file` | File storage could not be read. |
| `validation_failed` | An unexpected validation exception was caught. |

Malformed multipart requests (for example a missing `file` field) use DRF's
standard field-error structure instead.

### 2.4 Status codes

| Code | Used for |
|---|---|
| 200 | Successful read, validation, login. |
| 201 | Registration, upload, profiling report creation, synthetic generation, evaluation and exchange request creation. |
| 204 | Logout, dataset/synthetic deletion. |
| 400 | Invalid input, failed dataset validation, evaluation/exchange request validation. |
| 401 | Missing/invalid credentials or invalid login. |
| 403 | CSRF failure for session clients, or DRF/action permission denial. |
| 404 | Dataset/report/job/exchange request not found, including cross-user access. |
| 409 | Evaluation conflict/not completed, synthesis conflict, or exchange-request eligibility/duplicate/state conflict. |
| 500 | Unexpected processing failure (safe message only). |
| 503 | ML/NLP worker or evaluation worker unavailable. |
| 504 | ML/NLP worker or evaluation timeout. |

## 3. Accounts API

### 3.1 Register

`POST /api/v1/accounts/register/` — public, no authentication.

Request:

```json
{
  "username": "alice",
  "email": "alice@example.com",
  "password": "A-strong-password-123!",
  "password_confirm": "A-strong-password-123!",
  "first_name": "Alice",
  "last_name": "Tester"
}
```

Response **201**:

```json
{
  "token": "9944b09199c62bcf9418ad846dd0e4bbdfc6ee4b",
  "user": {
    "id": 2,
    "username": "alice",
    "email": "alice@example.com",
    "first_name": "Alice",
    "last_name": "Tester",
    "role": "member",
    "organization": "",
    "is_admin": false,
    "is_staff": false,
    "date_joined": "2026-12-15T11:00:00Z"
  }
}
```

Rules:

- `username` and `email` are unique (emails case-insensitively).
- `password_confirm` must match.
- Django password validators apply (length, common-password, numeric and
  similarity checks). A rejected password returns 400 with `password` errors.
- Role is always `member`; clients cannot self-assign `researcher`/`admin`.

Errors:

- 400 `{"username": ["..."]}`
- 400 `{"email": ["..."]}`
- 400 `{"password_confirm": ["Passwords do not match."]}`
- 400 `{"password": ["This password is too short.", "..."]}`

### 3.2 Login

`POST /api/v1/accounts/login/` — public.

Request (accepts username **or** email in `username`):

```json
{
  "username": "alice@example.com",
  "password": "A-strong-password-123!"
}
```

Response **200**: same shape as registration (`token`, `user`).

Errors:

- 401 `{"detail": "Invalid username/email or password."}` for unknown user or
  bad password. The message is deliberately generic.
- 401 `{"detail": "This account is inactive."}` for a disabled account.

### 3.3 Current profile

`GET /api/v1/accounts/me/` — authenticated.

Response **200**: the `user` object shown above. Returns 401 without credentials.

### 3.4 Logout

`POST /api/v1/accounts/logout/` — authenticated. No request body.

Response **204** (empty). Deletes the current DRF token; for session clients the
Django session is also flushed. A subsequent request with the old token returns
401.

## 4. Datasets API

All dataset endpoints require authentication. Visibility is owner-only, except
`is_staff` users and users with the ASDE `admin` role, who may access all
datasets. Cross-user access returns **404**.

### 4.1 List datasets

`GET /api/v1/datasets/?page=1&page_size=20`

Response **200**: paginated list of dataset objects, newest first.

### 4.2 Upload a CSV

`POST /api/v1/datasets/` — `multipart/form-data`.

| Field | Type | Required | Notes |
|---|---|---|---|
| `file` | file | yes | `.csv`, UTF-8 or UTF-8 BOM, ≤ 25 MB by default. |
| `name` | string | no | ≤ 200 chars; defaults to the filename stem. |
| `description` | string | no | ≤ 5,000 chars. |

Example:

```powershell
curl.exe -X POST "http://127.0.0.1:8000/api/v1/datasets/" `
  -H "Authorization: Token $token" `
  -F "file=@C:\path\to\adult.csv" `
  -F "name=Adult Census"
```

Response **201**: dataset object with `status="validated"` and (on success)
`profile_status="completed"`. Profiling runs synchronously during the request.

Failure behaviour:

- Structural validation failure → **400** structured errors, dataset row and
  stored file removed.
- Valid file but profiling failure → **201** with
  `profile_status="failed"` and a safe `profile_error`. The dataset is retained
  and profiling can be retried.
- Oversized file / wrong extension → **400** serializer errors (`file`).

### 4.3 Retrieve a dataset

`GET /api/v1/datasets/{id}/`

Response **200**: dataset object. **404** if missing or not visible to the caller.

### 4.4 Delete a dataset

`DELETE /api/v1/datasets/{id}/`

Response **204**. Deletes the row, all profiling reports, and the stored file
(file deletion runs after the transaction commits). **404** if not visible.

### 4.5 Re-validate a dataset

`POST /api/v1/datasets/{id}/validate/` — no request body.

Re-runs structural validation against the stored file.

- Success → **200** dataset object with refreshed counts, schema and
  `status="validated"`.
- Failure → **400** structured errors; dataset becomes
  `status="failed"` and `validation_errors` is populated. The stored file is
  retained here because the dataset already exists; the owner can delete it.

## 5. Profiling API

### 5.1 Generate a report

`POST /api/v1/datasets/{dataset_id}/profile/` — no request body.

- If the dataset is not yet validated, it is validated first.
- Loads a bounded DataFrame, computes dataset/column/quality statistics and
  runs the sensitive-data layer, which batches bounded sampled values to the
  isolated PII worker and merges aggregate detections with regex findings.
- Each successful call creates a **new immutable report** (history is kept).

Response **201**: profiling report object (see §5.2).

Errors:

- 400 structured validation errors if the dataset is invalid.
- 404 if the dataset is missing or not visible.
- 500 `{"code": "profiling_failed", "message": "..."}` for an unexpected
  profiling error, or when the PII worker fails while
  `ASDE_PII_FALLBACK_TO_REGEX=False`. The dataset's `profile_status` becomes
  `failed` and a safe `profile_error` is stored.

### 5.2 Retrieve the latest report

`GET /api/v1/datasets/{dataset_id}/profile/`

Response **200**: newest report. **404** if no report exists or the dataset is
not visible.

Report shape:

```json
{
  "id": "a5a4a4f0-8a5e-4f8a-ba1d-0a0e6f4f7a11",
  "dataset": "3f54f7c8-2f7a-4a4d-9d1a-3b7b3f9a1c22",
  "summary": {
    "total_records": 4,
    "total_columns": 7,
    "duplicate_record_count": 1,
    "missing_value_percentage": 3.5714
  },
  "column_statistics": [
    {
      "column": "age",
      "position": 2,
      "data_type": "float",
      "pandas_dtype": "float64",
      "non_null_count": 3,
      "missing_count": 1,
      "missing_percentage": 25.0,
      "unique_count": 3,
      "unique_percentage": 75.0,
      "mean": 33.6667,
      "median": 30.0,
      "min": 30.0,
      "max": 41.0,
      "q1": 30.0,
      "q3": 35.5,
      "sensitive": {
        "inferred_classifications": ["quasi_identifier"],
        "detected_entity_types": [],
        "requires_manual_review": true,
        "values_redacted_in_profile": false
      }
    }
  ],
  "quality_report": {
    "total_cells": 28,
    "missing_cells": 1,
    "missing_percentage": 3.5714,
    "completeness_percentage": 96.4286,
    "rows_with_missing": 1,
    "duplicate_record_count": 1,
    "empty_columns": [],
    "findings": [
      {
        "code": "duplicate_records",
        "severity": "warning",
        "message": "1 duplicate record(s) were detected."
      }
    ]
  },
  "sensitive_data": {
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
        "worker_columns_submitted": 7,
        "worker_values_submitted": 27,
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
            "match_count": 4,
            "sample_size": 4,
            "match_ratio": 1.0
          },
          {
            "entity_type": "EMAIL_ADDRESS",
            "source": "presidio",
            "match_count": 4,
            "sample_size": 4,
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
  },
  "engine_version": "1.0.0",
  "duration_ms": 39,
  "created_at": "2026-12-15T11:00:02Z"
}
```

Exact statistics vary by column type; see
[database-design.md §4](database-design.md#4-json-document-shapes) for the full
document contract. Detected entities and inferred column classifications are
separate fields. Direct-identifier categorical frequencies are redacted and
numeric summaries are suppressed. `NP_PAN` is redactable; `ORGANIZATION` is
reported but does not by itself trigger redaction.

Worker detections contain aggregate counts and ratios only; raw values, matched
spans and engine exception text are never returned by the worker/API or stored.
On worker failure with fallback enabled, the response is still **201** (or
**200** on GET) with regex results and `pii_worker_status` such as
`unavailable`, `timeout`, `command_error`, `failed`, `protocol_error` or
`invalid_result`; `pii_worker_error_code` carries a sanitized worker code for
`command_error`. With `ASDE_PII_FALLBACK_TO_REGEX=False`, worker failure returns
**500** `profiling_failed` and marks the dataset profile failed. Disabling
`ASDE_ENABLE_PRESIDIO` skips the worker (`pii_worker_status="disabled"`).

## 6. Synthetic data generation API

Stage B generates CSV artifacts from a validated source dataset using the
isolated Python 3.12 worker (SDV Gaussian Copula or CTGAN). All endpoints
require authentication and follow source-dataset ownership. A generated dataset
is not automatically anonymous; Stage D privacy/utility evaluation is separate.

### 6.1 List synthetic datasets for a source

`GET /api/v1/datasets/{dataset_id}/synthetic/`

Response **200**: generated outputs for the source ordered newest first.
**404** if the source is missing or not visible.

### 6.2 Generate a synthetic dataset

`POST /api/v1/datasets/{dataset_id}/synthetic/`

```json
{
  "model_type": "gaussian_copula",
  "row_count": 500,
  "random_seed": 123456,
  "name": "Nepal survey synthetic sample"
}
```

For CTGAN:

```json
{
  "model_type": "ctgan",
  "row_count": 500,
  "random_seed": 123456,
  "name": "Nepal survey CTGAN sample",
  "config": {
    "epochs": 100,
    "batch_size": 500
  }
}
```

Fields:

| Field | Notes |
|---|---|
| `model_type` | Required; `gaussian_copula` or `ctgan`. |
| `row_count` | Required; 1–50,000 (configured maximum). |
| `random_seed` | Optional integer 0–4,294,967,295; generated and recorded when omitted. |
| `name` | Optional display name (max 200 chars); defaults to `"<source name> synthetic"`. |
| `config` | Optional object. Gaussian Copula must omit or send `{}`. CTGAN accepts only `epochs` (1–300, default 100) and `batch_size` (10–1,000, default 500, multiple of 10). |

The source must be `validated`; otherwise **409**. CTGAN also requires at least
two source records. Response **201** is the synthetic dataset object below.

Errors use `{"code": "...", "message": "..."}`:

| Status | Code | Meaning |
|---:|---|---|
| 400 | `synthesis_invalid_request` / serializer errors | Invalid model, rows, seed or config. |
| 404 | — | Source missing or not visible. |
| 409 | `synthesis_conflict` | Source not validated, unreadable, oversized, failed checksum or too small for CTGAN. |
| 500 | `synthesis_failed` | Safe internal generation/storage failure. |
| 503 | `synthesis_worker_unavailable` | Worker interpreter/environment unavailable. |
| 504 | `synthesis_timeout` | Generation exceeded the configured timeout. |

### 6.3 Retrieve or delete a synthetic dataset

`GET /api/v1/synthetic/{id}/` — response **200** synthetic dataset object.

`DELETE /api/v1/synthetic/{id}/` — response **204**. Deletes the row and removes
the private CSV after the transaction commits.

Both return **404** when the output is missing or not visible.

### 6.4 Download a synthetic dataset

`GET /api/v1/synthetic/{id}/download/`

Response **200** with `Content-Type: text/csv` and an attachment filename.
**404** if the output is not visible or its stored file is missing. The stored
path is never returned, and there is no public `/media/` route.

### 6.5 Synthetic dataset object

```json
{
  "id": "c0e6d5b8-7a53-4e60-8f8d-1a2b3c4d5e6f",
  "source_dataset": "3f54f7c8-2f7a-4a4d-9d1a-3b7b3f9a1c22",
  "name": "Nepal survey synthetic sample",
  "model_type": "gaussian_copula",
  "model_type_display": "Gaussian Copula",
  "random_seed": 123456,
  "row_count": 500,
  "column_count": 6,
  "file_size": 18342,
  "checksum_sha256": "a1b2c3...",
  "duration_ms": 4120,
  "download_url": "http://127.0.0.1:8000/api/v1/synthetic/c0e6d5b8-7a53-4e60-8f8d-1a2b3c4d5e6f/download/",
  "generation_config": {
    "model_type": "gaussian_copula",
    "row_count": 500,
    "random_seed": 123456,
    "model": {},
    "training_row_limit": 10000,
    "max_output_rows": 50000,
    "max_output_bytes": 52428800
  },
  "generation_metadata": {
    "source_row_count": 2000,
    "training_row_count": 2000,
    "warnings": [],
    "column_sdtypes": {"age": "numerical", "city": "categorical"},
    "engine": {
      "sdv_version": "2.2.0",
      "ctgan_version": "0.13.0",
      "pandas_version": "2.3.3",
      "python_version": "3.12.10"
    },
    "worker": {"version": "0.4.0", "protocol_version": 1, "duration_ms": 3900},
    "source_checksum_sha256": "d4e5f6...",
    "source_checksum_configured": true,
    "source_checksum_verified": true,
    "source_size_bytes": 3974305,
    "output_size_bytes": 18342
  },
  "schema": [
    {"name": "age", "position": 0, "inferred_type": "integer", "nullable": false}
  ],
  "created_at": "2026-12-16T10:15:00Z"
}
```

Exact serializer fields are defined in the OpenAPI schema. `file` and any
filesystem path are never returned. `generation_metadata` contains only safe
aggregate worker metadata, never source values or full SDV metadata. See
[sprint-2-stage-b.md](sprint-2-stage-b.md) for safeguards, limits and privacy
limitations.

## 7. Privacy and utility evaluation API

Stage D evaluates one synthetic dataset against its source dataset using the
isolated Python 3.12 worker. All endpoints require authentication and follow
source/synthetic ownership. Cross-user access returns **404**. Only aggregate
metrics and safe metadata are stored and returned; temporary input copies,
raw rows, category labels and internal paths are never exposed.

Evaluation is synchronous and bounded. `POST` returns after the worker run:
successful jobs are `completed`; handled failures are persisted as `failed` and
return a safe error response (400/409/500/503/504). Jobs that failed or are not
yet completed are visible through list/detail, but `GET .../results/` returns
**409** `evaluation_not_completed` until status is `completed`.

Safe evaluation error body:

```json
{
  "code": "evaluation_timeout",
  "message": "Privacy and utility evaluation timed out."
}
```

Codes and statuses:

| Code | HTTP | Meaning |
|---|---:|---|
| `evaluation_invalid_request` | 400 | Unknown target column, task type without target, regression on a non-numeric target, invalid seed/config. |
| DRF field errors | 400 | Malformed JSON/field types or values rejected by the request serializer. |
| `evaluation_conflict` | 409 | Source not validated; source/synthetic file missing, empty, oversized or checksum mismatch; malformed schema. |
| `evaluation_not_completed` | 409 | Results requested for a job whose status is not `completed`. |
| `evaluation_failed` | 500 | Worker command/protocol error, unexpected service error, or invalid worker metrics. |
| `evaluation_worker_unavailable` | 503 | Worker interpreter or required ML packages unavailable. |
| `evaluation_timeout` | 504 | Worker exceeded `ASDE_EVALUATION_TIMEOUT_SECONDS`. |

### 7.1 List evaluations for a synthetic dataset

`GET /api/v1/synthetic/{synthetic_id}/evaluations/`

Response **200**: array of evaluation job objects for that synthetic dataset,
newest first (not paginated). **404** if the synthetic dataset is missing or not
visible.

### 7.2 Create an evaluation

`POST /api/v1/synthetic/{synthetic_id}/evaluations/`

All fields are optional:

```json
{
  "target_column": "income",
  "task_type": "classification",
  "random_seed": 123456
}
```

- `target_column`: must exist in the source schema. Omit/null to run statistical
  utility, MIA and DCR without TSTR (`tstr.status="not_configured"`).
- `task_type`: `classification` (default when `target_column` is supplied) or
  `regression`. Regression requires a numeric target (`integer`/`float`).
  Specifying `task_type` without `target_column` is rejected.
- `random_seed`: integer `0..4294967295`; a seed is generated and recorded when
  omitted.

Response **201**: evaluation job object with status `completed` and aggregate
metadata (metrics are on the results endpoint). Request-body validation never
creates a job row. Errors return the safe evaluation error body above.

### 7.3 List the current user's evaluations

`GET /api/v1/evaluations/`

Response **200**: paginated list of visible evaluation job objects, newest
first. Non-admin users see only jobs they own; staff/admin users see all jobs.

### 7.4 Retrieve evaluation status

`GET /api/v1/evaluations/{evaluation_id}/`

Response **200**: evaluation job object. **404** if missing or not visible.
Use this endpoint to inspect `status`, `failure_code`, `failure_message`,
`configuration`, `metadata`, timestamps and `results_url`.

Evaluation job object:

```json
{
  "id": "9b2f4c1e-2c4a-4f77-9d0e-4a5b6c7d8e9f",
  "owner_username": "demo",
  "source_dataset": "3f54f7c8-2f7a-4a4d-9d1a-3b7b3f9a1c22",
  "synthetic_dataset": "c0e6d5b8-7a53-4e60-8f8d-1a2b3c4d5e6f",
  "status": "completed",
  "status_display": "Completed",
  "configuration": {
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
  },
  "metadata": {
    "worker": {"version": "0.4.0", "protocol_version": 1, "duration_ms": 4210},
    "engine": {
      "sklearn_version": "1.10.0",
      "pandas_version": "2.3.3",
      "numpy_version": "2.4.6",
      "python_version": "3.12.10"
    },
    "warnings": [],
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
  },
  "failure_code": "",
  "failure_message": "",
  "started_at": "2026-12-17T10:15:00Z",
  "completed_at": "2026-12-17T10:15:04Z",
  "duration_ms": 4210,
  "results_url": "http://127.0.0.1:8000/api/v1/evaluations/9b2f4c1e-2c4a-4f77-9d0e-4a5b6c7d8e9f/results/",
  "created_at": "2026-12-17T10:15:00Z",
  "updated_at": "2026-12-17T10:15:04Z"
}
```

### 7.5 Retrieve evaluation results

`GET /api/v1/evaluations/{evaluation_id}/results/`

Response **200** for a `completed` job:

```json
{
  "id": "9b2f4c1e-2c4a-4f77-9d0e-4a5b6c7d8e9f",
  "source_dataset": "3f54f7c8-2f7a-4a4d-9d1a-3b7b3f9a1c22",
  "synthetic_dataset": "c0e6d5b8-7a53-4e60-8f8d-1a2b3c4d5e6f",
  "status": "completed",
  "configuration": { "...": "same shape as the job object" },
  "metrics": {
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
      "Statistical utility compares aggregate column distributions (numeric mean/std and categorical total variation) and does not establish semantic equivalence or downstream performance."
    ]
  },
  "metadata": { "...": "same shape as the job object" },
  "completed_at": "2026-12-17T10:15:04Z"
}
```

The full field list and shapes are documented in
[database-design.md §4.7](database-design.md#47-evaluation_evaluationjobconfiguration-metrics-and-metadata)
and the OpenAPI schema. TSTR regression metrics contain `mae`, `rmse` and
nullable `r2`; categorical statistical columns contain `total_variation_distance`,
`category_coverage` and `similarity`; TSTR/MIA/DCR may instead be `unavailable`
or `not_configured` with safe status/reason and null metrics. DCR exact matches
are detected with canonical raw row keys so identical records are not missed by
floating-point rounding; their nearest distance is `0.0` and they are included
in near-duplicate counts under the recorded `0.05` threshold. Engine version
metadata must be numeric dotted versions such as `1.10.0` or `3.12.10`. Category
labels and row values are never returned. These metrics are empirical baselines
and do not constitute an anonymity or differential-privacy certificate; see
[sprint-2-stage-d.md](sprint-2-stage-d.md).

## 8. Exchange, delivery, audit and report API

Sprint 3 Stage A provides a persisted request and owner/administrator decision
workflow for another user's synthetic dataset; Stage B adds secure approved
delivery, read-only history/audit APIs and persisted evaluation-report
retrieval. All endpoints require authentication (token or session). Request and
response data contain workflow/audit metadata and aggregate evaluation metrics
only: no dataset contents, private file path, raw rows or credentials are
returned. Delivery streams the existing private synthetic file through an
authenticated endpoint; there are no signed URLs or download tokens.

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/v1/exchange/requests/` | Paginated list of visible requests, newest first; supports filters. |
| `POST` | `/api/v1/exchange/requests/` | Create a pending request for another user's eligible synthetic dataset. |
| `GET` | `/api/v1/exchange/requests/{id}/` | Retrieve one visible request. |
| `POST` | `/api/v1/exchange/requests/{id}/approve/` | Approve a pending request as dataset owner or explicit administrator. |
| `POST` | `/api/v1/exchange/requests/{id}/reject/` | Reject a pending request as dataset owner or explicit administrator. |
| `POST` | `/api/v1/exchange/requests/{id}/cancel/` | Cancel a pending request as its original requester. |
| `GET` | `/api/v1/exchange/requests/{id}/download/` | Stream the private synthetic CSV to the original requester for an approved request. |
| `GET` | `/api/v1/exchange/requests/{id}/evaluation-report/` | Retrieve a persisted completed evaluation report for a visible exchange. |
| `GET` | `/api/v1/exchange/history/` | Read-only paginated exchange-request history with date filters. |
| `GET` | `/api/v1/exchange/audit-events/` | Read-only paginated exchange audit history with event/date filters. |

All endpoints above are method-restricted as shown: creation/action endpoints
accept only their documented method, history/audit endpoints accept GET only,
and anonymous access returns 401. OpenAPI documents every path under the
`exchange` tag.

### 8.1 Create an exchange request

`POST /api/v1/exchange/requests/`

```json
{
  "synthetic_dataset": "c0e6d5b8-7a53-4e60-8f8d-1a2b3c4d5e6f",
  "justification": "Research collaboration on synthetic census data."
}
```

- `synthetic_dataset`: required UUID string of another user's synthetic
  dataset. Non-string/malformed identifiers return **400** field errors.
- `justification`: optional string, trimmed, maximum 2,000 characters; blank is
  allowed, non-string values and NUL characters are rejected.
- Requester, owner, status, decision actor/timestamp and request ID are
  server-controlled. Client attempts to supply them are ignored.
- Target must exist (**404** `exchange_dataset_not_found`), must belong to
  another user (**400** `exchange_own_dataset`) and must be eligible: the source
  dataset is `validated`, the synthetic row/column counts are positive and the
  private synthetic file exists (**409** `exchange_dataset_ineligible`).
- At most one `pending` request may exist per requester and synthetic dataset
  (**409** `exchange_duplicate_pending`). A new request is allowed after any
  terminal decision (`approved`, `rejected`, `cancelled`).

Response **201**: exchange request object with `status="pending"` and null
decision metadata. A `request_created` audit event is persisted in the same
transaction; if audit persistence fails, creation rolls back and returns **500**
`exchange_audit_failed`.

### 8.2 List exchange requests

`GET /api/v1/exchange/requests/`

Response **200**: paginated list, newest first. Query parameters:

| Parameter | Values | Meaning |
|---|---|---|
| `status` | `pending`, `approved`, `rejected`, `cancelled` | Filter by request status. |
| `synthetic_dataset` | UUID string | Filter by target synthetic dataset. |
| `role` | `requester`, `owner` | Restrict to requests submitted by the current user or requests for the current user's synthetic datasets. |
| `page`, `page_size` | integers | Standard pagination (default 20, maximum 100). |

Invalid filter values return **400**. A requester sees their own submitted
requests; a dataset owner sees requests for their synthetic datasets; explicit
administrators (`is_staff` or ASDE `admin` role) see all requests. Other users
see an empty list, and fetching or acting on another user's request returns
**404** to hide its existence. The read-only `/api/v1/exchange/history/`
endpoint provides the same visibility and additionally supports
`created_after`/`created_before` date filters (§8.9).

### 8.3 Retrieve an exchange request

`GET /api/v1/exchange/requests/{id}/`

Response **200**: exchange request object. Missing, malformed or non-visible
identifiers return **404**.

Exchange request object:

```json
{
  "id": "e7d6c5b4-a392-4180-9f7e-6d5c4b3a2f10",
  "requester": 2,
  "requester_username": "alice",
  "synthetic_dataset": "c0e6d5b8-7a53-4e60-8f8d-1a2b3c4d5e6f",
  "synthetic_dataset_name": "Adult Census synthetic sample",
  "source_dataset": "3f54f7c8-2f7a-4a4d-9d1a-3b7b3f9a1c22",
  "owner": 3,
  "owner_username": "bob",
  "status": "pending",
  "status_display": "Pending",
  "justification": "Research collaboration on synthetic census data.",
  "decided_by": null,
  "decided_by_username": null,
  "decided_at": null,
  "created_at": "2026-12-17T11:00:00Z",
  "updated_at": "2026-12-17T11:00:00Z"
}
```

The detail endpoint is read-only for request metadata: `PUT`, `PATCH` and
`DELETE` return **405**. Lifecycle changes happen only through the action
endpoints.

### 8.4 Approve or reject a pending request

`POST /api/v1/exchange/requests/{id}/approve/`

`POST /api/v1/exchange/requests/{id}/reject/`

No request body is required; any body fields are ignored. Only the dataset
owner or an explicit administrator may approve/reject. The transition is atomic
and row-locked: a second/concurrent decision receives **409**
`exchange_not_pending`. Approval re-checks synthetic-dataset eligibility and
returns **409** `exchange_dataset_ineligible` if the source is no longer
validated, dimensions are non-positive or the private file is missing. Rejection
does not require eligibility re-checking.

Response **200**: updated exchange request object with `status` set to
`approved`/`rejected`, `decided_by`/`decided_by_username` set to the acting user
and `decided_at` set. The decision and its `request_approved` or
`request_rejected` audit event are persisted atomically; audit failure rolls the
decision back with **500** `exchange_audit_failed`. The requester trying to
approve/reject their own request receives **403**; unrelated users receive
**404**.

### 8.5 Cancel a pending request

`POST /api/v1/exchange/requests/{id}/cancel/`

No request body is required; any body fields are ignored. Only the original
requester may cancel. Response **200**: updated object with
`status="cancelled"`, `decided_by`/`decided_by_username` set to the requester
and `decided_at` set. Cancellation and its `request_cancelled` audit event are
persisted atomically; audit failure rolls back with **500**
`exchange_audit_failed`. An owner or administrator attempting to cancel a
visible request receives **403**; another requester cannot see it and receives
**404**. Already-decided requests return **409** `exchange_not_pending`.

### 8.6 Exchange errors and decision metadata

Service and lifecycle errors use a safe body:

```json
{
  "code": "exchange_not_pending",
  "message": "Only pending exchange requests can be approved."
}
```

Report-unavailable errors add nullable `evaluation_status`:

```json
{
  "code": "exchange_report_unavailable",
  "message": "No completed evaluation report is available for this exchange.",
  "evaluation_status": null
}
```

| Code | HTTP | Meaning |
|---|---:|---|
| `exchange_invalid_request` | 400 | Invalid service input such as invalid UUID, non-string/oversized justification or NUL characters. |
| DRF field errors | 400 | Malformed JSON/field types or values rejected by request/filter serializers (including invalid date filters or `created_after > created_before`). |
| `exchange_own_dataset` | 400 | Requester targeted a synthetic dataset they own. |
| `exchange_permission_denied` | 403 | Service-level action authority failure; DRF object permissions may return a standard `{"detail": ...}` 403 first. |
| `exchange_dataset_not_found` | 404 | Target synthetic dataset does not exist on creation. |
| `exchange_not_found` | 404 | Exchange request missing, malformed or hidden from the actor (including requester-only download access by owner/admin/others). |
| `exchange_report_not_found` | 404 | Explicit `evaluation` UUID is malformed, missing or does not belong to the exchange's synthetic dataset. |
| `exchange_dataset_ineligible` | 409 | Target dataset ineligible on creation or approval re-check. |
| `exchange_duplicate_pending` | 409 | A pending request already exists for this requester and synthetic dataset. |
| `exchange_not_pending` | 409 | Request is already approved/rejected/cancelled and cannot be transitioned. |
| `exchange_not_approved` | 409 | Download or report access by a requester whose request is not `approved`. |
| `exchange_download_unavailable` | 409 | Approved request's synthetic artifact is missing, empty, corrupt, fails checksum/size verification or is no longer eligible. |
| `exchange_report_unavailable` | 409 | No completed persisted evaluation exists for the exchange (includes nullable `evaluation_status`; explicit non-completed evaluation returns its status). |
| `exchange_audit_failed` | 500 | Audit event could not be persisted; lifecycle change rolled back or delivery/report response aborted. Message is always the fixed safe default. |

All three terminal transitions record the acting user in `decided_by` and the
decision time in `decided_at`; cancellation records the requester. Terminal
records are immutable through the API. If the decision actor user is later
deleted, `decided_by` becomes null while the terminal status and `decided_at`
remain.

### 8.7 Download an approved synthetic dataset

`GET /api/v1/exchange/requests/{id}/download/`

Returns the approved request's private synthetic CSV as a streaming binary
response. No request body is used.

- **Authorization:** only the original requester can use this endpoint and only
  while the request is `approved`. Missing/malformed/unrelated requests and
  owner/admin callers receive **404** `exchange_not_found` (owners and
  administrators continue using `GET /api/v1/synthetic/{id}/download/`).
  Pending, rejected or cancelled requester requests return **409**
  `exchange_not_approved`. Unauthenticated calls return **401**.
- **Integrity:** the service re-checks synthetic-dataset eligibility (validated
  source, positive row/column counts, private file exists), streams the private
  file through SHA-256 in 1 MiB chunks, verifies a non-empty stored checksum and
  stored file size, rewinds the same handle and streams from it. Missing, empty,
  mismatched, unreadable or ineligible artifacts return **409**
  `exchange_download_unavailable` with a safe message and no file bytes.
- **Response headers:** `200 OK`, `Content-Type: text/csv`,
  `Content-Disposition: attachment; filename="<slugified-name>-<id8>.csv"`,
  `Cache-Control: private, no-store`, `X-Content-Type-Options: nosniff`. The
  filename uses a bounded slug of the synthetic dataset name plus the first
  eight UUID hex characters; raw storage paths/filenames are never exposed.
- **Audit:** on success, one `dataset_downloaded` event is stored with metadata
  `{"file_size": <bytes>, "checksum_verified": true}` before the response is
  returned. Audit failure closes the handle and returns **500**
  `exchange_audit_failed` with no file bytes. Failed/unauthenticated/non-approved
  attempts create no audit event. Because the response is streamed, the event
  records successful delivery initiation, not confirmation of complete client
  receipt.
- OpenAPI documents `200 text/csv` binary, `401`, `404` and `409` responses.

Example:

```powershell
Invoke-WebRequest "$base/api/v1/exchange/requests/$requestId/download/" `
  -Headers $headers `
  -OutFile ".\approved-exchange.csv"
```

### 8.8 Retrieve an exchange evaluation report

`GET /api/v1/exchange/requests/{id}/evaluation-report/`

Returns persisted aggregate evaluation metrics for the exchange's synthetic
dataset without invoking the ML worker. Optional query parameter
`evaluation=<uuid>` selects a specific evaluation.

- **Authorization:** unrelated users and missing/malformed requests receive
  **404** `exchange_not_found`. A requester requires `status="approved"` (else
  **409** `exchange_not_approved`). The dataset owner and explicit
  administrators retain existing evaluation access even for pending/rejected/
  cancelled requests. Unauthenticated calls return **401**.
- **Selection:** explicit `evaluation` must belong to the exchange's synthetic
  dataset; unknown/other-dataset UUIDs return **404**
  `exchange_report_not_found`, and non-completed evaluations return **409**
  `exchange_report_unavailable` with that `evaluation_status`. Without
  `evaluation`, the latest completed evaluation is selected by
  `completed_at DESC NULLS LAST, created_at DESC, id DESC`. If none is
  completed, returns **409** `exchange_report_unavailable` with
  `evaluation_status` equal to the latest evaluation's status or `null` when no
  evaluation exists.
- **Response 200:** the standard evaluation result fields (`id`,
  `source_dataset`, `synthetic_dataset`, `status`, `configuration`, `metrics`,
  `metadata`, `completed_at`) plus `status_display`, `duration_ms`,
  `exchange_request`, `selection` (`"explicit"` or `"latest_completed"`) and
  `available_completed_evaluations` (count of completed evaluations for the
  synthetic dataset). Metrics are aggregate/safe; no raw rows, storage paths,
  request justification or credentials are returned.
- **Audit:** successful retrieval writes one `evaluation_report_accessed` event
  with metadata `{evaluation_id, selection, evaluation_status}` after selection
  and before returning the report. Audit failure returns **500**
  `exchange_audit_failed` with no report; failed attempts create no event.

### 8.9 Exchange history

`GET /api/v1/exchange/history/`

Read-only paginated exchange-request history, newest first, with the same
visibility as the request list (requester sees own; owner sees requests for own
synthetic datasets; explicit administrators see all; unrelated users get an
empty page). Only GET is allowed; write methods are rejected.

| Parameter | Values | Meaning |
|---|---|---|
| `status` | `pending`, `approved`, `rejected`, `cancelled` | Filter by request status. |
| `synthetic_dataset` | UUID string | Filter by target synthetic dataset. |
| `role` | `requester`, `owner` | Restrict to requests submitted by or owned by the current user. |
| `created_after` | ISO 8601 datetime | Include requests created at/after this time. |
| `created_before` | ISO 8601 datetime | Include requests created at/before this time. |
| `page`, `page_size` | integers | Standard pagination (default 20, maximum 100). |

If both date filters are supplied, `created_after` must not be later than
`created_before` (**400**). Response items use the exchange request object shape
from §8.3. Invalid UUIDs, choices, dates or inverted ranges return **400**.

### 8.10 Audit event history

`GET /api/v1/exchange/audit-events/`

Read-only paginated audit history, newest first. GET only; no create/update/
delete methods are exposed. Visibility is scoped before filters: explicit
administrators see all events; other users see only events whose exchange
request has them as requester or owner. Events whose request was deleted have
`null` request provenance and remain visible to administrators only. Unrelated
users get an empty page.

| Parameter | Values | Meaning |
|---|---|---|
| `event_type` | `request_created`, `request_approved`, `request_rejected`, `request_cancelled`, `dataset_downloaded`, `evaluation_report_accessed` | Filter by event type. |
| `exchange_request` | UUID string | Filter by exchange request (at time of event). |
| `synthetic_dataset` | UUID string | Filter by synthetic dataset provenance. |
| `actor` | positive integer user ID | Filter by acting user ID. |
| `created_after` | ISO 8601 datetime | Include events created at/after this time. |
| `created_before` | ISO 8601 datetime | Include events created at/before this time. |
| `page`, `page_size` | integers | Standard pagination (default 20, maximum 100). |

Invalid choice/UUID/actor/date values or `created_after > created_before`
return **400**.

Audit event object:

```json
{
  "id": "8a7b6c5d-4e3f-4a2b-9c1d-0e8f7a6b5c40",
  "event_type": "dataset_downloaded",
  "event_type_display": "Dataset downloaded",
  "actor": 2,
  "actor_username": "alice",
  "exchange_request": "e7d6c5b4-a392-4180-9f7e-6d5c4b3a2f10",
  "synthetic_dataset": "c0e6d5b8-7a53-4e60-8f8d-1a2b3c4d5e6f",
  "metadata": {
    "file_size": 18234,
    "checksum_verified": true
  },
  "created_at": "2026-12-17T11:05:00Z"
}
```

`actor`, `exchange_request` and `synthetic_dataset` are nullable when their
linked row was deleted; `actor_username` is then `null`. `metadata` is a small
validated safe JSON object (JSON object, depth ≤ 4, ≤50 items, strings ≤500
chars, finite numbers, no path/content/token/credential/session/justification/
PII keys). Lifecycle events use safe status metadata; download/report events use
the shapes shown in §8.7/§8.8. Responses never contain raw rows, file bytes,
storage paths, justification or internal errors.

## 9. Meta endpoints

### 9.1 API root

`GET /api/v1/` — public.

```json
{
  "name": "ASDE API",
  "version": "1.0.0",
  "documentation": "http://127.0.0.1:8000/api/docs/",
  "schema": "http://127.0.0.1:8000/api/schema/",
  "accounts": {
    "register": "http://127.0.0.1:8000/api/v1/accounts/register/",
    "login": "http://127.0.0.1:8000/api/v1/accounts/login/",
    "me": "http://127.0.0.1:8000/api/v1/accounts/me/"
  },
  "datasets": "http://127.0.0.1:8000/api/v1/datasets/",
  "evaluations": "http://127.0.0.1:8000/api/v1/evaluations/",
  "exchange_requests": "http://127.0.0.1:8000/api/v1/exchange/requests/",
  "exchange_history": "http://127.0.0.1:8000/api/v1/exchange/history/",
  "exchange_audit_events": "http://127.0.0.1:8000/api/v1/exchange/audit-events/"
}
```

### 9.2 Health check

`GET /api/v1/health/` — public.

Success **200**:

```json
{"status": "ok", "database": "ok"}
```

Database failure **503**:

```json
{"status": "unavailable", "database": "unavailable"}
```

### 9.3 OpenAPI and Swagger

- `GET /api/schema/` — OpenAPI 3 YAML. Use `?format=json` for JSON.
- `GET /api/docs/` — Swagger UI (loads assets from a CDN).

Generate and validate the schema without running a server:

```powershell
python manage.py spectacular --validate --file "$env:TEMP\asde-openapi.yaml"
```

## 10. End-to-end example

```powershell
$base = "http://127.0.0.1:8000"

# 1. Register and keep the token
$registration = Invoke-RestMethod -Method Post "$base/api/v1/accounts/register/" `
  -ContentType "application/json" `
  -Body (@{
    username = "demo"
    email = "demo@example.com"
    password = "A-strong-password-123!"
    password_confirm = "A-strong-password-123!"
  } | ConvertTo-Json)
$headers = @{ Authorization = "Token $($registration.token)" }

# 2. Upload and auto-profile
$dataset = Invoke-RestMethod -Method Post "$base/api/v1/datasets/" `
  -Headers $headers `
  -Form @{ file = Get-Item .\data\processed\adult.csv; name = "Adult Census" }

# 3. Read metadata
Invoke-RestMethod "$base/api/v1/datasets/$($dataset.id)/" -Headers $headers

# 4. Read the latest profile
Invoke-RestMethod "$base/api/v1/datasets/$($dataset.id)/profile/" -Headers $headers

# 5. Explicitly re-profile (adds a new report)
Invoke-RestMethod -Method Post "$base/api/v1/datasets/$($dataset.id)/profile/" -Headers $headers

# 6. Generate a synthetic dataset
$synthetic = Invoke-RestMethod -Method Post "$base/api/v1/datasets/$($dataset.id)/synthetic/" `
  -Headers $headers `
  -ContentType "application/json" `
  -Body (@{
    model_type = "gaussian_copula"
    row_count = 500
    random_seed = 123456
    name = "Adult Census synthetic sample"
  } | ConvertTo-Json)

# 7. Download the generated CSV through the authenticated endpoint
Invoke-WebRequest "$base/api/v1/synthetic/$($synthetic.id)/download/" `
  -Headers $headers `
  -OutFile ".\synthetic-adult.csv"

# 8. Create a privacy/utility evaluation and fetch its results
$evaluation = Invoke-RestMethod -Method Post "$base/api/v1/synthetic/$($synthetic.id)/evaluations/" `
  -Headers $headers `
  -ContentType "application/json" `
  -Body (@{
    target_column = "income"
    task_type = "classification"
    random_seed = 123456
  } | ConvertTo-Json)
Invoke-RestMethod "$base/api/v1/evaluations/$($evaluation.id)/results/" -Headers $headers

# 9. Another authenticated user requests access to the synthetic dataset
$exchange = Invoke-RestMethod -Method Post "$base/api/v1/exchange/requests/" `
  -Headers $requesterHeaders `
  -ContentType "application/json" `
  -Body (@{
    synthetic_dataset = $synthetic.id
    justification = "Approved research collaboration"
  } | ConvertTo-Json)

# 10. Dataset owner (or admin) approves; requester then downloads and reads the report
Invoke-RestMethod -Method Post "$base/api/v1/exchange/requests/$($exchange.id)/approve/" `
  -Headers $headers
Invoke-WebRequest "$base/api/v1/exchange/requests/$($exchange.id)/download/" `
  -Headers $requesterHeaders `
  -OutFile ".\approved-exchange.csv"
Invoke-RestMethod "$base/api/v1/exchange/requests/$($exchange.id)/evaluation-report/" `
  -Headers $requesterHeaders

# 11. Read exchange history and audit history (scoped to the authenticated user)
Invoke-RestMethod "$base/api/v1/exchange/history/" -Headers $requesterHeaders
Invoke-RestMethod "$base/api/v1/exchange/audit-events/" -Headers $requesterHeaders
```

Here `$requesterHeaders` is the token header for the other user (who must not
own the dataset). The requester cannot use the existing owner-only synthetic
download endpoint; owners/admins keep using that endpoint and receive 404 on the
exchange download endpoint.

### Session-authenticated browser example

Session clients must first obtain a CSRF cookie and send the token:

1. `GET /api/v1/accounts/me/` while logged into the Django admin/session.
2. Read the `csrftoken` cookie.
3. Send `X-CSRFToken: <value>` on `POST`, `PUT`, `PATCH` and `DELETE`.

Token authentication is simpler for scripts and does not need CSRF.

## 11. Limits and permissions summary

| Limit | Default |
|---|---|
| Upload size | 25 MB |
| Records | 250,000 |
| Columns | 200 |
| Cells (records × columns) | 10,000,000 |
| Categorical top values | 5 |
| Sensitive-value regex sample per column | 100 |
| PII worker sample per column | 20 |
| PII worker values per profiling run | 2,000 |
| PII worker timeout | 120 seconds |
| Synthetic output rows | 50,000 |
| Synthetic training rows | 10,000 (deterministically capped and reported) |
| Synthesis input copy / output size | 25 MB / 50 MB |
| Synthesis timeout | 600 seconds (synchronous) |
| CTGAN epochs / batch size | default 100 / 500; max 300 / 1,000; multiple of 10 |
| CTGAN minimum source records | 2 |
| Evaluation input copy per dataset | 25 MB (hard worker cap 100 MB) |
| Evaluation rows read per dataset | 50,000 (hard worker cap 1,000,000; truncated with warnings) |
| Evaluation columns | `ASDE_MAX_DATASET_COLUMNS` (default 200; hard worker cap 1,000) |
| Evaluation TSTR sample per dataset | 10,000 rows (hard cap 1,000,000 and subject to limits) |
| Evaluation MIA sample per dataset | 5,000 rows |
| Evaluation DCR sample per dataset | 1,000 rows |
| Evaluation DCR near-duplicate threshold | 0.05 scaled Euclidean distance |
| Evaluation timeout | 300 seconds (synchronous) |
| Exchange request justification | 2,000 characters (optional, trimmed) |
| Pending exchange requests per requester and synthetic dataset | 1 |
| Exchange download streaming chunk / verification | 1 MiB chunks; full SHA-256 + size match before streaming |
| Exchange audit metadata | JSON object; depth ≤ 4; ≤50 items per container; strings ≤500 chars; finite numbers; forbidden sensitive keys rejected |
| Exchange audit filter `actor` | positive integer user ID |
| List page size | 20 (max 100) |

| Resource | Permission |
|---|---|
| Register/login/API root/health/schema/docs | Public |
| Me/logout | Authenticated |
| Dataset list/create | Authenticated; list scoped to owner (staff/admin see all) |
| Dataset retrieve/delete/validate | Owner or staff/admin |
| Profiling create/read | Owner or staff/admin |
| Synthetic list/create/retrieve/delete/download | Source/output owner or staff/admin |
| Evaluation create/list-for-synthetic/results/status/list | Source/output/evaluation owner or staff/admin |
| Exchange request create | Authenticated; target must be another user's eligible synthetic dataset |
| Exchange request list/detail | Requester, dataset owner or staff/admin (unrelated users get empty list/404) |
| Exchange request approve/reject | Synthetic dataset owner or staff/admin |
| Exchange request cancel | Original requester only |
| Exchange download | Original requester only, and only when request is `approved`; unrelated/owner/admin get 404 |
| Exchange evaluation report | Approved requester; dataset owner or staff/admin; unrelated users get 404 |
| Exchange history | Authenticated; requester/owner/admin visibility scope; read-only |
| Exchange audit events | Authenticated; requester/owner/admin visibility scope (deleted-request events admin-only); read-only |
| Admin site | Django staff/superuser; exchange audit events are read-only |

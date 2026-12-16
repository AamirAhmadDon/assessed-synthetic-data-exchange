# ASDE API Documentation (Sprint 1 + Sprint 2 Stages A–C)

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

Dataset list responses are page-number paginated:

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
| 201 | Registration, upload, profiling report creation. |
| 204 | Logout, dataset deletion. |
| 400 | Invalid input or failed dataset validation. |
| 401 | Missing/invalid credentials or invalid login. |
| 403 | CSRF failure for session clients, or DRF permission denial. |
| 404 | Dataset/report not found, including cross-user access. |
| 500 | Unexpected processing failure (safe message only). |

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
    "worker": {"version": "0.3.0", "protocol_version": 1, "duration_ms": 3900},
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

## 7. Meta endpoints

### 7.1 API root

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
  "datasets": "http://127.0.0.1:8000/api/v1/datasets/"
}
```

### 7.2 Health check

`GET /api/v1/health/` — public.

Success **200**:

```json
{"status": "ok", "database": "ok"}
```

Database failure **503**:

```json
{"status": "unavailable", "database": "unavailable"}
```

### 7.3 OpenAPI and Swagger

- `GET /api/schema/` — OpenAPI 3 YAML. Use `?format=json` for JSON.
- `GET /api/docs/` — Swagger UI (loads assets from a CDN).

Generate and validate the schema without running a server:

```powershell
python manage.py spectacular --validate --file "$env:TEMP\asde-openapi.yaml"
```

## 8. End-to-end example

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
```

### Session-authenticated browser example

Session clients must first obtain a CSRF cookie and send the token:

1. `GET /api/v1/accounts/me/` while logged into the Django admin/session.
2. Read the `csrftoken` cookie.
3. Send `X-CSRFToken: <value>` on `POST`, `PUT`, `PATCH` and `DELETE`.

Token authentication is simpler for scripts and does not need CSRF.

## 9. Limits and permissions summary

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
| List page size | 20 (max 100) |

| Resource | Permission |
|---|---|
| Register/login/API root/health/schema/docs | Public |
| Me/logout | Authenticated |
| Dataset list/create | Authenticated; list scoped to owner (staff/admin see all) |
| Dataset retrieve/delete/validate | Owner or staff/admin |
| Profiling create/read | Owner or staff/admin |
| Synthetic list/create/retrieve/delete/download | Source/output owner or staff/admin |
| Admin site | Django staff/superuser |

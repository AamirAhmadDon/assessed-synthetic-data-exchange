# ASDE Architecture (Sprint 1 + Sprint 2 Stages A–D + Sprint 3 Stages A–B)

## 1. Scope

Sprint 1 provides the Django REST Framework backend foundation for ASDE:

- user accounts and role metadata;
- authenticated, ownership-scoped dataset management;
- private CSV ingestion and structural validation;
- relational metadata storage in PostgreSQL;
- statistical and quality profiling;
- an initial, review-oriented sensitive-data identification layer.

Sprint 2 Stage A adds an isolated Python 3.12 ML/NLP worker environment and a
tested JSON subprocess protocol. Stage B adds SDV-based synthetic tabular
generation through that worker and a separate generated-dataset API. Stage C
adds worker-based Presidio PII detection, including reviewed Nepal phone and
context-gated PAN recognizers, with bounded sampling and safe fallback. Stage D
adds privacy and utility evaluation: bounded statistical utility, TSTR,
membership-inference distinguishability baseline and distance-to-closest-record
metrics persisted as evaluation jobs and served through authenticated APIs.
Sprint 3 Stage A adds the persisted exchange request and owner/administrator
decision workflow for another user's synthetic dataset: request creation,
visibility scoping, approval/rejection/cancellation, database constraints and
atomic row-locked transitions. Sprint 3 Stage B adds secure approved-request
delivery, append-only exchange audit events, read-only exchange/audit history
APIs and persisted evaluation-report retrieval for authorized exchange
participants.

Stage D evaluation is empirical and bounded. It does **not** provide formal
differential privacy, an adaptive membership-inference attack framework, or an
anonymity certificate. Stage 3B delivery is an authenticated streaming endpoint
backed by existing private file storage; it deliberately adds no public media
route, signed URL or download token. Audit dashboards/UI, notifications, request
expiry, frontend integration and production deployment remain outside the
backend scope.

## 2. High-level architecture

```mermaid
flowchart LR
    Client[API client<br/>curl / browser / future frontend]
    Docs[Swagger UI<br/>drf-spectacular]

    subgraph Django["Django 5.2 application"]
        Auth[Accounts API<br/>register / login / me]
        DatasetAPI[Datasets API<br/>list / upload / retrieve / delete / validate]
        ProfileAPI[Profiling API<br/>POST / GET]
        SynthesisAPI[Synthesis API<br/>generate / list / download / delete]
        EvaluationAPI[Evaluation API<br/>create / list / status / results]
        ExchangeAPI[Exchange API<br/>requests / lifecycle / download / report / history / audit]
        Ingest[Ingestion service]
        Validator[CSV validator]
        Engine[Profiling engine]
        Sensitive[Sensitive-data layer]
        Generation[Generation service]
        Evaluation[Evaluation service]
        Exchange[Exchange request service]
        Delivery[Exchange delivery service]
        Report[Exchange report service]
        Audit[Exchange audit service]
        Access[Ownership access helpers]
        ORM[Django ORM]
    end

    DB[(PostgreSQL<br/>metadata, reports, users, generated + evaluation + exchange metadata)]
    Files[(Private file storage<br/>original + generated CSV bytes)]
    MLWorker[[Isolated ML/NLP worker<br/>Python 3.12 .venv-ml<br/>SDV / Presidio / spaCy / phonenumbers / scikit-learn]]

    Client -->|JSON| Auth
    Client -->|JSON| DatasetAPI
    Client -->|JSON| ProfileAPI
    Client -->|JSON| SynthesisAPI
    Client -->|JSON| EvaluationAPI
    Client -->|JSON| ExchangeAPI
    Docs -->|OpenAPI| Client

    DatasetAPI --> Access
    ProfileAPI --> Access
    SynthesisAPI --> Access
    EvaluationAPI --> Access
    ExchangeAPI --> Access
    DatasetAPI --> Ingest
    Ingest --> Validator
    Ingest --> Files
    Ingest --> ORM
    ProfileAPI --> Engine
    Engine --> Sensitive
    Sensitive -->|pii command| MLWorker
    Engine --> Files
    Engine --> ORM
    SynthesisAPI --> Generation
    Generation --> MLWorker
    Generation --> Files
    Generation --> ORM
    EvaluationAPI --> Evaluation
    Evaluation -->|evaluate command| MLWorker
    Evaluation --> Files
    Evaluation --> ORM
    ExchangeAPI --> Exchange
    ExchangeAPI --> Delivery
    ExchangeAPI --> Report
    Exchange --> Audit
    Delivery --> Files
    Delivery --> Audit
    Report --> ORM
    Report --> Audit
    Audit --> ORM
    Exchange --> ORM
    Auth --> ORM
    ORM --> DB
```

Key boundaries:

- **PostgreSQL stores metadata and reports, never CSV contents.**
- **Django file storage stores the original uploaded bytes unchanged.**
- **Generated synthetic CSVs are separate artifacts, stored privately with
  provenance to their source dataset.**
- **Evaluation jobs store aggregate metrics and safe metadata only, with
  provenance to both source and synthetic datasets.**
- **Exchange requests store workflow metadata and decisions only, with
  provenance to the requester, target synthetic dataset and owner snapshot; no
  dataset contents, files or internal paths are stored or returned.**
- **Exchange audit events are append-only metadata records** with nullable
  `SET_NULL` actor/request/dataset references, a fixed event type, validated
  safe JSON metadata and a timestamp. They never store raw rows, file contents,
  storage paths, justification or credentials.
- **Approved exchange delivery streams the existing private synthetic artifact**
  only to the original requester after status/eligibility re-check and chunked
  checksum/size verification; no file bytes are copied into a new store and no
  storage path is exposed.
- **Exchange report retrieval reads persisted evaluation rows only** and never
  invokes the ML worker or returns raw values.
- Views are thin; validation, profiling, generation, evaluation and exchange
  lifecycle rules live in reusable service modules.
- The profiling engine knows nothing about HTTP serializers.
- Sensitive-data analysis is isolated from statistical profiling and, when
  fallback is enabled (the default), degrades gracefully when the PII worker or
  Presidio is unavailable.
- The ML/NLP worker is a separate process in a separate Python environment. It
  has no Django dependency and receives a minimal environment without
  application secrets.
- Worker PII analysis receives bounded sampled values in a private JSON request
  file and returns aggregate entity counts plus safe engine metadata only, never
  raw values or spans.
- Worker generation receives a private temporary copy of the source, never the
  stored source path, and returns aggregate metadata rather than data values.
- Worker evaluation receives private temporary copies of both source and
  synthetic CSVs, schema and bounded configuration only, and returns aggregate
  metrics, controlled warnings and engine versions only. No raw rows, category
  labels or free-text errors cross the worker boundary.

## 3. Application responsibilities

### `apps.accounts`

- `UserProfile`: one-to-one extension of Django's built-in `User`, carrying
  `role` (`member`, `researcher`, `admin`) and `organization`.
- Registration serializer: username/email uniqueness checks, password
  confirmation, Django password validators and hashed password creation.
- Login serializer: username or email authentication.
- DRF token authentication plus session authentication (CSRF-aware).
- Profile retrieval and logout.

Django's built-in `User` model is deliberately retained: it supplies mature
password hashing, validators and admin integration, and Sprint 1 has no genuine
need for a custom authentication table. Role data lives in a profile rather than
modifying the credential model.

### `apps.datasets`

- `Dataset` model: UUID identity, owner, private file, original filename,
  checksum, counts, inferred schema, validation state and profile state.
- `access.py`: single source of truth for owner/staff dataset visibility.
- `services/validators.py`: streaming, read-only CSV structural validation.
- `services/loader.py`: bounded Pandas loading with row/column/cell limits.
- `services/schema.py`: conservative column type inference.
- `services/ingestion.py`: storage, checksum, validation state transitions and
  rejected-upload cleanup.
- API views: upload/list/retrieve/delete/validate.

### `apps.profiling`

- `ProfilingReport`: immutable snapshot with summary, column statistics,
  quality report and sensitive-data results.
- `services/engine.py`: DataFrame loading, dataset statistics, column statistics,
  quality findings, JSON sanitisation and report persistence.
- `services/sensitive.py`: worker-based Presidio PII analysis, bounded
  sampling/result validation and regex/column-name fallback.
- `services/json_utils.py`: strict conversion of Pandas/NumPy values to
  PostgreSQL-JSON-safe objects.
- API views: create a new report and retrieve the latest report.

### `apps.synthesis`

- `SyntheticDataset`: generated artifact with source provenance, model choice,
  seed, effective config, safe metadata, checksum and private CSV.
- `access.py`: visibility derived from the source dataset owner.
- `services/generation.py`: private source copy, checksum verification, worker
  invocation, result/output validation, persistence and cleanup.
- `signals.py`: generated-file deletion after row deletion commits.
- API views: generate, list, retrieve, download and delete.

### `apps.evaluation`

- `EvaluationJob`: persisted evaluation job with owner, source/synthetic
  provenance, lifecycle status, effective configuration, aggregate metrics,
  safe metadata, failure code/message and timestamps.
- `access.py` and `permissions.py`: visibility derived from the source dataset
  owner, with explicit administrator review access and cross-user 404 hiding.
- `services/evaluation.py`: request validation, private input copies, checksum
  verification before/after the worker run, worker invocation, strict
  result/metric validation, whitelisted persistence and cleanup.
- `exceptions.py`: stable safe error codes and status mapping (400/409/500/
  503/504, plus 409 `evaluation_not_completed` on the results endpoint).
- API views/serializers: create/list evaluations for a synthetic dataset,
  list current user's jobs, retrieve status/metadata and retrieve results.

### `apps.exchange`

- `ExchangeRequest`: UUID identity, requester, target synthetic dataset, owner
  snapshot, status (`pending`, `approved`, `rejected`, `cancelled`),
  justification, decision actor/timestamp and created/updated timestamps.
- `ExchangeAuditEvent`: append-only UUID audit record with nullable
  `SET_NULL` actor/exchange-request/synthetic-dataset references, fixed
  `event_type` choices, validated JSON `metadata`, timestamp, indexes and event-
  type check constraint. Model `save`/`delete` guards deny rewriting history and
  Django admin is read-only.
- `access.py`: single source of truth for visibility (requesters see their own
  requests, owners see requests for their synthetic datasets, explicit
  administrators see all), validated request filters (`status`,
  `synthetic_dataset`, `role`, `created_after`, `created_before`) and visible
  audit-event scoping/filters. Deleted-request events are retained for
  administrators only.
- `permissions.py`: object-level participant/owner-or-admin/requester checks
  matching the service enforcement.
- `services/requests.py`: creation validation/eligibility, duplicate-pending
  protection, atomic `select_for_update` lifecycle transitions and atomic
  creation of `request_created`/`request_approved`/`request_rejected`/
  `request_cancelled` audit events inside the same transaction.
- `services/audit.py`: sole audit write path (`record_audit_event`) with
  conservative JSON metadata validation (depth/item/string limits, forbidden
  sensitive keys, finite numbers), actor/dataset provenance checks and safe
  `ExchangeAuditError` propagation.
- `services/downloads.py`: requester-only approved delivery. Re-checks
  authenticated requester, `approved` status and synthetic-dataset eligibility;
  opens the private stored file, streams it through SHA-256 in 1 MiB chunks,
  verifies configured checksum and size, rewinds the same handle, builds a
  slugified safe attachment filename and `FileResponse`, sets private/no-store
  and nosniff headers, and records `dataset_downloaded` only after verification.
  Audit failure closes the handle and aborts delivery.
- `services/reports.py`: persisted evaluation-report authorization and selection
  for requesters (approved only), owners and administrators. Never invokes the
  ML worker; supports optional explicit completed evaluation UUID or
  deterministic latest-completed ordering; records
  `evaluation_report_accessed` only on success.
- `exceptions.py`: safe structured error codes and API status mapping (`404`,
  `409`, `500`) including nullable `evaluation_status` for report errors and
  audit errors that never expose lower-level messages.
- API views/serializers/urls: request create/list/detail and lifecycle actions,
  secure download, evaluation report, read-only exchange history and read-only
  audit-event history under `/api/v1/exchange/`, with OpenAPI `exchange` tag.

### `apps.ml_worker`

This is a non-Django Python package (no models, migrations or INSTALLED_APPS
entry). It contains:

- `client.py`: subprocess invocation, temporary request/response files,
  whitelisted environment, timeouts, response-size limits and protocol
  validation;
- `exceptions.py`: safe structured errors for unavailable workers, timeouts,
  process failures, protocol violations and worker command errors.

The client is intentionally generic. `apps.synthesis` calls it with `generate`,
the sensitive-data layer calls it with `pii`, and `apps.evaluation` calls it
with `evaluate`.

### `workers.ml`

Standalone worker code executed by `.venv-ml\Scripts\python.exe -m workers.ml`:

- `__main__.py`: file protocol, dispatch and structured error envelopes;
- `capabilities.py`: installed package/model version reporting without importing
  heavy dependencies;
- `evaluation.py`: lazy statistical utility, TSTR, membership-inference
  distinguishability baseline and DCR implementation, strict payload/result
  validation and aggregate-only metrics;
- `generation.py`: lazy SDV/CTGAN generation, seeding, metadata extraction and
  output verification;
- `pii.py`: lazy Presidio/spaCy/phonenumbers PII analysis, reviewed Nepal phone
  and context-gated PAN recognizers, payload validation and aggregate result
  construction;
- `protocol.py`: request/response envelope types.

The worker imports only the standard library eagerly. SDV, CTGAN, Presidio,
spaCy, phonenumbers, pandas/NumPy/scikit-learn imports are lazy and
command-specific.

### `config`

- Environment-backed Django settings.
- Root URL routing, OpenAPI and Swagger UI.
- API root and health check.
- Shared pagination.
- ML/NLP worker path, timeout, size limits and explicit spaCy model setting.
- PII worker timeout, per-column/total value caps, maximum text length and
  configurable regex fallback.
- Synthetic generation timeout, row/training-row caps, input/output byte limits
  and CTGAN epoch/batch bounds.
- Evaluation timeout, input-byte/row caps, TSTR/MIA/DCR sample caps and OpenAPI
  evaluation tag.
- Exchange route registration (requests, lifecycle, download, report, history
  and audit events), API-root entries `exchange_requests`, `exchange_history`
  and `exchange_audit_events`, and updated OpenAPI `exchange` tag description.

## 4. Data ingestion workflow

```mermaid
sequenceDiagram
    actor U as Authenticated user
    participant API as DatasetListCreateView
    participant S as DatasetUploadSerializer
    participant I as Ingestion service
    participant V as CSV validator
    participant DB as PostgreSQL
    participant FS as File storage
    participant P as Profiling engine

    U->>API: POST /api/v1/datasets/ (multipart)
    API->>S: Validate file extension/size
    S->>I: create_dataset_from_upload()
    I->>DB: Create Dataset (status=uploaded)
    I->>FS: Store original bytes unchanged
    I->>FS: Read file for SHA-256
    I->>DB: Save size/checksum
    I->>DB: status=validating
    I->>V: Stream and validate
    alt Invalid
        V-->>I: DatasetValidationError (structured issues)
        I->>DB: Delete failed dataset row
        I->>FS: Delete stored file
        I-->>API: Validation error
        API-->>U: 400 with error codes
    else Valid
        V-->>I: counts + inferred schema
        I->>DB: status=validated + metadata
        I-->>API: Dataset
        API->>P: create_profile_report()
        alt Profiling succeeds
            P->>DB: Create report; profile_status=completed
        else Profiling fails
            P->>DB: profile_status=failed, safe error
        end
        API-->>U: 201 dataset metadata (with profile status)
    end
```

### Validation rules

The validator streams the file and does not modify it:

- extension must be `.csv`;
- non-empty file within configured bytes limit;
- UTF-8 or UTF-8 BOM; other encodings are rejected;
- header row must exist and contain non-empty names;
- header names are limited to 255 characters;
- duplicate header names are detected after trimming and case-folding;
- row field counts must match the header;
- NUL bytes are rejected;
- blank lines are skipped;
- at least one non-empty record is required;
- configured record, column and cell limits are enforced;
- malformed quoting/delimiters are reported;
- a bounded Pandas sample is used for initial schema inference.

Validation stops at the first structural data problem (fail-fast) and returns a
capped list of structured issues. The original file remains byte-for-byte
unchanged.

### Upload cleanup

A rejected upload is deleted from both the database and file storage. A valid
upload is retained even if profiling later fails; the response reports
`profile_status=failed` and the profiling endpoint can be retried.

## 5. Data profiling workflow

```mermaid
sequenceDiagram
    participant API as DatasetProfileView
    participant D as Dataset
    participant E as Profiling engine
    participant F as File storage
    participant S as Sensitive layer
    participant DB as PostgreSQL

    API->>D: Load owner-scoped dataset
    alt Not validated
        API->>D: Run validation first
    end
    API->>E: create_profile_report(dataset)
    E->>DB: profile_status=profiling
    E->>F: Open stored CSV read-only
    E->>E: Load bounded DataFrame
    E->>E: Infer full schema
    E->>S: Analyse sampled values + column names
    S-->>E: detected entities + inferred classifications
    E->>E: Dataset summary, column stats, quality report
    E->>E: Convert all values to strict JSON-safe objects
    E->>DB: Insert ProfilingReport + update dataset schema/status
    E-->>API: Report
    API-->>API: 201 serialized report
```

### Statistics produced

Dataset level:

- total records and columns;
- duplicate records and duplicate percentage;
- total missing values and missing percentage;
- rows with missing values;
- memory usage of the loaded DataFrame;
- type counts and file size.

Column level:

- inferred data type, Pandas dtype, missing/unique counts and percentages;
- numerical: mean, median, standard deviation, min, max, quartiles, IQR,
  zeros, negatives and non-finite values;
- categorical/string: cardinality and top-N values/frequencies;
- boolean: true/false counts and percentages;
- datetime: min, max, range in days and parse failures;
- sensitive-data candidates for directly identifying columns.

Quality level:

- total/missing cells and completeness percentage;
- columns with missing values;
- all-missing and constant columns;
- duplicate records;
- non-finite numeric values;
- findings with severity codes.

### JSON safety

`to_json_safe()` recursively converts:

- NumPy integers/floats/booleans/arrays/datetimes;
- Pandas `Timestamp`, `Timedelta`, `NA`, `NaT`, Series and Index;
- Python `Decimal`, `date`, `time`, `datetime` and `timedelta`;
- NaN and positive/negative infinity to `null`;
- dictionary keys to strings.

This prevents PostgreSQL JSONB errors and avoids leaking non-portable Python
objects through API responses.

### Sensitive-data layer

The layer reports two separate things:

1. **Detected entities** — value-level matches from regexes and, when the
   isolated PII worker is available, Presidio/spaCy plus reviewed Nepal-specific
   recognizers. Results contain entity type, source, count and sample ratio
   only; matched values, spans and raw text are never stored.
2. **Inferred column classifications** — column-name heuristics for
   `direct_identifier`, `quasi_identifier` and `sensitive_attribute`.

Detection covers potential emails, phone numbers, US SSNs, UK National
Insurance numbers, US passport-like values, and worker entity types: `PERSON`,
`ORGANIZATION`, `LOCATION`, `EMAIL_ADDRESS`, `PHONE_NUMBER`, `US_SSN`, `UK_NHS`,
`US_PASSPORT`, `US_DRIVER_LICENSE`, `CREDIT_CARD`, `IBAN_CODE`, `IP_ADDRESS` and
custom `NP_PAN`. Rules are configurable through
`ASDE_SENSITIVE_COLUMN_RULES_JSON`.

Nepal-specific worker recognizers:

- **Phone (`PHONE_NUMBER`)**: `phonenumbers.PhoneNumberMatcher(text, "NP")` with
  `is_valid_number` and region-code `NP` checks. Presidio's default
  `PhoneRecognizer` is removed so generic non-Nepal ten-digit strings are not
  accepted by the worker.
- **PAN (`NP_PAN`)**: a nine-digit pattern with a low base score (`0.4`) and no
  checksum validation, enabled only through Presidio's
  `LemmaContextAwareEnhancer(context_matching_mode="whole_word")` when PAN/tax
  context appears in the value or normalized column name. Context words include
  `pan`, `pan number`, `pan card`, `permanent account number`, `tax`,
  `taxpayer`, `ird`, `inland`, `revenue` and `vat`.
- **Unsupported by value**: Nepal citizenship numbers have no dedicated
  recognizer, and the English-only spaCy model does not analyse
  Devanagari/Nepali-script values as text PII. Column-name heuristics still
  apply.

Worker sampling is bounded and deterministic: regex analysis examines up to
`ASDE_SENSITIVE_VALUE_SAMPLE_SIZE` (default 100) non-null values per column;
worker analysis examines up to `ASDE_PII_WORKER_COLUMN_SAMPLE_SIZE` (default 20)
non-null values per column in round-robin order, capped at
`ASDE_PII_WORKER_MAX_VALUES` (default 2,000) per profiling run. Values are
truncated to `ASDE_PII_WORKER_MAX_TEXT_LENGTH` (default 1,000) before being sent
through a private JSON request file, and only aggregate counts return. Sampling
metadata records the strategy and whether coverage was incomplete.

When a column is a direct identifier or a redactable entity type (including
`NP_PAN`), top categorical values are replaced with `[redacted]` and numeric
summaries (mean, range, quartiles) are suppressed in the stored report.
`ORGANIZATION` is reported as a detected entity but does not by itself trigger
redaction. Missingness and cardinality aggregates remain available.
Non-identifying aggregate statistics for other columns remain available to the
dataset owner.

**This is a review aid, not an anonymisation guarantee.** Detection is sampled
and heuristics can both over-flag and under-flag columns.

Presidio is not installed in the core `.venv`; it runs in the isolated Python
3.12 worker. Worker results are validated against an entity allow-list and
expected column/value counts; unknown extra fields are ignored. Worker failure,
timeout, malformed output or invalid metadata is recorded with safe
`pii_worker_status`/`pii_worker_error_code` metadata. With
`ASDE_PII_FALLBACK_TO_REGEX=True` (default), the engine continues with regex and
column-name heuristics. With `ASDE_PII_FALLBACK_TO_REGEX=False`, worker failure
fails profiling with a safe error. `ASDE_ENABLE_PRESIDIO=False` skips the worker
and records `pii_worker_status="disabled"`.

The worker's default NLP model is `en_core_web_sm` 3.8.0. It is English-only;
Nepal-specific identifiers rely on the reviewed pattern recognizers rather than
assuming the English NER model understands Nepali text.

## 6. Component communication and state

### Dataset states

```text
uploaded -> validating -> validated
                     \-> failed

profiling state (independent):
not_profiled -> profiling -> completed
                         \-> failed
```

A validated dataset can be re-validated and re-profiled. Reports are append-only
snapshots; `GET .../profile/` returns the newest report. Dataset deletion cascades
to reports and schedules deletion of the stored file after the database
transaction commits.

Evaluation jobs have an independent state:

```text
created (request/relationship validation) -> pending | running
running --(worker metrics validated)--> completed
running --(conflict/worker/protocol/timeout/invalid metrics)--> failed
```

Evaluation is currently synchronous: the service validates configuration before
creating a row, records the job as `running`, executes the bounded worker and
persists `completed` with aggregate metrics or `failed` with a safe failure
code/message. Request-validation errors create no row. `pending` is reserved in
the model for a future asynchronous queue.

Exchange requests have an explicit decision lifecycle:

```text
request validation (before row creation)
  |-- invalid/own/ineligible/duplicate --> 400/404/409, no row created
  |
  +--> pending
         |-- owner or admin approves --> approved (decided_by, decided_at set)
         |-- owner or admin rejects  --> rejected (decided_by, decided_at set)
         +-- requester cancels       --> cancelled (decided_by=requester, decided_at set)

terminal states are immutable; a new request may be created after any terminal state
```

All transitions acquire a row lock inside `transaction.atomic()`, verify actor
visibility and action authority, require `pending`, and persist status plus
decision actor/timestamp. Concurrent decisions therefore produce one success
and `409 exchange_not_pending` for the others. A partial unique constraint
prevents duplicate pending requests per requester and synthetic dataset and is
also the backstop for concurrent creation. Each create/approve/reject/cancel
writes its audit event in the same transaction, so an audit persistence failure
rolls back the request row/state change.

Approved delivery and report access are separate read/stream operations:

```text
approved request + requester
  |-- GET .../download/ -> re-check status + eligibility -> verify checksum/size
  |                         -> stream private file -> audit dataset_downloaded
  |                         (non-approved -> 409 exchange_not_approved;
  |                          missing/corrupt -> 409 exchange_download_unavailable)
  |
  +-- GET .../evaluation-report/ -> require approved requester or owner/admin
                                    -> select completed persisted evaluation
                                    -> audit evaluation_report_accessed
                                    (no completed report -> 409
                                     exchange_report_unavailable + status)
```

Download and report audit events are recorded only after successful
authorization/verification/selection; failed attempts create no event. If
auditing fails, delivery/report response aborts with safe `500
exchange_audit_failed`.

### Authentication and authorization

- Authentication: `TokenAuthentication` for API clients and
  `SessionAuthentication` for browser/session clients.
- Session authentication enforces CSRF; token authentication does not require a
  CSRF token because it uses an explicit `Authorization` header.
- Default permission: authenticated.
- Dataset visibility: owner only, except explicit administrators
  (`is_staff` or ASDE `admin` role).
- Synthetic dataset visibility is derived from `source_dataset.owner`.
- Evaluation job ownership is inherited from the source dataset owner and
  stored explicitly on the job; explicit administrators can review all jobs.
- Exchange request visibility: requesters see requests they submitted, owners
  see requests for their synthetic datasets and explicit administrators see all.
  Only the owner or an explicit administrator may approve/reject; only the
  requester may cancel. Unrelated users receive 404, and requesters trying to
  approve/reject or owners trying to cancel their visible request receive 403.
- Exchange download is **requester-only**; owners and administrators retain
  their existing access through `/api/v1/synthetic/{id}/download/` and receive
  404 on the exchange download route. Non-approved requester downloads return
  409 `exchange_not_approved`.
- Exchange report access: requesters require an approved request; owners and
  explicit administrators keep their existing evaluation access for visible
  exchanges; unrelated users receive 404. Explicit evaluation selection only
  accepts a completed evaluation of the exchange's synthetic dataset.
- Exchange history and audit-event visibility follow the same
  requester/owner/admin scoping. Unrelated users get empty lists. Audit events
  whose request/dataset/actor was deleted have null provenance and are visible
  to administrators only.
- Unauthorized cross-user access returns 404 to avoid revealing that another
  user's dataset, synthetic output, evaluation or exchange request exists.
- Uploaded/generated files are never exposed through `MEDIA_URL`; there is no
  unauthenticated file-serving route. Approved exchange downloads stream from
  private storage through an authenticated endpoint only.

### Error contract

- Domain validation failures are translated to structured 400 responses:
  `{"code": "dataset_invalid", "message": "...", "errors": [...]}`.
- Authentication failures use 401.
- Missing or cross-user resources use 404.
- Profiling failures use a safe 500 response; internal exception traces are
  logged server-side and never returned.
- Synthesis failures use stable `code`/`message` bodies with 400/409/500/503/504
  status mapping; worker details and source values are never returned.
- Evaluation failures use the same safe `code`/`message` contract:
  `evaluation_invalid_request` (400), `evaluation_conflict` (409),
  `evaluation_failed` (500), `evaluation_worker_unavailable` (503) and
  `evaluation_timeout` (504). The results endpoint returns 409
  `evaluation_not_completed` until a job completes. Worker details, internal
  paths and source values are never returned.
- Exchange failures use safe `code`/`message` bodies: `exchange_invalid_request`
  and `exchange_own_dataset` (400), `exchange_permission_denied` (403),
  `exchange_not_found`, `exchange_dataset_not_found` and
  `exchange_report_not_found` (404), `exchange_dataset_ineligible`,
  `exchange_duplicate_pending`, `exchange_not_pending`,
  `exchange_not_approved`, `exchange_download_unavailable` and
  `exchange_report_unavailable` (409), plus safe `exchange_audit_failed` (500).
  Report-unavailable errors also include nullable `evaluation_status`.
  Internal details, dataset paths, lower-level audit messages and unrelated
  request data are never returned.
- Serializer field errors follow standard DRF structure for malformed requests.

## 7. Configuration and operational decisions

| Decision | Rationale |
|---|---|
| PostgreSQL + JSONB | Relational ownership/state plus flexible profiling snapshots. |
| Files on disk, metadata in DB | Avoids storing CSV blobs in PostgreSQL; keeps the original file available for later ML work. |
| Generated storage names | Avoids path traversal and user-controlled public filenames. |
| SHA-256 checksum | Supports integrity checks and future reproducibility. |
| UUID dataset/report IDs | Non-sequential, safe for API exposure. |
| Built-in Django `User` | Mature authentication; profile table adds role metadata without replacing credentials. |
| Synchronous profiling | Simple, deterministic Sprint 1 behaviour; a queue is future work. |
| Immutable reports | Preserves profiling history and avoids destructive updates. |
| Bounded Pandas load | File/row/column/cell limits prevent unbounded memory use. |
| No CORS yet | No browser frontend in Sprint 1; avoids permissive defaults. |
| Presidio optional | Optional NLP dependencies must not break ingestion. |
| Bounded synchronous evaluation | Gives immediate deterministic metrics and persists failures while keeping CPU/memory/time bounded; a queue is future work. |
| Aggregate-only evaluation results | Prevents raw source values or category labels from entering JSON persistence, logs or API responses. |
| Exchange owner snapshot | Records the dataset owner at request creation explicitly for owner-scoped visibility and decisions. |
| Partial unique pending constraint | Prevents duplicate pending requests at the database level while allowing a fresh request after rejected/cancelled/approved decisions. |
| Stage 3A approval metadata only | Keeps request/decision workflow separate from delivery and audit infrastructure. |
| Requester-only streaming exchange download | Approval authorizes the original requester only; re-checking status/eligibility and hashing while streaming keeps delivery secure without copying files or issuing tokens/signed URLs. |
| Append-only events with `SET_NULL` provenance | Preserves historical accountability even after request/dataset/actor deletion without retaining private artifacts or cascading away the audit trail. |
| Success-only delivery/report auditing | Failed attempts are not recorded; successful delivery initiation and report access create one safe event. Audit failure aborts the operation rather than silently proceeding unaudited. |
| Persisted-only evaluation report selection | Deterministic explicit/latest-completed selection without invoking the ML worker keeps report access fast, safe and side-effect free; selection strategy is returned explicitly. |
| Conservative audit metadata validator | Prevents paths, tokens, credentials, justification, PII keys and raw data from entering audit JSON while allowing small safe identifiers/counts. |

## 8. Extension points for Sprint 2+

- Add a task queue (Celery/RQ) for asynchronous validation, profiling,
  generation and evaluation.
- Add a source-dataset download endpoint with authorization and audit logging.
- Add exchange notifications, request expiry, bulk actions, moderation
  dashboards and an audit viewer UI. Optionally add short-lived tokens/signed
  URLs or object-storage delivery if scale requires it, while preserving the
  requester-only approval checks and audit semantics.
- Add explicit dataset versioning or immutable file replacement.
- Add generated-dataset re-profiling/preview workflows and job status.
- Extend evaluation with additional privacy attacks (shadow-model MIA,
  attribute inference), configurable distance encodings and richer TSTR model
  families while preserving bounded execution.
- Add column-level manual sensitivity overrides with provenance.
- Add token expiry/rotation or an OAuth/JWT strategy if the frontend requires it.
- Add CORS with an explicit origin-list once a frontend exists.
- Add observability metrics around upload, validation, profiling, generation and
  evaluation durations.

## 9. Sprint 2 Stage A — isolated ML/NLP worker foundation

### Why two Python environments

The core `.venv` remains on Python 3.15.2 with Pandas 3.1.2. The ML/NLP stack
cannot be installed there:

| Constraint | Effect |
|---|---|
| SDV 2.2.0, CTGAN 0.13.0, Copulas, RDT and SDMetrics require Python `<3.15` | Cannot install in the core `.venv` |
| SDV requires `pandas<3` | Conflicts with the core Pandas 3.1.2 |
| Presidio 2.2.366 requires Python `<3.15` and `numpy<2.5` | Conflicts with Python 3.15 / NumPy 2.5.5 |

The worker environment is `.venv-ml` on Python 3.12.10 with the pins in
`requirements-ml.txt` (SDV 2.2.0, Presidio 2.2.366, spaCy 3.8.21, PyTorch
2.15.0, scikit-learn 1.10.0, NumPy 2.4.6, Pandas 2.3.3).

The core `.venv` must not be upgraded, downgraded or replaced. Python 3.12 is an
additional interpreter, not a replacement for Python 3.15.

### Process and file contract

```mermaid
sequenceDiagram
    participant C as Django core (Python 3.15)
    participant T as Server temp directory
    participant W as workers.ml (Python 3.12)

    C->>T: Create asde-ml-* directory
    C->>T: Write request.json (protocol, request_id, command, payload)
    C->>W: python -m workers.ml --request ... --response ...
    W->>T: Read request.json
    W->>W: Dispatch command
    W->>T: Write response.json
    C->>T: Read and validate response
    C->>T: Remove temp directory
```

Properties:

- Command-line arguments contain only server-controlled temporary paths.
- Requests and responses are UTF-8 JSON with a protocol version, request ID,
  command, success/error envelope and worker metadata.
- The worker runs with `shell=False` and a whitelisted environment that excludes
  `DJANGO_SECRET_KEY`, `POSTGRES_PASSWORD` and other application secrets.
- Timeouts are enforced by the core client; the default is 120 seconds.
- Request and response JSON are capped at 10 MB each by default.
- Temporary files are removed after success, timeout or failure.
- Missing worker Python, timeout, non-zero exit, malformed response, oversized
  response and structured command errors all become typed client exceptions.
- Raw PII must not be logged or placed in process arguments. Worker stderr is
  not copied into API-visible errors.

At Stage A completion the worker exposed only `capabilities`, which reports
installed package and spaCy-model versions without importing heavy libraries.
Stage B added `generate`, Stage C added `pii` (worker version `0.3.0`) and
Stage D added `evaluate` (worker version `0.4.0`).

### spaCy model selection

`en_core_web_sm` and `en_core_web_lg` 3.8.0 were compared with the same
Presidio `AnalyzerEngine` configuration on eight representative English PII
examples covering names, locations, organisations, email addresses, phone
numbers, credit cards, SSNs and IP addresses. Evaluation counted only the target
entity types and used entity-type plus span-overlap matching.

| Measurement | `en_core_web_sm` | `en_core_web_lg` |
|---|---:|---:|
| Presidio import | 4.135 s | 4.180 s |
| Model/engine load | 0.685 s | 1.719 s |
| Eight-example analysis | 0.748 s | 0.334 s |
| Total process wall time | 6.123 s | 6.877 s |
| Working set after load | 293.4 MB | 867.9 MB |
| Working set after analysis | 297.8 MB | 872.5 MB |
| Precision / recall / F1 | 0.875 / 0.700 / 0.778 | 0.875 / 0.700 / 0.778 |

The larger model did not improve detection on this set and used roughly three
times the memory. The small model is therefore the default
(`ASDE_PRESIDIO_SPACY_MODEL=en_core_web_sm`). This is a small, English-only
comparison, not a general quality benchmark; Nepali text and Nepal-specific
identifiers will require explicit pattern recognizers and separate tests.

A worker `capabilities` probe takes a median of about 358 ms wall time
(about 117 ms inside the worker) because it starts a new Python process. Presidio
initialisation is much more expensive: approximately 6 seconds for a one-shot
analysis process on this machine. Later profiling integration must batch values
into one worker invocation per profiling run rather than starting a model per
value. These costs are documented as a synchronous prototype limitation.

### Stage A verification (historical)

- 78 core tests passed before Stage B.
- The real worker reports Python 3.12.10, SDV 2.2.0, CTGAN 0.13.0,
  Presidio 2.2.366, spaCy 3.8.21 and both evaluated model versions.
- `pip check` reports no broken requirements in `.venv-ml`.
- The existing `.venv` still runs Python 3.15.2 with its Sprint 1 package pins;
  no ML/NLP package was installed there.

## 10. Sprint 2 Stage B — synthetic data generation

### Component flow

```mermaid
sequenceDiagram
    participant API as Synthesis API
    participant G as Generation service
    participant FS as Private storage
    participant C as MLWorkerClient
    participant W as workers.ml generation
    participant DB as PostgreSQL

    API->>G: generate_synthetic_dataset(dataset, model, rows, seed, config)
    G->>FS: Copy source read-only into temp workspace
    G->>G: SHA-256 private copy; compare stored checksum
    G->>C: run("generate", paths + limits + config, timeout)
    C->>W: request.json
    W->>W: Validate payload, seed RNGs, train SDV, sample
    W->>W: Write and verify generated CSV
    W-->>C: response.json (aggregate metadata only)
    C-->>G: Validated worker response
    G->>G: Re-hash private source copy
    G->>G: Re-validate generated CSV columns/rows/encoding/size
    G->>FS: Save generated CSV under synthetic/YYYY/MM/
    G->>DB: Insert SyntheticDataset (cleanup file if insert fails)
    G->>G: Remove temp workspace
    API-->>API: Serialize safe metadata only
```

### Storage and ownership

`SyntheticDataset` is a separate model from `Dataset`. It stores source
provenance, explicit model choice, seed, effective configuration, safe aggregate
metadata, schema, dimensions, checksum, duration and a private file. Access is
derived from `source_dataset.owner`; explicit administrators can review.
Cross-user requests return 404.

Generated files are saved under non-guessable `synthetic/YYYY/MM/<uuid>.csv`
paths and are only reachable through the authenticated download route. The
source dataset's original bytes and checksum are never modified. A worker
receives a private temporary copy; the service verifies the source checksum
before the run and re-hashes the copy afterwards.

### Worker metadata boundary

SDV 2.2.0 metadata contains category values and ranges. Returning
`Metadata.to_dict()` would leak source values into API responses and JSON
storage. The worker therefore extracts only per-column `sdtype` strings and
returns aggregate counts, controlled warning strings and package versions.
The core service ignores unknown worker fields and validates warning prefixes.

### Limits and failure handling

Generation is synchronous with a 600-second default timeout. Inputs, outputs,
rows, columns, training rows, CTGAN epochs and batch size are bounded. CTGAN
requires at least two training rows. If the source exceeds the training-row cap,
the worker samples deterministically and records `training_rows_capped`.

Errors map to safe API responses:

- invalid input/config → 400;
- unvalidated source, unreadable/oversized source or checksum mismatch → 409;
- worker unavailable → 503;
- worker timeout → 504;
- worker crash, protocol error or invalid output → 500.

Exception messages from pandas/SDV/storage are not copied into API responses or
logs. Temporary request/response/output files are removed on every outcome. If
database persistence fails after the generated file is stored, cleanup checks
whether the row exists and deletes uncommitted candidate files idempotently.

### Privacy position

Stage B records many-to-one provenance and makes reproducibility best-effort via
recorded seeds, but it is **not** a privacy guarantee. High-cardinality text and
identifier-like columns can be reproduced; CTGAN can generate implausible
values; and all-null/constant columns are preserved with warnings. Stage D
(section 12) measures empirical privacy and utility. Nepal-specific PII
detection is provided by Stage C (section 11) and is not solved by synthetic
generation alone.

### Stage B verification (historical)

- Stage B added 53 generation tests plus a worker config-limit test; the full
  core suite passed in the `.venv` at that stage.
- Real Gaussian Copula and CTGAN generation pass through `.venv-ml`.
- `manage.py check`, migration drift check and OpenAPI validation pass.
- Detailed tests, API examples and limitations are in
  [sprint-2-stage-b.md](sprint-2-stage-b.md).

## 11. Sprint 2 Stage C — worker-based PII detection

### Component flow

```mermaid
sequenceDiagram
    participant API as Profiling API
    participant E as Profiling engine
    participant S as Sensitive-data service
    participant C as MLWorkerClient
    participant W as workers.ml pii command
    participant DB as PostgreSQL

    API->>E: create_profile_report(dataset)
    E->>E: Load bounded DataFrame, infer schema
    E->>S: analyze_sensitive_data(df)
    S->>S: Regex sample (100/column) + column-name rules
    S->>S: Select worker values round-robin (20/column, 2000/run cap)
    S->>C: run("pii", columns + context + entities + limits, timeout)
    C->>W: request.json (private temp file)
    W->>W: Validate payload, lazy-load Presidio/spaCy/phonenumbers
    W->>W: Analyse values; return aggregate counts and engine versions
    W-->>C: response.json (no raw values or spans)
    C-->>S: Validated protocol response
    S->>S: Validate allow-listed entities, counts, engine versions
    S-->>E: Detected entities, classifications, method/sampling metadata
    E->>DB: Store immutable JSON report without matched values
```

### Worker contract

- At Stage C the worker version was `0.3.0` with commands `capabilities`,
  `generate` and `pii`; Stage D adds `evaluate` and bumps the worker to `0.4.0`
  (section 12).
- Request payload: `columns` (`column_index`, normalized `context`, sampled
  `values`), `entities`, `max_values`, `max_columns`, `max_text_length`,
  `spacy_model`, `language` (`"en"` only). Validation rejects oversized,
  duplicate, non-string, NUL-containing or unsupported values/entities.
- Response: `columns` (`column_index`, `sample_size`, aggregate `detections` of
  `entity_type` and `match_count`), `column_count`, `value_count`,
  `detected_entity_types`, and `engine` versions (Presidio, spaCy, model,
  phonenumbers, Python). Raw values, spans and text are never returned.
- Presidio uses `NlpEngineProvider` with the explicit
  `ASDE_PRESIDIO_SPACY_MODEL` model (default `en_core_web_sm`), maps
  `ORG`/`ORGANIZATION` to `ORGANIZATION`, ignores non-requested labels, and
  registers the custom Nepal phone and PAN recognizers. Imports are lazy so
  `capabilities` and `generate` do not load the NLP stack.
- The core validates worker output strictly (expected columns/sample sizes,
  allow-listed unique entities, bounded non-negative counts, summary counts,
  versions) and ignores unknown extra fields. Any protocol/validation failure
  maps to `pii_worker_status="invalid_result"` or the corresponding safe error
  status and never copies worker text into logs or API responses.

### Defaults and failure behaviour

| Setting | Default |
|---|---:|
| `ASDE_ENABLE_PRESIDIO` | `True` |
| `ASDE_PRESIDIO_SPACY_MODEL` | `en_core_web_sm` |
| `ASDE_PII_WORKER_TIMEOUT_SECONDS` | 120 seconds |
| `ASDE_PII_WORKER_MAX_VALUES` | 2,000 values per profiling run |
| `ASDE_PII_WORKER_COLUMN_SAMPLE_SIZE` | 20 values per column |
| `ASDE_PII_WORKER_MAX_TEXT_LENGTH` | 1,000 characters per value |
| `ASDE_PII_FALLBACK_TO_REGEX` | `True` |

With fallback enabled, unavailable worker/environment/model or worker errors
yield regex/column-name results and safe metadata (`pii_worker_status`,
`pii_worker_error_code`, `pii_worker_value_cap`, `sampling`). With fallback
disabled, `SensitiveAnalysisUnavailable` causes profiling to fail safely and
sets `profile_status="failed"` without storing raw source text in the error.
`ASDE_ENABLE_PRESIDIO=False` skips the worker.

### Verification

- Stage C adds `tests/test_pii_detection.py`, covering fake-worker profiling
  integration, sampling caps/round-robin metadata, timeout/unavailable/error/
  malformed-protocol fallback, tampered worker result rejection, unknown-field
  ignoring, API metadata/redaction, payload validation and real `.venv-ml`
  Presidio/Nepal recognizer smoke tests.
- Existing profiling suites use a deterministic autouse fake PII worker.
- `requirements-ml.txt` adds `phonenumbers==9.0.45` as a direct dependency (same
  pinned version); the core `.venv` is unchanged.
- Detailed test results, limitations and design decisions are in
  [sprint-2-stage-c.md](sprint-2-stage-c.md).

## 12. Sprint 2 Stage D — privacy and utility evaluation

### Component flow

```mermaid
sequenceDiagram
    participant API as Evaluation API
    participant S as Evaluation service
    participant FS as Private temp workspace
    participant C as MLWorkerClient
    participant W as workers.ml evaluate
    participant DB as PostgreSQL

    API->>S: create_evaluation_job(synthetic, target, task, seed)
    S->>S: Validate source schema + config before creating job
    S->>DB: Insert EvaluationJob (running)
    S->>FS: Copy source + synthetic CSVs (size-limited)
    S->>S: SHA-256 copies; compare stored checksums
    S->>C: run("evaluate", paths + schema + config + limits, timeout=300s)
    C->>W: request.json
    W->>W: Validate payload, read bounded CSVs, compute metrics
    W-->>C: response.json (aggregate metrics, engine, warnings only)
    C-->>S: Validated worker response
    S->>S: Re-hash both private copies
    S->>S: Strictly whitelist/validate metrics, engine, warnings
    S->>DB: Persist completed metrics/metadata OR safe failure metadata
    S->>S: Delete temp workspace on every outcome
    API-->>API: Serialize safe aggregate data only
```

### Storage and ownership

`EvaluationJob` stores source and synthetic provenance, the source owner as job
owner, status (`pending`, `running`, `completed`, `failed`), effective
configuration and limits, aggregate metrics, safe metadata (worker/engine
versions, warnings, private-copy checksums/sizes), failure code/message,
lifecycle timestamps and duration. Temporary evaluation input copies are never
stored in Django file storage; they live in a per-run private temporary
directory and are removed on success, failure, timeout or invalid output.

Access is scoped to `owner = request.user`; explicit administrators see all jobs.
Creating an evaluation also requires access to the synthetic dataset and its
source. Cross-user requests return 404.

### Configuration validation

All request fields are optional:

- `target_column`: must exist in the source schema.
- `task_type`: `classification` (default when a target is supplied) or
  `regression`; regression requires an `integer`/`float` source-schema target;
  `task_type` without `target_column` is rejected.
- `random_seed`: `0..2^32-1`; a cryptographically generated seed is recorded
  when omitted.

Request-validation errors and source-status/relationship conflicts discovered
before execution do not create a job row. Once a row exists, runtime conflicts,
worker errors/timeouts and invalid metrics transition it to `failed` with a
safe `failure_code`/`failure_message`.

### Worker contract and result validation

The worker command `evaluate` (worker version `0.4.0`, protocol version 1)
accepts only `source_path`, `synthetic_path`, `columns`, `schema`,
`configuration` and `limits`. Paths are server-controlled private temporary
files; the payload contains no dataset rows or values. The worker enforces hard
caps on input bytes (100 MB), rows (1,000,000), columns (1,000), column-name
length and config/limit keys; rejects identical or missing paths, unreadable or
empty CSVs, header/schema mismatches, duplicate/unsupported columns and invalid
targets.

The core strictly validates the worker result before persisting: column order
and types, row-count/truncation invariants, statistical metric ranges, TSTR
status/metrics/sample caps, MIA method/status/sample caps, DCR method/direction/
ordering/counts/threshold, safe numeric dotted engine version strings (for
example `1.10.0` or `3.12.10`) and allow-listed warning codes. Unknown or leaky
fields returned by the worker are ignored and never persisted or logged. Both
private copies are re-hashed after the worker returns to detect modification.

### Metrics and honest limitations

- **Statistical utility**: per-column numeric mean/std differences with a
  heuristic similarity `1 / (1 + relative_error)`, and categorical total
  variation distance plus shared-category coverage; each column similarity is
  multiplied by `(1 - missing_rate_difference)` and averaged. This compares
  aggregate marginals only; it does not capture correlations, joint
  distributions, semantic validity or downstream usefulness.
- **TSTR**: a simple baseline (median/one-hot preprocessing; logistic
  regression for classification, ridge regression for regression) is trained on
  synthetic rows and evaluated on a seeded held-out source split. Classification
  reports accuracy, balanced accuracy, macro-F1 and class count; regression
  reports MAE, RMSE and nullable R². It uses one target, one split and one model
  family; results are dataset- and seed-dependent.
- **MIA baseline**: a seeded 75/25 logistic-regression attacker tries to
  distinguish source rows (label 1) from synthetic rows (label 0) in the same
  encoded feature space, reporting ROC-AUC, accuracy and balanced accuracy.
  This is a distributional distinguishability baseline, **not** a true
  membership-inference attack against generator training membership, and it
  does not model adaptive attackers, shadow models or differential privacy.
  Low distinguishability can mean good privacy or simple distributional
  similarity; if synthetic rows copy source rows, DCR is needed to expose the
  copying risk.
- **DCR**: sampled synthetic rows are encoded (numeric median imputation fit on
  the combined sampled frames + indicator, scaling; categorical `__missing__`
  token and one-hot capped at 20 categories) and compared with sampled source
  rows using Euclidean distance; p05/median/p95/min/mean and exact/near-duplicate
  counts (threshold 0.05) are reported. Exact matches are detected with
  canonical raw row keys (after the same parsing/coercion) in addition to the
  encoded distance matrix, because floating-point/BLAS rounding can leave a tiny
  non-zero distance for identical encoded rows; exact matches have nearest
  distance forced to 0.0 and near duplicates include exact matches. Distances
  depend on encoding, caps, missing-value handling and dataset scale; they are
  not a non-membership, non-reidentification or anonymity proof.
- **Bounded execution**: row truncation and sample caps are reported as
  warnings (`source_rows_truncated`, `synthetic_rows_truncated`,
  `tstr_rows_capped`, `mia_rows_capped`, `dcr_rows_capped`). Insufficient
  rows/classes or unusable encodings yield `unavailable` statuses with safe
  reasons rather than fabricated numbers.

### Limits and failure handling

| Setting | Default |
|---|---:|
| `ASDE_EVALUATION_TIMEOUT_SECONDS` | 300 seconds |
| `ASDE_EVALUATION_MAX_INPUT_BYTES` | 25 MB per dataset (hard worker cap 100 MB) |
| `ASDE_EVALUATION_MAX_ROWS` | 50,000 rows per dataset (hard worker cap 1,000,000) |
| `ASDE_EVALUATION_TSTR_MAX_ROWS` | 10,000 rows per dataset |
| `ASDE_EVALUATION_MIA_MAX_ROWS` | 5,000 rows per dataset |
| `ASDE_EVALUATION_DCR_MAX_ROWS` | 1,000 rows per dataset |
| `ASDE_MAX_DATASET_COLUMNS` | 200 (hard worker cap 1,000) |

Errors map to safe API responses: invalid request/config → 400; source not
validated, missing/empty/oversized input or checksum mismatch → 409; results
requested before completion → 409 `evaluation_not_completed`; worker unavailable
→ 503; timeout → 504; worker crash/protocol/invalid metrics → 500. Internal
paths, worker stderr, exception messages and source values are never copied
into API responses or logs.

### Verification

- Stage D adds `tests/test_evaluation.py` covering deterministic statistical
  metrics, numeric/categorical handling and missing values, TSTR classification/
  regression and invalid targets, MIA and DCR, empty/malformed datasets, worker
  request/response validation, failures/timeouts/tamper detection/leak rejection,
  persistence, auth/ownership/admin isolation, sensitive-data prevention, and
  real `.venv-ml` smoke tests.
- Existing suites use a deterministic autouse fake evaluation worker; the real
  worker smoke tests skip when `.venv-ml` is absent.
- Detailed API examples, tests and limitations are in
  [sprint-2-stage-d.md](sprint-2-stage-d.md).

## 13. Sprint 3 Stage A — exchange request workflow

### Component flow

```mermaid
sequenceDiagram
    participant R as Requester
    participant O as Owner / Admin
    participant API as Exchange API
    participant S as Exchange request service
    participant DB as PostgreSQL

    R->>API: POST /api/v1/exchange/requests/ (synthetic_dataset, justification)
    API->>S: create_exchange_request()
    S->>DB: Load synthetic dataset + source owner; validate eligibility/ownership
    S->>DB: Reject duplicate pending; insert pending row (partial unique backstop)
    S-->>API: Serialize safe request metadata
    R->>API: POST .../{id}/cancel/ OR O->>API: POST .../{id}/approve|reject/
    API->>API: Accessible queryset + object permission check
    API->>S: approve/reject/cancel lifecycle service
    S->>DB: BEGIN; SELECT ... FOR UPDATE
    S->>S: Verify visibility, authority, pending state (and eligibility for approve)
    S->>DB: Update status, decided_by, decided_at; COMMIT
    S-->>API: Serialize updated request
```

### Model, constraints and lifecycle

`ExchangeRequest` has a UUID primary key, requester and owner foreign keys to the
user model, a target synthetic dataset foreign key, owner snapshot, status
(`pending`, `approved`, `rejected`, `cancelled`), optional justification
(maximum 2,000 characters), decision actor/timestamp, and created/updated
timestamps. Deleting the requester, owner, synthetic dataset or its source
dataset cascades to requests; deleting the decision actor sets `decided_by` to
null while keeping the terminal status and timestamp.

Database constraints enforce:

- only the four valid status values;
- `requester_id <> owner_id`;
- pending rows have null `decided_at` and `decided_by`; terminal rows have
  non-null `decided_at`;
- at most one pending request per `(requester, synthetic_dataset)` via a partial
  unique constraint, allowing a new request after any terminal decision.

Creation requires an existing synthetic dataset owned by another user, a
`validated` source dataset, positive row/column counts and an existing private
synthetic file. Approval re-checks eligibility and returns 409 if the dataset
has become ineligible. Creation and transitions use service-layer
`transaction.atomic()`; transitions use `select_for_update` and all lifecycle
errors map to safe structured codes/statuses.

### API, access and Stage 3A boundary

Base path `/api/v1/exchange/requests/`: paginated list/create, detail and
`approve/`, `reject/`, `cancel/` action endpoints. List filters are `status`,
`synthetic_dataset` and `role` (`requester`/`owner`). Requester, owner,
synthetic dataset, status and decision fields are server-controlled; forged
client fields are ignored. Cross-user 404 hiding and object permissions match
the service checks. OpenAPI documents all endpoints under the `exchange` tag.

Sprint 3A intentionally does not add download delivery, signed URLs/tokens,
audit dashboards, notifications, request expiry or frontend/deployment changes.
Those delivery/audit capabilities are implemented in Stage 3B (§14) without
changing the Stage 3A lifecycle API or its request model constraints. Detailed
API examples, tests, verification and limitations are in
[sprint-3-stage-a.md](sprint-3-stage-a.md).

## 14. Sprint 3 Stage B — secure delivery, audit, history and report retrieval

### Component flow

```mermaid
sequenceDiagram
    participant R as Requester
    participant O as Owner / Admin
    participant API as Exchange API
    participant D as Delivery service
    participant P as Report service
    participant A as Audit service
    participant DB as PostgreSQL
    participant FS as Private file storage

    R->>API: GET /exchange/requests/{id}/download/
    API->>D: prepare_exchange_download(actor, id)
    D->>DB: Load requester-owned request; require approved
    D->>FS: Open private synthetic file
    D->>D: Hash chunks (SHA-256), verify checksum + size, rewind
    D->>A: record_audit_event(dataset_downloaded, safe metadata)
    A->>DB: INSERT ExchangeAuditEvent
    D-->>API: FileResponse(handle) with safe name + private headers
    API-->>R: 200 text/csv stream (audited once delivery is prepared)

    R->>API: GET .../evaluation-report/[?evaluation=uuid]
    API->>P: get_exchange_evaluation_report(...)
    P->>DB: Authorize approved requester / owner / admin; select completed persisted EvaluationJob
    P->>A: record_audit_event(evaluation_report_accessed, safe metadata)
    A->>DB: INSERT ExchangeAuditEvent
    P-->>API: EvaluationJob + selection metadata
    API-->>R: 200 aggregate evaluation report

    R->>API: GET /exchange/history/ or /exchange/audit-events/
    API->>DB: Visibility-scoped, filtered, paginated read-only query
    API-->>R: 200 page of requests / audit events
```

### Secure download architecture

- Endpoint: `GET /api/v1/exchange/requests/{uuid:pk}/download/` (GET only, DRF
  authenticated). The service loads the request through a requester-scoped
  queryset; missing, malformed, unrelated or owner/admin requests return **404**
  `exchange_not_found` (owners/admins use the existing synthetic download
  endpoint). Pending/rejected/cancelled requests return **409**
  `exchange_not_approved`.
- The synthetic dataset is re-checked for eligibility (validated source,
  positive dimensions, stored private file exists). The service opens the file
  via Django storage in binary mode, reads 1 MiB chunks through SHA-256,
  verifies a non-empty stored checksum matches and verifies `file_size` when
  present, then rewinds and streams from the same handle. Missing, empty,
  mismatched or unreadable artifacts return **409**
  `exchange_download_unavailable`. Checksum errors, paths and stack traces are
  never returned.
- The response is a streaming `FileResponse` with `Content-Type: text/csv`,
  `Content-Disposition: attachment; filename="<slugified-name>-<id8>.csv"`,
  `Cache-Control: private, no-store` and `X-Content-Type-Options: nosniff`.
  The filename is built from a bounded slug of the dataset name plus a short
  UUID prefix; the raw stored filename/path is never used.
- After verification succeeds and before returning the response, one
  `dataset_downloaded` event is written with `{file_size, checksum_verified}`.
  If the audit write fails, the handle is closed and the request fails with
  safe **500** `exchange_audit_failed`; no file bytes are served. Failed
  attempts do not create audit events. Once streaming starts, the server cannot
  confirm complete client receipt.

### Append-only audit architecture

- `ExchangeAuditEvent` fields: UUID `id`, nullable `actor`,
  nullable `exchange_request`, nullable `synthetic_dataset` (all
  `ON DELETE SET NULL`), `event_type`, JSON `metadata` (default `{}`) and
  indexed `created_at`. Ordering is newest first (`-created_at`).
- `event_type` choices are constrained at model/serializer/database level:
  `request_created`, `request_approved`, `request_rejected`,
  `request_cancelled`, `dataset_downloaded`, `evaluation_report_accessed`.
  Indexes cover `(exchange_request, -created_at)`,
  `(synthetic_dataset, -created_at)`, `(actor, -created_at)` and
  `(event_type, -created_at)`.
- `record_audit_event()` is the sole write path. It validates event type,
  authenticated actor (or explicit system `None`), request existence and that
  actor/dataset provenance matches the request. Metadata must be a JSON object
  with finite scalars, depth ≤ 4, ≤50 items per container, strings ≤500 chars
  and no forbidden sensitive keys (paths, content, tokens, passwords, cookies,
  sessions, justification, email/phone/address, raw rows, etc.).
- Lifecycle services write the create/approve/reject/cancel event inside the
  same `transaction.atomic()` as the request mutation; an audit failure rolls
  back the request. Download/report services write events only on success and
  propagate safe errors if persistence fails.
- Instance `save()` refuses updates to existing rows and `delete()` refuses
  deletion; Django admin registrations are fully read-only for audit events.
  Database FKs use `SET_NULL` so history survives deletion of the requester,
  owner, actor, exchange request or synthetic dataset.

### History and audit APIs

- `GET /api/v1/exchange/history/`: read-only, authenticated, paginated
  exchange-request list newest first. Filters: `status`, `synthetic_dataset`,
  `role` (`requester`/`owner`), `created_after`, `created_before` (ISO 8601,
  `created_after <= created_before`). Visibility: requester/owner/admin scoping;
  unrelated users get an empty page.
- `GET /api/v1/exchange/audit-events/`: read-only, authenticated, paginated
  audit-event list newest first. Filters: `event_type`, `exchange_request`,
  `synthetic_dataset`, `actor` (positive integer user ID), `created_after`,
  `created_before`. Visibility is scoped first, then filters are applied;
  non-admins see events attached to requests where they are requester or owner
  (so events with deleted requests survive for administrators only).
- Both endpoints expose only GET (write verbs are 405 for authenticated users,
  401 anonymously), use the standard page-number pagination (default 20, max
  100) and document their parameters/responses in OpenAPI.

### Evaluation report retrieval

- Endpoint: `GET /api/v1/exchange/requests/{uuid:pk}/evaluation-report/` with
  optional query `evaluation=<uuid>`. Reads persisted `EvaluationJob` rows only;
  the ML worker and evaluation service are never invoked.
- Authorization: unrelated users and missing/malformed requests receive **404**
  `exchange_not_found`; requester access requires `approved` status (otherwise
  **409** `exchange_not_approved`); dataset owner and explicit administrators
  retain existing evaluation access even for pending requests.
- Selection: an explicit `evaluation` UUID must belong to the exchange's
  synthetic dataset (else **404** `exchange_report_not_found`) and be
  `completed` (else **409** `exchange_report_unavailable` with its
  `evaluation_status`). Without an explicit UUID, the most recent completed
  evaluation order is `completed_at DESC NULLS LAST`, `created_at DESC`,
  `id DESC`; no completed evaluation returns **409**
  `exchange_report_unavailable` with the latest evaluation status or `null`
  when none exists. Responses include the `EvaluationResultSerializer` fields
  plus `status_display`, `duration_ms`, `exchange_request`, `selection`
  (`explicit`/`latest_completed`) and `available_completed_evaluations`.
- Successful retrieval writes one `evaluation_report_accessed` event with
  `{evaluation_id, selection, evaluation_status}`; failed attempts write none.

### Security, tests and documentation

- No raw dataset rows, file bytes, storage paths, tokens, session data,
  justification or internal worker/audit errors are serialized in any new
  response or audit metadata. Owner/admin keep using the existing synthetic
  download endpoint rather than gaining exchange download access.
- New suites (`tests/test_exchange_download.py`,
  `test_exchange_report.py`, `test_exchange_audit.py`,
  `test_exchange_sprint3b_integration.py`, shared `exchange_helpers.py`) cover
  streaming/checksum/header/filename integrity, requester-only authorization,
  non-approved/unavailable errors, success-only auditing and audit-failure
  abort, report selection/authorization/no-worker behavior, append-only event
  storage/deletion retention, atomic lifecycle rollback, history/audit
  visibility/filtering/pagination/read-only behavior, sensitive-data exclusion
  and the end-to-end workflow plus OpenAPI/API-root schema.
- Full implementation notes, API examples, exact verification output and
  limitations are in [sprint-3-stage-b.md](sprint-3-stage-b.md).

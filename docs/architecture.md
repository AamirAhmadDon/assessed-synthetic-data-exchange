# ASDE Architecture (Sprint 1 + Sprint 2 Stages A–D + Sprint 3 Stage A)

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
atomic row-locked transitions.

Stage D evaluation is empirical and bounded. It does **not** provide formal
differential privacy, an adaptive membership-inference attack framework, or an
anonymity certificate. Sprint 3 Stage A records exchange-request metadata and
decisions only: approval does **not** grant file download access by itself.
Download delivery, short-lived tokens/signed URLs, audit dashboards,
notifications and frontend/deployment work remain outside Stage 3A (Sprint 3B).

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
        ExchangeAPI[Exchange API<br/>create / list / detail / approve / reject / cancel]
        Ingest[Ingestion service]
        Validator[CSV validator]
        Engine[Profiling engine]
        Sensitive[Sensitive-data layer]
        Generation[Generation service]
        Evaluation[Evaluation service]
        Exchange[Exchange request service]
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
  dataset contents, files or internal paths are stored or returned.** Approval
  is an authorization record only in Sprint 3A and does not serve files.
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
- `access.py`: single source of truth for visibility (requesters see their own
  requests, owners see requests for their synthetic datasets, explicit
  administrators see all) and validated list filters (`status`,
  `synthetic_dataset`, `role`).
- `permissions.py`: object-level participant/owner-or-admin/requester checks
  matching the service enforcement.
- `services/requests.py`: creation validation/eligibility, duplicate-pending
  protection and atomic `select_for_update` lifecycle transitions.
- `exceptions.py`: safe structured error codes and API status mapping.
- API views/serializers/urls: create/list, retrieve, approve, reject and cancel
  under `/api/v1/exchange/requests/`, with OpenAPI `exchange` tag.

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
- Exchange-request route registration, API-root entry and OpenAPI `exchange`
  tag.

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
also the backstop for concurrent creation.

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
- Unauthorized cross-user access returns 404 to avoid revealing that another
  user's dataset, synthetic output, evaluation or exchange request exists.
- Uploaded files are never exposed through `MEDIA_URL`; there is no unauthenticated
  file-serving route.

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
  `exchange_not_found` and `exchange_dataset_not_found` (404),
  `exchange_dataset_ineligible`, `exchange_duplicate_pending` and
  `exchange_not_pending` (409). Internal details, dataset paths and unrelated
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
| Stage 3A approval metadata only | Keeps request/decision workflow separate from Sprint 3B download delivery, tokens and audit infrastructure. |

## 8. Extension points for Sprint 2+

- Add a task queue (Celery/RQ) for asynchronous validation, profiling,
  generation and evaluation.
- Add a source-dataset download endpoint with authorization and audit logging.
- Add Sprint 3B approved-exchange download delivery (authorized owner/requester
  delivery checks, short-lived tokens or signed URLs, audit logs), notifications,
  request expiry and moderation dashboards.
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
Approved requests are decision records only; Sprint 3B must enforce approved
state and authorization at delivery time. Detailed API examples, tests,
verification and limitations are in
[sprint-3-stage-a.md](sprint-3-stage-a.md).

# ASDE Architecture (Sprint 1)

## 1. Scope

Sprint 1 provides the Django REST Framework backend foundation for ASDE:

- user accounts and role metadata;
- authenticated, ownership-scoped dataset management;
- private CSV ingestion and structural validation;
- relational metadata storage in PostgreSQL;
- statistical and quality profiling;
- an initial, review-oriented sensitive-data identification layer.

Synthetic-data generation, privacy-attack evaluation and dataset exchange are
outside Sprint 1.

## 2. High-level architecture

```mermaid
flowchart LR
    Client[API client<br/>curl / browser / future frontend]
    Docs[Swagger UI<br/>drf-spectacular]

    subgraph Django["Django 5.2 application"]
        Auth[Accounts API<br/>register / login / me]
        DatasetAPI[Datasets API<br/>list / upload / retrieve / delete / validate]
        ProfileAPI[Profiling API<br/>POST / GET]
        Ingest[Ingestion service]
        Validator[CSV validator]
        Engine[Profiling engine]
        Sensitive[Sensitive-data layer]
        Access[Ownership access helpers]
        ORM[Django ORM]
    end

    DB[(PostgreSQL<br/>metadata, reports, users)]
    Files[(Private file storage<br/>original CSV bytes)]
    Presidio[[Optional Presidio<br/>NLP adapter]]

    Client -->|JSON| Auth
    Client -->|JSON| DatasetAPI
    Client -->|JSON| ProfileAPI
    Docs -->|OpenAPI| Client

    DatasetAPI --> Access
    ProfileAPI --> Access
    DatasetAPI --> Ingest
    Ingest --> Validator
    Ingest --> Files
    Ingest --> ORM
    ProfileAPI --> Engine
    Engine --> Sensitive
    Sensitive -.optional.-> Presidio
    Engine --> Files
    Engine --> ORM
    Auth --> ORM
    ORM --> DB
```

Key boundaries:

- **PostgreSQL stores metadata and reports, never CSV contents.**
- **Django file storage stores the original uploaded bytes unchanged.**
- Views are thin; validation and profiling live in reusable service modules.
- The profiling engine knows nothing about HTTP serializers.
- Sensitive-data analysis is isolated from statistical profiling and degrades
  gracefully when Presidio is unavailable.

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
- `services/sensitive.py`: optional Presidio and regex/column-name fallback.
- `services/json_utils.py`: strict conversion of Pandas/NumPy values to
  PostgreSQL-JSON-safe objects.
- API views: create a new report and retrieve the latest report.

### `config`

- Environment-backed Django settings.
- Root URL routing, OpenAPI and Swagger UI.
- API root and health check.
- Shared pagination.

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

1. **Detected entities** — value-level matches from regexes and, if installed,
   Presidio. Results contain entity type, source, count and sample ratio only;
   matched values are never stored.
2. **Inferred column classifications** — column-name heuristics for
   `direct_identifier`, `quasi_identifier` and `sensitive_attribute`.

Detection currently covers potential emails, phone numbers, US SSNs, UK National
Insurance numbers, US passport-like values, and Presidio entity types such as
persons, locations, credit cards, IBANs, IP addresses and health identifiers.
Rules are configurable through `ASDE_SENSITIVE_COLUMN_RULES_JSON`.

When a column is a direct identifier or a redactable entity type, top categorical
values are replaced with `[redacted]` and numeric summaries (mean, range,
quartiles) are suppressed in the stored report. Missingness and cardinality
aggregates remain available. Non-identifying aggregate statistics for other
columns remain available to the dataset owner.

**This is a review aid, not an anonymisation guarantee.** Detection is sampled
and heuristics can both over-flag and under-flag columns.

Presidio is loaded lazily. If the package or NLP model is unavailable, the
engine logs a warning once and continues with the regex fallback. Presidio is not
installed by default in Sprint 1, so the fallback is the current runtime path.
The optional package supports Python `>=3.9,<4.0` but requires spaCy and a
language model to be installed separately.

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

### Authentication and authorization

- Authentication: `TokenAuthentication` for API clients and
  `SessionAuthentication` for browser/session clients.
- Session authentication enforces CSRF; token authentication does not require a
  CSRF token because it uses an explicit `Authorization` header.
- Default permission: authenticated.
- Dataset visibility: owner only, except explicit administrators
  (`is_staff` or ASDE `admin` role).
- Unauthorized cross-user access returns 404 to avoid revealing that another
  user's dataset exists.
- Uploaded files are never exposed through `MEDIA_URL`; there is no unauthenticated
  file-serving route.

### Error contract

- Domain validation failures are translated to structured 400 responses:
  `{"code": "dataset_invalid", "message": "...", "errors": [...]}`.
- Authentication failures use 401.
- Missing or cross-user resources use 404.
- Profiling failures use a safe 500 response; internal exception traces are
  logged server-side and never returned.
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

## 8. Extension points for Sprint 2+

- Add a task queue (Celery/RQ) for asynchronous validation/profiling.
- Add a dataset download endpoint with authorization and audit logging.
- Add explicit dataset versioning or immutable file replacement.
- Add synthetic-data generation services, storing generated datasets separately.
- Add privacy/utility evaluation services and report models.
- Add column-level manual sensitivity overrides with provenance.
- Add token expiry/rotation or an OAuth/JWT strategy if the frontend requires it.
- Add CORS with an explicit origin allow-list once a frontend exists.
- Add observability metrics around upload, validation and profiling durations.

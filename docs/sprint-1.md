# Sprint 1 Delivery Report — Backend Foundation & Data Management

**Project:** ASDE — Assessed Synthetic Data Exchange  
**Milestone:** Sprint 1  
**Status:** Implemented and verified locally on Windows with PostgreSQL  
**Final test result:** `64 passed in 37.44s`  
**Django check:** no issues  
**Migration drift:** none detected  
**OpenAPI validation:** passed

---

## 1. Scope delivered

Sprint 1 delivers the backend foundation:

- account registration, login, token/session authentication and profiles;
- basic roles and ownership-based dataset authorization;
- private CSV upload with structural validation and preserved original bytes;
- dataset metadata, checksums, record/column counts and inferred schema;
- statistical, quality and missingness profiling;
- an initial sensitive-data identification layer;
- OpenAPI schema and Swagger UI;
- PostgreSQL persistence and migrations;
- automated tests and technical documentation.

Explicitly **out of scope** for Sprint 1: synthetic-data generation, privacy
attacks, utility evaluation and a browser frontend.

---

## 2. Implemented features

### 2.1 Accounts and authentication

- `POST /api/v1/accounts/register/` creates a user with:
  - case-insensitive username/email uniqueness checks;
  - password confirmation;
  - Django password validators;
  - hashed password storage;
  - a `UserProfile` with role `member`;
  - a DRF API token.
- `POST /api/v1/accounts/login/` accepts username **or** email, returns a token
  and user, and uses a generic 401 message for invalid credentials.
- `GET /api/v1/accounts/me/` returns the authenticated profile.
- `POST /api/v1/accounts/logout/` deletes the current token and flushes the
  session.
- Roles: `member`, `researcher`, `admin`. Role is exposed in API responses but
  cannot be self-assigned at registration.
- Authentication classes:
  - `TokenAuthentication` (preferred, no CSRF);
  - `SessionAuthentication` (CSRF enforced).
- Unauthenticated protected requests return 401, not 403, because token auth
  supplies a challenge.

### 2.2 Dataset ingestion

- Multipart upload at `POST /api/v1/datasets/`.
- Optional display name and description; name defaults to the filename stem.
- Upload constraints:
  - `.csv` extension only;
  - configurable byte limit (default 25 MB);
  - non-empty file;
  - UTF-8 or UTF-8 BOM;
  - NUL-byte rejection;
  - header presence and non-empty, unique names (trimmed, case-folded);
  - consistent field counts per row;
  - malformed quoting detection;
  - at least one non-empty record;
  - configurable record, column and cell limits.
- Original file stored unchanged with a generated, non-guessable path:
  `datasets/YYYY/MM/<uuid>.csv`.
- SHA-256 checksum, byte size, original filename and timestamps stored.
- Validation error responses are structured:
  `{code, message, errors: [{code, message, row_number?, column?}]}`.
- Invalid uploads delete both the database row and the stored file.
- Dataset lifecycle: `uploaded → validating → validated | failed`.
- Validation is streaming and read-only; schema inference uses a bounded sample.
- Re-validation endpoint refreshes counts/schema or persists failure.

### 2.3 Dataset API

- Paginated list (`page`, `page_size`, default 20, max 100), newest first.
- Retrieve metadata (never the file path or bytes).
- Delete dataset, cascade reports, remove stored file after commit.
- Re-validate.
- Ownership scoping; staff/ASDE admin can access all datasets.
- Cross-user access returns 404 to avoid existence disclosure.

### 2.4 Profiling

- Automatic synchronous profiling after a successful upload.
- Manual `POST /api/v1/datasets/{id}/profile/` to create a new snapshot.
- `GET` returns the newest report; 404 when none exists.
- Dataset-level statistics:
  - records, columns, cells, memory usage, file size;
  - missing cells/percentage, rows with missing values;
  - duplicate records/percentage;
  - type counts.
- Column-level statistics by inferred type:
  - integer/float: count, mean, median, std, min, max, quartiles, IQR, zeros,
    negatives, non-finite values;
  - categorical: unique count/percentage and top-N values;
  - boolean: true/false counts and percentages;
  - datetime: min, max, range in days and parse failures;
  - unknown/all-missing: missing and uniqueness only.
- Quality report:
  - completeness percentage;
  - columns with missing values;
  - empty and constant columns;
  - duplicate records;
  - non-finite numeric values;
  - severity-coded findings.
- Reports stored as immutable JSONB snapshots; re-profiling retains history.
- Strict JSON-safe conversion for NumPy/Pandas/Decimal/datetime values and
  non-finite floats.
- `profile_status`: `not_profiled → profiling → completed | failed`, with a
  safe `profile_error` and retry support.
- Profiling failure after a valid upload does not discard the dataset.

### 2.5 Sensitive-data layer

- Optional Microsoft Presidio adapter, imported lazily.
- Regex fallback covering:
  - email addresses;
  - phone-number-like values;
  - US SSNs;
  - UK National Insurance numbers;
  - US passport-like values.
- Column-name heuristics for:
  - direct identifiers;
  - quasi-identifiers;
  - sensitive attributes.
- Detected entities and inferred classifications are stored separately.
- No matched raw values are stored; direct-identifier categorical frequencies
  are redacted and numeric summaries are suppressed.
- Configurable column rules through `ASDE_SENSITIVE_COLUMN_RULES_JSON`.
- Explicit disclaimer: a heuristic review aid, not an anonymisation guarantee.
- Graceful fallback when Presidio is missing or fails to initialise.

### 2.6 API documentation and meta endpoints

- OpenAPI 3 schema: `GET /api/schema/` (YAML; `?format=json` for JSON).
- Swagger UI: `GET /api/docs/`.
- API root: `GET /api/v1/`.
- Health check including a database round-trip: `GET /api/v1/health/`.
- `manage.py spectacular --validate` passes.

### 2.7 Security

- Environment-driven configuration via `.env`; no secrets committed.
- `.env` and `.pgdata` ignored; `.env.example` documents all variables.
- PostgreSQL with Psycopg 3; parameters are handled by the ORM/driver.
- Private media storage; no `/media/` URL route.
- Generated upload paths; original filename is metadata only.
- Token and session authentication; CSRF enforced for session unsafe methods.
- Owner-only queryset scoping and an object permission class.
- 404 for cross-user resources.
- Safe 500 profiling response; traces are logged, not returned.
- Security headers: `nosniff`, `same-origin` referrer policy, `DENY` framing,
  HttpOnly session cookies, SameSite=Lax.
- Opt-in HTTPS/HSTS settings for production.
- Upload limits at Django and application levels.

---

## 3. Project structure

```text
.
├── apps/
│   ├── accounts/
│   │   ├── admin.py
│   │   ├── apps.py
│   │   ├── migrations/0001_initial.py
│   │   ├── models.py                 # UserProfile + roles
│   │   ├── permissions.py            # is_admin_user helper
│   │   ├── serializers.py            # registration/login/user
│   │   ├── signals.py                # profile auto-creation
│   │   ├── urls.py
│   │   └── views.py
│   ├── datasets/
│   │   ├── access.py                 # owner/staff queryset scoping
│   │   ├── admin.py
│   │   ├── apps.py
│   │   ├── exceptions.py             # structured 400 API exception
│   │   ├── migrations/0001_initial.py
│   │   ├── models.py                 # Dataset + upload path
│   │   ├── permissions.py            # IsDatasetOwnerOrAdmin
│   │   ├── serializers.py            # upload + safe metadata
│   │   ├── services/
│   │   │   ├── ingestion.py          # orchestration/state/cleanup
│   │   │   ├── loader.py             # bounded Pandas loading
│   │   │   ├── schema.py             # type inference
│   │   │   └── validators.py         # streaming CSV validation
│   │   ├── signals.py                # post-delete file cleanup
│   │   ├── urls.py
│   │   └── views.py
│   └── profiling/
│       ├── admin.py
│       ├── apps.py
│       ├── exceptions.py             # safe 500
│       ├── migrations/0001_initial.py
│       ├── models.py                 # ProfilingReport
│       ├── serializers.py
│       ├── services/
│       │   ├── engine.py             # profiling + quality + persistence
│       │   ├── json_utils.py         # JSON-safe conversion
│       │   └── sensitive.py          # Presidio/regex/column rules
│       ├── urls.py
│       └── views.py
├── config/
│   ├── asgi.py
│   ├── pagination.py
│   ├── settings.py
│   ├── urls.py
│   ├── views.py
│   └── wsgi.py
├── docs/
│   ├── api-documentation.md
│   ├── architecture.md
│   ├── benchmark-dataset.md
│   ├── database-design.md
│   └── sprint-1.md
├── media/datasets/.gitkeep
├── tests/
│   ├── conftest.py
│   ├── test_accounts.py
│   ├── test_api_integration.py
│   ├── test_dataset_validation.py
│   └── test_profiling.py
├── .env.example
├── .gitignore
├── manage.py
├── pytest.ini
├── requirements-optional.txt
├── requirements.txt
└── README.md
```

---

## 4. Data model and relationships

```text
User (Django built-in)
 ├── 1:1 UserProfile          role, organization
 ├── 1:1 Token                API authentication
 └── 1:N Dataset              ownership (CASCADE)

Dataset
 └── 1:N ProfilingReport      immutable snapshots (CASCADE)
```

### `UserProfile`

- OneToOne to `auth.User`, `related_name="profile"`.
- `role`: `member` | `researcher` | `admin`, indexed, default `member`.
- `organization`: optional string.
- Created automatically by a `post_save` signal.

### `Dataset`

- UUID primary key.
- Owner FK, name, description.
- `original_filename` and private `file` path.
- `file_format`, `file_size`, `checksum_sha256`.
- `record_count`, `column_count`, `schema` (JSONB).
- `status` and `validation_errors` (JSONB).
- `profile_status` and `profile_error`.
- `created_at`, `updated_at`.
- Indexes: owner+created, status, profile status.
- Check constraint: `file_size >= 0`.

### `ProfilingReport`

- UUID primary key.
- Dataset FK, `related_name="profiling_reports"`.
- `summary`, `column_statistics`, `quality_report`, `sensitive_data` (JSONB).
- `engine_version`, `duration_ms`, `created_at`.
- Dataset+created index.
- Append-only; no uniqueness on dataset because history is retained.

No CSV content is stored in PostgreSQL. Reports never expose filesystem paths.

---

## 5. API endpoints

| Method | Path | Auth | Purpose |
|---|---|---|---|
| POST | `/api/v1/accounts/register/` | Public | Register, return token/user |
| POST | `/api/v1/accounts/login/` | Public | Login by username/email, return token |
| GET | `/api/v1/accounts/me/` | Token/Session | Current profile |
| POST | `/api/v1/accounts/logout/` | Token/Session | Delete token/flush session |
| GET | `/api/v1/datasets/` | Auth | Paginated accessible datasets |
| POST | `/api/v1/datasets/` | Auth | Upload, validate and auto-profile CSV |
| GET | `/api/v1/datasets/{id}/` | Owner/Admin | Dataset metadata |
| DELETE | `/api/v1/datasets/{id}/` | Owner/Admin | Delete dataset/reports/file |
| POST | `/api/v1/datasets/{id}/validate/` | Owner/Admin | Re-validate stored file |
| POST | `/api/v1/datasets/{id}/profile/` | Owner/Admin | Create profiling snapshot |
| GET | `/api/v1/datasets/{id}/profile/` | Owner/Admin | Latest report |
| GET | `/api/v1/` | Public | API root |
| GET | `/api/v1/health/` | Public | Health check |
| GET | `/api/schema/` | Public | OpenAPI schema |
| GET | `/api/docs/` | Public | Swagger UI |
| — | `/admin/` | Staff | Django admin |

Full request/response examples: [api-documentation.md](api-documentation.md).

---

## 6. Dependencies

Runtime (`requirements.txt`):

```text
Django==5.2.20
djangorestframework==3.18.3
drf-spectacular==0.30.0
psycopg[binary]==3.3.10
pandas==3.1.2
numpy==2.5.5
scipy==1.18.1
python-dotenv==1.2.4
tzdata==2026.6
```

Test:

```text
pytest==9.2.0
pytest-django==4.14.0
```

Optional (`requirements-optional.txt`):

```text
presidio-analyzer==2.2.359
```

Notes:

- SciPy is declared for Sprint 1 compatibility but the Sprint 1 profiling
  engine does not currently require it directly. It is expected by later
  statistical/privacy work; remove it if strict minimalism is preferred.
- `tzdata` supports timezone handling on Windows.
- Presidio is optional and not installed in the current `.venv`; the adapter
  falls back to regex/column heuristics. `presidio-analyzer==2.2.359` supports
  Python `>=3.9,<4.0`, but requires spaCy and a language model, which are not
  part of the default install.
- No Celery, Redis, JWT library, CORS package or cloud SDK is included.

---

## 7. Verification results

All commands were run in the project `.venv` on Windows against PostgreSQL.

| Check | Command | Result |
|---|---|---|
| Django system check | `python manage.py check` | `System check identified no issues (0 silenced).` |
| Migration drift | `python manage.py makemigrations --check --dry-run` | `No changes detected` |
| Migrations | `python manage.py migrate --noinput` | Applied successfully |
| OpenAPI validation | `python manage.py spectacular --validate --file ...` | Exit 0, no warnings/errors |
| Test suite | `python -m pytest -q` | **64 passed in 37.44s** |
| Deployment check | `DJANGO_DEBUG=False python manage.py check --deploy` | 4 expected HTTPS warnings (see below) |

`check --deploy` reports the four expected warnings for local HTTP defaults:
`SECURE_HSTS_SECONDS`, `SECURE_SSL_REDIRECT`, `SESSION_COOKIE_SECURE` and
`CSRF_COOKIE_SECURE`. They are intentionally opt-in via `.env` so a fresh
checkout works over `http://127.0.0.1`; production deployments must enable them
(see the README checklist).

### Test coverage by area

- **Accounts (12 tests):** registration success, duplicate username/email,
  password mismatch, weak password, attempted role/staff escalation ignored,
  login by username/email, generic invalid credentials, unauthenticated `/me/`,
  profile payload, token invalidation on logout.
- **Ingestion/validation (35 tests):** valid metadata/checksum/schema, preserved
  BOM bytes, BOM acceptance, empty file, no records, blank/empty rows, empty
  column, duplicate columns, inconsistent field counts (too many/too few),
  malformed quoting, NUL bytes, invalid encoding, unsupported extension,
  oversized file, cell limit, file cleanup, upload API auth/errors, pagination,
  owner scoping, admin visibility, cross-user 404s, re-validation success and
  persisted failure, delete/file cleanup, profile GET/POST.
- **Profiling (10 tests):** summary/quality/numerical/categorical/boolean/
  datetime statistics, missing values, duplicates, sensitive classification and
  redaction, JSON round-trip, all-missing column, non-finite values, report
  history, validated precondition, JSON utility conversion, value-level entity
  detection, configurable column rules.
- **Integration (7 tests):** API root/health, schema/docs availability, schema
  paths, upload→retrieve→profile flow, no media serving, unauthenticated
  dataset/validate/profile/delete, token login reuse.

Tests use isolated temporary media roots and a PostgreSQL test database. No test
data is written to the repository's `media/` directory.

---

## 8. Environment and manual configuration

### Verified environment

- OS: Windows (PowerShell).
- Python: **3.15.2** (the environment's available interpreter; Python 3.12 is
  recommended for production/ML compatibility).
- Django: 5.2.20 LTS.
- PostgreSQL: 18, project-local cluster on port **5433**.
- Database: `asde_dev`; role `asde` with `CREATEDB` for test database creation.

### Why port 5433

A pre-existing PostgreSQL 18 service already listens on 5432 with an unknown
`postgres` password. To avoid modifying or guessing at existing data, a separate
git-ignored cluster (`.pgdata`) was initialised on 5433 for verification. The
existing service and data were untouched.

### Manual steps required by another developer

1. Install PostgreSQL and Python.
2. Create a virtual environment and install `requirements.txt`.
3. `Copy-Item .env.example .env`.
4. Set a random `DJANGO_SECRET_KEY` and real `POSTGRES_*` values.
5. Create the database role/database with `CREATEDB` for tests.
6. `python manage.py migrate`.
7. Optionally `python manage.py createsuperuser`.
8. `python manage.py runserver`.
9. For Presidio NLP detection: install `requirements-optional.txt` and a spaCy
   model; it is not part of the default install.

Important: the committed repository contains no `.env`, no database cluster and
no secrets. The local `.env` and `.pgdata` are intentionally git-ignored.

---

## 9. Unresolved issues and limitations

1. **Presidio is not installed by default.** The regex/name fallback runs in
   this environment. NLP-based detection (names, locations in free text)
   requires installing `requirements-optional.txt` plus a spaCy model; the
   optional dependency is not needed for core ingestion/profiling.
2. **Synchronous profiling.** Upload requests perform validation and profiling
   inline. Large files will hold a worker for seconds; a queue is needed before
   production-scale concurrency.
3. **No frontend/CORS.** No browser client exists yet; CORS is deliberately
   disabled rather than permissive.
4. **No synthetic-data/privacy features.** Those belong to later sprints.
5. **Email uniqueness is application-level.** The built-in Django user table
   does not enforce a unique email constraint; concurrent registrations with
   the same email could theoretically race. A database-level normalized email
   constraint or custom user model is a future decision.
6. **Tokens do not expire/rotate.** DRF tokens persist until logout or manual
   deletion. Production may require expiry, rotation or JWT/OAuth.
7. **No password reset or email verification.**
8. **Sensitive-data detection is heuristic and sampled.** It can over-flag and
   under-flag; it is not an anonymisation or risk-assessment guarantee.
9. **Validation fails fast on the first malformed row.** It does not collect all
   row-level errors, to bound memory and response size.
10. **CSV support is narrow.** Comma-delimited UTF-8/BOM only; no delimiter
    detection, Excel encodings, gzip or Parquet.
11. **Benchmark not measured.** Adult Census is documented but not downloaded or
    benchmarked in this checkout.
12. **SciPy is pinned but unused by current code.** Kept for the expected Sprint
    2 statistical work; remove if minimal dependencies are mandatory.
13. **No API rate limiting or login lockout.** Brute-force and upload-flood
    protection must be added at the application or reverse-proxy layer before a
    public deployment.
14. **No Git commit was created.** The repository had no commits and no
    configured author name. Commit/push was intentionally skipped rather than
    fabricating an identity or history. Files are ready to commit once
    `user.name` is configured.

---

## 10. Sprint 2 next steps

1. **Asynchronous processing.** Add Celery/RQ + Redis (or a DB-backed queue) for
   validation/profiling; expose task status or polling and use idempotent jobs.
2. **Synthetic-data generation foundation.** Dataset versioning, generator
   configuration, generated-dataset storage and lineage from source to synthetic
   output.
3. **Privacy/utility evaluation.** Define attack modules (membership inference,
   attribute inference, nearest-neighbour distance) and utility metrics, with
   reproducible reports.
4. **Sensitivity review workflow.** Manual column classification overrides with
   provenance, reviewer roles and audit logs.
5. **Frontend enablement.** Add CORS with explicit origins, a browser auth flow
   (session + CSRF), and typed API clients generated from OpenAPI.
6. **Token lifecycle.** Expiry/rotation and optional JWT; password reset and
   email verification.
7. **Abuse protection.** API rate limiting, login throttling/lockout and upload
   quotas at the application or proxy layer.
8. **Data lifecycle.** Authorized download/export, retention policies, audit
   logging, and optional object storage.
9. **Scalability.** Streaming/chunked profiling for larger files, worker memory
   limits, database query instrumentation, and concurrency tests.
10. **Benchmark execution.** Download Adult Census, run the documented protocol,
    and publish measured ingestion/profiling results.
11. **CI.** Add a GitHub Actions (or equivalent) pipeline with PostgreSQL
    service, linting, test coverage and `manage.py check --deploy`.

---

## 11. Git status

- No commit or push was performed.
- Reason: the repository has no commits and Git has an email configured but no
  `user.name`; inventing an author identity or history would be misleading.
- Intended initial commit contents: application code, migrations, tests, docs,
  `.env.example`, `.gitignore`, `requirements*.txt`, `pytest.ini`.
- Must never be committed: `.env`, `.pgdata/`, `.venv/`, `media/` uploads,
  `data/` benchmark files, caches.

To enable commits:

```powershell
git config user.name "Your Name"
git add .
git commit -m "feat: deliver Sprint 1 backend foundation and data management"
```

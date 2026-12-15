# ASDE — Assessed Synthetic Data Exchange

ASDE is an academic web platform for uploading real-world tabular datasets,
validating them, profiling their statistical structure, and preparing them for
controlled synthetic-data research. This repository currently contains the
**Sprint 1 backend: Backend Foundation & Data Management**.

> Sprint 1 does **not** generate synthetic data and does **not** run privacy
> attacks. Those are later milestones.

## Current status

Sprint 1 is implemented and verified:

- Django 5.2 LTS + Django REST Framework backend.
- PostgreSQL persistence with Psycopg 3.
- Registration, token authentication, session-aware authentication and ownership rules.
- Private CSV upload with streaming validation.
- Dataset metadata storage and lifecycle status.
- Statistical profiling with Pandas/NumPy.
- Missing-value, duplicate-record and dataset-quality analysis.
- Sensitive-data candidates using optional Presidio plus a documented regex and
  column-name fallback.
- OpenAPI schema and Swagger UI.
- Automated tests: **64 passed** in the final local run.
- Documentation for architecture, database design, API and Sprint 1 delivery.

## Feature summary

### Accounts

- Registration with Django password validation and hashed passwords.
- Login by username or email.
- DRF token authentication (preferred for API clients).
- Session authentication with CSRF enforcement.
- User profile retrieval.
- Basic roles: `member`, `researcher`, `admin`; registration always creates a
  `member` and cannot self-assign an administrative role.

### Datasets

- Multipart CSV upload.
- Private file storage outside PostgreSQL.
- Extension, size, encoding (UTF-8/BOM), header, column and row validation.
- Duplicate, empty and whitespace-only column detection.
- Malformed row/quoting detection.
- Configurable upload, row, column and cell limits.
- Metadata: original filename, size, SHA-256 checksum, record/column counts and
  inferred schema.
- Processing status: `uploaded`, `validating`, `validated`, `failed`.
- Profile status: `not_profiled`, `profiling`, `completed`, `failed`.
- Listing/pagination, retrieval, re-validation and deletion.
- Owner-only access by default; explicit administrators may review all datasets.

### Profiling

- Dataset-level record, column, memory, missing-value and duplicate statistics.
- Numerical statistics: count, mean, median, standard deviation, min, max,
  quartiles and IQR.
- Categorical statistics: cardinality and capped value frequencies (top-N).
- Boolean and datetime summaries where practical.
- Quality findings and completeness score.
- Sensitive-data candidates, with detected entities separated from inferred
  column classifications.
- Strict JSON-safe conversion for PostgreSQL `JSONField` (NaN, infinity, NaT,
  NumPy scalars, timestamps and other non-native values).
- Reports are immutable snapshots; re-profiling retains history, while the API
  returns the latest report.

## Technology stack

| Layer | Technology |
|---|---|
| Language | Python (see environment note below) |
| Web framework | Django 5.2.20 LTS |
| API | Django REST Framework 3.18.3 |
| OpenAPI | drf-spectacular 0.30.0 |
| Database | PostgreSQL with Psycopg 3 (`psycopg[binary]`) |
| Data processing | Pandas 3.1.2, NumPy 2.5.5, SciPy 1.18.1 |
| Configuration | python-dotenv |
| Tests | pytest 9.2.0, pytest-django 4.14.0 |
| Optional PII NLP | Microsoft Presidio (not installed by default; see note) |

## Repository layout

```
.
├── apps/
│   ├── accounts/          # registration, login, profiles, roles
│   ├── datasets/          # metadata, upload, validation, access
│   │   └── services/      # ingestion, schema inference, CSV validation
│   └── profiling/         # report model, profiling engine, sensitive layer
├── config/                # Django settings, URLs, pagination, meta views
├── docs/                  # architecture, database, API, Sprint 1, benchmark
├── media/datasets/        # private uploaded files (ignored except .gitkeep)
├── tests/                 # isolated pytest suites
├── .env.example           # documented environment template (no secrets)
├── .env                   # local secrets, ignored by Git
├── manage.py
├── pytest.ini
├── requirements.txt
└── requirements-optional.txt
```

## Prerequisites

- Windows 10/11 with PowerShell (the project is developed and verified there).
- PostgreSQL 14+; this checkout was verified with **PostgreSQL 18**.
- Python 3.12 is recommended for the broader ML/synthetic-data ecosystem.
- A PostgreSQL role that can create databases if you want to run the test suite.

### Python version note

The current `.venv` uses **Python 3.15.2**, because that is the interpreter
available in this environment. The pinned runtime and test dependencies install
and pass on that interpreter, but Django 5.2 LTS and the ML ecosystem are best
supported on Python 3.12/3.13.

For a new machine, prefer:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Do not delete an existing virtual environment without a reason; the current
checkout's `.venv` is functional.

### Presidio note

Presidio is **optional and not installed in the current `.venv`**. ASDE
automatically uses its documented regex/column-name fallback when Presidio is
absent. The pinned optional package (`presidio-analyzer==2.2.359`) supports
Python `>=3.9,<4.0`, including the current Python 3.15 environment, but it pulls
in spaCy and needs a spaCy language model. Install only if you need NLP-based
entity detection:

```powershell
python -m pip install -r requirements-optional.txt
python -m spacy download en_core_web_lg
```

Presidio remains optional. The application must not fail when it is absent.

## Installation

```powershell
Set-Location "C:\Users\ACER\Desktop\Assessed Synthetic Data Exchange"
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

If PowerShell blocks activation:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

## Environment configuration

Create `.env` from `.env.example`:

```powershell
Copy-Item .env.example .env
```

Generate a secret key (never reuse the example value):

```powershell
python -c "import secrets; print(secrets.token_urlsafe(64))"
```

Set it as `DJANGO_SECRET_KEY` in `.env`. Configure the PostgreSQL values for
your machine. `.env` is ignored by Git and must never be committed.

Key variables:

| Variable | Purpose |
|---|---|
| `DJANGO_SECRET_KEY` | Required Django signing secret. |
| `DJANGO_DEBUG` | `True` for local development, `False` in production. |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated host allow-list. |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | Comma-separated HTTPS origins for browser clients. |
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | Database connection. |
| `POSTGRES_HOST`, `POSTGRES_PORT` | Database host/port. |
| `DJANGO_MEDIA_ROOT` | Private uploaded-file directory. |
| `ASDE_MAX_UPLOAD_SIZE_BYTES` | Hard upload size limit (default 25 MB). |
| `ASDE_MAX_DATASET_RECORDS` | Maximum records (default 250,000). |
| `ASDE_MAX_DATASET_COLUMNS` | Maximum columns (default 200). |
| `ASDE_MAX_DATASET_CELLS` | Maximum records × columns (default 10,000,000). |
| `ASDE_SCHEMA_SAMPLE_ROWS` | Rows sampled for initial type inference. |
| `ASDE_PROFILE_TOP_VALUES` | Categorical top-N value frequencies. |
| `ASDE_ENABLE_PRESIDIO` | Opt in/out of the optional Presidio adapter. |
| `ASDE_SENSITIVE_COLUMN_RULES_JSON` | Optional JSON override for column-name classification rules. |
| `DJANGO_SECURE_SSL_REDIRECT`, `DJANGO_SESSION_COOKIE_SECURE`, `DJANGO_CSRF_COOKIE_SECURE`, `DJANGO_SECURE_HSTS_*` | HTTPS hardening switches. |

## Database setup

The application expects PostgreSQL; SQLite is intentionally not the primary
database.

### Option A — use an existing PostgreSQL server

As a PostgreSQL superuser (for example `postgres`):

```sql
CREATE ROLE asde LOGIN PASSWORD 'replace-with-a-strong-password' CREATEDB;
CREATE DATABASE asde_dev OWNER asde;
```

Set `POSTGRES_PORT=5432`, `POSTGRES_DB=asde_dev`, `POSTGRES_USER=asde` and the
password in `.env`. The `CREATEDB` privilege lets pytest-django create an
isolated `test_asde_dev` database.

### Option B — project-local PostgreSQL cluster (verification setup)

The existing system PostgreSQL on port 5432 was left untouched. For verification
I created a separate, git-ignored cluster under `.pgdata` on port **5433**. This
is what the local `.env` currently points to.

To create the same isolated cluster on Windows:

```powershell
& 'C:\Program Files\PostgreSQL\18\bin\initdb.exe' `
  -D .pgdata -U postgres --encoding=UTF8 `
  --auth-local=trust --auth-host=trust

& 'C:\Program Files\PostgreSQL\18\bin\pg_ctl.exe' `
  -D .pgdata -o "-p 5433" -l ".pgdata\server.log" start

& 'C:\Program Files\PostgreSQL\18\bin\psql.exe' `
  -h localhost -p 5433 -U postgres -d postgres `
  -c "CREATE ROLE asde LOGIN PASSWORD 'replace-with-a-strong-password' CREATEDB;"

& 'C:\Program Files\PostgreSQL\18\bin\psql.exe' `
  -h localhost -p 5433 -U postgres -d postgres `
  -c "CREATE DATABASE asde_dev OWNER asde;"
```

Then use:

```dotenv
POSTGRES_HOST=localhost
POSTGRES_PORT=5433
POSTGRES_DB=asde_dev
POSTGRES_USER=asde
POSTGRES_PASSWORD=replace-with-a-strong-password
```

Do not use trust authentication for a production or network-accessible server.
Stop the local cluster with:

```powershell
& 'C:\Program Files\PostgreSQL\18\bin\pg_ctl.exe' -D .pgdata stop
```

## Migrations and first run

```powershell
.\.venv\Scripts\Activate.ps1
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

The API is then available at `http://127.0.0.1:8000/`.

## API documentation

- Swagger UI: `http://127.0.0.1:8000/api/docs/`
- OpenAPI schema: `http://127.0.0.1:8000/api/schema/`
- API root: `http://127.0.0.1:8000/api/v1/`
- Health check: `http://127.0.0.1:8000/api/v1/health/`

A generated schema can be validated without starting the server:

```powershell
python manage.py spectacular --validate --file "$env:TEMP\asde-openapi.yaml"
```

Full endpoint examples are in [docs/api-documentation.md](docs/api-documentation.md).

## Quick API example (PowerShell)

Register:

```powershell
$body = @{
  username = "demo"
  email = "demo@example.com"
  password = "A-strong-password-123!"
  password_confirm = "A-strong-password-123!"
} | ConvertTo-Json

$registration = Invoke-RestMethod `
  -Method Post `
  -Uri "http://127.0.0.1:8000/api/v1/accounts/register/" `
  -ContentType "application/json" `
  -Body $body

$token = $registration.token
```

Upload a CSV (PowerShell 7 `-Form`; use `curl.exe` on Windows PowerShell 5.1):

```powershell
Invoke-RestMethod `
  -Method Post `
  -Uri "http://127.0.0.1:8000/api/v1/datasets/" `
  -Headers @{ Authorization = "Token $token" } `
  -Form @{ file = Get-Item .\data\processed\adult.csv; name = "Adult Census" }
```

The upload is validated and, when valid, profiled synchronously. Retrieve the
latest report:

```powershell
$datasets = Invoke-RestMethod `
  -Uri "http://127.0.0.1:8000/api/v1/datasets/" `
  -Headers @{ Authorization = "Token $token" }

$id = $datasets.results[0].id
Invoke-RestMethod `
  -Uri "http://127.0.0.1:8000/api/v1/datasets/$id/profile/" `
  -Headers @{ Authorization = "Token $token" }
```

## Running tests

```powershell
.\.venv\Scripts\Activate.ps1
python -m pytest
```

Focused suites:

```powershell
python -m pytest tests/test_accounts.py -q
python -m pytest tests/test_dataset_validation.py -q
python -m pytest tests/test_profiling.py -q
python -m pytest tests/test_api_integration.py -q
```

The tests use PostgreSQL and create an isolated test database. The database role
therefore needs `CREATEDB` (the documented role creation grants it). Test media
files are written to temporary directories, not the repository.

Latest verified result:

```text
64 passed in 37.44s
```

## Security and production checklist

Sprint 1 implements secure-by-default application behaviour, but a production
deployment still requires operation-specific configuration:

- Set `DJANGO_DEBUG=False`.
- Replace the development `DJANGO_SECRET_KEY` and never commit `.env`.
- Restrict `DJANGO_ALLOWED_HOSTS` to real hostnames.
- Serve the API over HTTPS and enable `DJANGO_SECURE_SSL_REDIRECT`,
  `DJANGO_SESSION_COOKIE_SECURE`, `DJANGO_CSRF_COOKIE_SECURE` and, once verified,
  HSTS settings.
- Set `DJANGO_CSRF_TRUSTED_ORIGINS` if a browser frontend is hosted separately.
- Use a least-privilege database role in production; `CREATEDB` is only needed
  for the test runner.
- Uploaded files are private. There is deliberately no `/media/` URL route.
  Do not add one without an authorization layer.
- Use HTTPS for token authentication; DRF tokens are bearer credentials.
- Keep the default CSV/row/column/cell limits aligned with available memory.
- Profiling is synchronous in Sprint 1. Put a production queue in front of it
  before accepting large concurrent workloads.
- CORS is intentionally not enabled in Sprint 1 because there is no browser
  frontend. Add explicit allowed origins when one is introduced.
- Upload validation is structural, not malware scanning. If untrusted users can
  upload files, scan files and isolate storage/workers appropriately.
- The sensitive-data layer is heuristic and sampled. It is **not** an
  anonymisation guarantee.

## Operational limits and decisions

- CSV only; comma-delimited UTF-8 or UTF-8 BOM.
- Default maximum upload: 25 MB.
- Default maximum records: 250,000.
- Default maximum columns: 200.
- Default maximum cells: 10,000,000.
- Files are stored unmodified in private Django file storage.
- Original filenames are metadata only; storage names are generated and
  non-guessable.
- Profiling loads a bounded DataFrame into memory in the request worker.
- Reports are immutable; re-profiling stores a new report and GET returns the
  latest.
- Cross-user dataset access returns 404 rather than revealing existence.
- Explicit administrators (`is_staff` or ASDE `admin` role) can review all
  datasets.

## Benchmark dataset

ASDE's benchmark is the UCI Adult Census Income dataset. It is **not** bundled
and has not been downloaded by this repository. See
[docs/benchmark-dataset.md](docs/benchmark-dataset.md) for official source,
placement, raw-file preservation and ingestion instructions.

## Documentation

- [Architecture](docs/architecture.md)
- [Database design](docs/database-design.md)
- [API documentation](docs/api-documentation.md)
- [Sprint 1 delivery report](docs/sprint-1.md)
- [Adult Census benchmark instructions](docs/benchmark-dataset.md)

## Known limitations

- No synthetic-data generation, privacy attacks or utility evaluation (later sprints).
- Profiling is synchronous; no Celery/queue implementation yet.
- No frontend or CORS configuration yet.
- Presidio is not installed by default; the fallback detects emails, phones,
  SSNs, UK NI numbers and US passport-like values plus column-name heuristics.
  Names in free text require Presidio's NLP model, which needs an optional
  install and a spaCy model.
- No API rate limiting or login lockout yet; a public deployment should add
  throttling at the application or reverse-proxy layer.
- Email uniqueness is enforced at registration/application level rather than by
  changing Django's built-in user table.
- No password reset, email verification, token expiry/rotation or user
  self-service profile editing in Sprint 1.
- Validation fails fast on the first malformed row/field-count problem rather
  than attempting partial repair.
- Only comma-delimited CSV is supported, although BOM-prefixed UTF-8 is handled.
- The benchmark dataset is documented but not downloaded or measured here.

## Troubleshooting

| Symptom | Action |
|---|---|
| `DJANGO_SECRET_KEY is not set` | Copy `.env.example` to `.env` and set a random secret. |
| Database connection refused | Start PostgreSQL / the project-local cluster and check host/port. |
| `permission denied to create database` in tests | Grant `CREATEDB` to the test role. |
| Presidio warning in logs | Expected when Presidio or its spaCy model is not installed; regex fallback is active. |
| Swagger UI assets do not load | Swagger UI loads its JavaScript from a CDN; ensure browser network access. |
| Static/admin styles missing | Run `python manage.py collectstatic` for a production static host. |

## Project identity

**ASDE — Assessed Synthetic Data Exchange**  
**Current milestone: Sprint 1 — Backend Foundation & Data Management**

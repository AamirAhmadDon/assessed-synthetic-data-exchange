# ASDE — Assessed Synthetic Data Exchange

ASDE is an academic web platform for uploading real-world tabular datasets,
validating them, profiling their statistical structure, generating synthetic
tabular data through an isolated ML environment, and evaluating utility and
privacy risk empirically, and managing access requests for sharing synthetic
datasets. Sprint 1 (Backend Foundation & Data Management) is complete. Sprint 2
Stage A adds the isolated ML/NLP environment and worker protocol; Stage B adds
SDV-based synthetic generation; Stage C adds worker-based Presidio PII detection
with reviewed Nepal-specific recognizers; Stage D adds bounded
statistical-utility, TSTR, membership-inference distinguishability and
distance-to-closest-record (DCR) evaluation. Sprint 3 Stage A adds the persisted
synthetic-dataset exchange request and owner/administrator decision workflow;
Stage B adds secure requester-only approved-request download delivery,
append-only exchange audit events, exchange/audit history APIs and persisted
evaluation-report retrieval.

The **Frontend Sprint 1 foundation** adds a React + TypeScript workspace in
`frontend/` covering authentication, protected routing, the black sidebar
application shell, an Overview backed by real account and health endpoints,
read-only account settings and honest placeholder pages for planned modules.
The **Frontend Sprint 2 workspace** adds real dataset management (list, upload,
detail/metadata/schema, re-validation and delete) and persisted profiling
reports with supported Recharts visualisations; Synthesis, Evaluation and
Exchange remain honest placeholder pages.

> Sprint 1 does **not** generate synthetic data and does **not** run privacy
> attacks. Stage B generates synthetic CSVs, but it does **not** claim they are
> anonymous. Stage C detects PII candidates for manual review; it is not an
> anonymisation guarantee. Stage D produces empirical aggregate metrics; its MIA
> and DCR results are baselines, not formal anonymity or non-membership proofs.
> Sprint 3 Stage B delivers approved synthetic CSVs only through authenticated,
> requester-only private streaming and records successful delivery/report access
> in an append-only audit trail; it does **not** use public media routes, signed
> URLs or download tokens, and audit events do not prove a client downloaded the
> complete file after streaming began.

## Current status

Backend Sprint 1, Sprint 2 Stages A–D and Sprint 3 Stages A–B are implemented and
verified, together with the frontend Sprint 1 foundation and the Sprint 2
dataset management and profiling workspace:

- Django 5.2 LTS + Django REST Framework backend.
- PostgreSQL persistence with Psycopg 3.
- Registration, token authentication, session-aware authentication and ownership rules.
- Private CSV upload with streaming validation.
- Dataset metadata storage and lifecycle status.
- Statistical profiling with Pandas/NumPy.
- Missing-value, duplicate-record and dataset-quality analysis.
- Worker-based PII detection using Presidio/spaCy in the isolated `.venv-ml`
  environment, with validated Nepal phone and context-gated PAN recognizers,
  bounded sampling and a documented regex/column-name fallback.
- OpenAPI schema and Swagger UI.
- Isolated Python 3.12 ML/NLP worker with pinned dependencies, a JSON
  request/response contract, timeouts, safe environment filtering and graceful
  unavailability handling.
- Synthetic generation with explicit Gaussian Copula and CTGAN selection,
  recorded seeds/configuration, checksum verification, bounded execution and
  private generated-file storage/download.
- Privacy and utility evaluation jobs comparing each synthetic dataset with its
  source using statistical utility, TSTR classification/regression, a
  membership-inference distinguishability baseline and DCR, with persisted
  status/results, ownership isolation and bounded worker execution.
- Persisted exchange requests for another user's synthetic dataset with
  pending/approved/rejected/cancelled lifecycle, requester/owner/admin access
  rules, justification, decision actor/timestamp, database constraints,
  transactional row locking and paginated/filterable API endpoints.
- Secure exchange delivery for approved requesters: authenticated requester-only
  streaming from private storage after eligibility re-check, chunked SHA-256 and
  size verification, safe attachment filenames, private/no-store headers and no
  storage-path or raw-data exposure.
- Append-only `ExchangeAuditEvent` history for request create/approve/reject/
  cancel and successful download/report access, with atomic lifecycle auditing,
  conservative metadata validation, `SET_NULL` historical retention and a
  read-only admin view.
- Read-only paginated exchange history and audit-event APIs with
  requester/owner/admin visibility, validated filters and OpenAPI schemas.
- Persisted evaluation-report retrieval for exchanges with deterministic
  completed-evaluation selection, optional explicit evaluation UUID, safe
  409/404 errors and no ML worker invocation.
- Backend automated tests: **379 passed** in the final local run (see
  [Running tests](#running-tests) for the exact verification output).
- Frontend foundation in `frontend/`: React 19 + TypeScript + Vite 8 + Tailwind
  CSS 4 + React Router 8 + TanStack Query + Axios + Zod + React Hook Form +
  Recharts, with design tokens, reusable primitives, responsive sidebar/sheet
  shell, auth UI, protected routes, session restore/logout and a typed API
  client.
- Frontend Sprint 2 dataset management and profiling workspace in `frontend/`:
  paginated dataset list, multipart CSV upload with client and backend
  validation issues, detail/delete, metadata and schema review, re-validation,
  persisted profiling report view (summary, quality findings, missing values,
  categorical top values, column statistics, sensitive-data candidates),
  Recharts bar charts built only from persisted report data, and synchronous
  run/re-profile.
- Frontend integration covers only real backend capabilities: registration,
  login, profile retrieval, logout, health, datasets and profiling. Synthesis,
  Evaluation and Exchange are honest placeholder routes in the frontend.
- Frontend automated tests: **98 passed** in 16 Vitest/RTL test files (see
  [Frontend tests](#frontend-tests)).
- Frontend documentation in `frontend/README.md` (setup, design tokens,
  auth/API behaviour, dataset/profiling behaviour, chart data limits,
  responsive/accessibility notes, tests and Sprint 3 readiness).
- Documentation for architecture, database design, API, Sprint 1 delivery,
  Sprint 2 Stages A–D and Sprint 3 Stages A–B exchange requests, delivery,
  audit and report retrieval.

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
- Worker-based Presidio detection merged with regex findings; only aggregate
  counts and safe engine/sampling metadata are returned and stored. Nepal phone
  formats are region-validated and nine-digit PAN detection is context-gated.
- Strict JSON-safe conversion for PostgreSQL `JSONField` (NaN, infinity, NaT,
  NumPy scalars, timestamps and other non-native values).
- Reports are immutable snapshots; re-profiling retains history, while the API
  returns the latest report.

### Synthetic data generation

- Explicit model choice: Gaussian Copula or CTGAN; no silent model fallback.
- Generation from a validated source dataset only.
- Recorded model configuration, effective seed, source/training row counts,
  warnings, engine versions and output checksum.
- Private generated-file storage under non-guessable names.
- Authenticated CSV download; no `/media/` route and no stored path in API data.
- Owner-only access by default; explicit administrators may review.
- Bounded input/output rows, columns, bytes, CTGAN epochs and batch size.
- Synchronous execution with a 600-second default generation timeout.
- A generated dataset is a Stage B artifact, **not** a proof of anonymity.
  Use Stage D evaluation to inspect empirical utility and privacy risk before
  publication.

### Privacy and utility evaluation

- Explicit evaluation request against one synthetic dataset and its source:
  optional target column and classification/regression task, optional seed;
  seeds are generated and recorded when omitted.
- Isolated-worker metrics: per-column statistical utility (numeric mean/std
  differences and similarity, categorical total variation/coverage),
  TSTR classification/regression, a documented membership-inference
  distinguishability baseline and DCR (synthetic-to-source nearest-neighbor
  distance with exact/near-duplicate rates).
- Persisted `EvaluationJob` status (`pending`, `running`, `completed`,
  `failed`), configuration, aggregate metrics, safe engine/warning metadata,
  lifecycle timestamps and safe failure code/message.
- Private temporary input copies with checksum verification before/after the
  worker run; raw rows and category labels are never returned, persisted or
  logged.
- Bounded input bytes, rows, TSTR/MIA/DCR sample sizes and timeout; caps and
  truncation are reported as warnings.
- Owner-scoped API with cross-user 404 hiding, administrator review access,
  dedicated status/results endpoints and a 409 response until results exist.
- Results are empirical evidence only: MIA is a single non-adaptive
  distinguishability classifier and DCR is an encoded, sampled nearest-neighbor
  measure. Neither is a formal anonymity or differential-privacy guarantee.

### Exchange requests, delivery, audit and reports (Sprint 3A–3B)

- Persisted `ExchangeRequest` with UUID identity, requester, target synthetic
  dataset, owner snapshot, status (`pending`, `approved`, `rejected`,
  `cancelled`), optional justification (maximum 2,000 characters), decision
  actor/timestamp and created/updated timestamps.
- Creation is limited to another user's eligible synthetic dataset: the target
  must exist, the source dataset must be `validated`, the synthetic dimensions
  must be non-empty and the private synthetic file must exist.
- Lifecycle API: create/list, retrieve, approve, reject and cancel under
  `/api/v1/exchange/requests/`; list results are paginated newest-first and
  support `status`, `synthetic_dataset` and `role` (`requester`/`owner`)
  filters.
- Visibility: a requester sees their own requests, a dataset owner sees
  requests for their synthetic datasets, and explicit administrators see all.
  Unrelated users receive **404** to hide existence.
- Actions: only the dataset owner or an explicit administrator may
  approve/reject; only the original requester may cancel. Completed decisions
  are immutable and return **409**.
- Integrity: database check constraints enforce valid statuses, requester
  different from owner and consistent decision metadata; a partial unique
  constraint allows at most one pending request per requester and synthetic
  dataset while allowing a new request after a terminal decision. Lifecycle
  transitions use atomic row locking (`select_for_update`) so concurrent
  decisions produce exactly one success.
- Clients cannot forge requester, owner, status, decision actor/timestamp or
  request IDs; those fields are server-controlled.
- Approved-request download: requester-only
  `GET /api/v1/exchange/requests/{id}/download/` streams the private synthetic
  CSV for `approved` requests only. The service re-checks requester ownership,
  status and dataset eligibility, verifies the stored SHA-256 checksum and file
  size while hashing in bounded chunks, rewinds and streams the same handle, and
  returns `text/csv` with a slugified safe attachment filename and
  `Cache-Control: private, no-store`. Owners and administrators keep their
  existing `/api/v1/synthetic/{id}/download/` access and receive 404 on the
  exchange download endpoint. Non-approved requests return **409**
  `exchange_not_approved`; missing/corrupt/unverifiable artifacts return **409**
  `exchange_download_unavailable`. No tokens, signed URLs or public `/media/`
  route are introduced.
- Append-only audit trail: `ExchangeAuditEvent` uses a UUID primary key, nullable
  `SET_NULL` actor/request/dataset references, stable `event_type` choices
  (`request_created`, `request_approved`, `request_rejected`,
  `request_cancelled`, `dataset_downloaded`, `evaluation_report_accessed`),
  validated JSON `metadata` and an indexed `created_at`. Model `save`/`delete`
  guards reject rewriting or deleting existing events, and Django admin is
  read-only. Create/approve/reject/cancel events are written inside the same
  transaction as the state change; audit failure rolls the lifecycle change
  back. Download and report access events are recorded only on success; audit
  failure aborts delivery/response with safe **500** `exchange_audit_failed`.
  Failed download/report attempts are not audited.
- Read-only history APIs: authenticated paginated
  `GET /api/v1/exchange/history/` (filters `status`, `synthetic_dataset`,
  `role`, `created_after`, `created_before`) and
  `GET /api/v1/exchange/audit-events/` (filters `event_type`,
  `exchange_request`, `synthetic_dataset`, `actor`, `created_after`,
  `created_before`). Visibility follows requester/owner/admin scoping; unrelated
  users receive empty lists and 404 on detail/actions. Audit events whose
  request was deleted remain visible only to administrators.
- Evaluation report retrieval: `GET
  /api/v1/exchange/requests/{id}/evaluation-report/` returns persisted aggregate
  evaluation metrics only and never invokes the ML worker. Requesters require an
  `approved` request; the dataset owner and explicit administrators retain
  their existing evaluation access. Unrelated users receive **404**.
  `?evaluation=<uuid>` explicitly selects a completed evaluation for the
  exchange's synthetic dataset; otherwise the latest completed evaluation is
  selected by `completed_at DESC NULLS LAST, created_at DESC, id DESC`. The
  response includes `selection` (`explicit` or `latest_completed`),
  `available_completed_evaluations` and the `exchange_request` UUID. Unavailable
  reports return **409** `exchange_report_unavailable` with nullable
  `evaluation_status`; an explicit evaluation belonging to another dataset
  returns **404** `exchange_report_not_found`.
- **Stage 3B boundary:** delivery is an authenticated streaming endpoint backed
  by existing private file storage; there are still no signed URLs, download
  tokens, request expiry, notifications, audit dashboards, frontend or deployment
  changes.

## Technology stack

| Layer | Technology |
|---|---|
| Core language | Python 3.15.2 in `.venv` |
| ML/NLP worker language | Python 3.12.10 in `.venv-ml` |
| Web framework | Django 5.2.20 LTS |
| API | Django REST Framework 3.18.3 |
| OpenAPI | drf-spectacular 0.30.0 |
| Database | PostgreSQL with Psycopg 3 (`psycopg[binary]`) |
| Core data processing | Pandas 3.1.2, NumPy 2.5.5, SciPy 1.18.1 |
| Worker ML stack | SDV 2.2.0, CTGAN 0.13.0, PyTorch 2.15.0, scikit-learn 1.10.0 |
| PII NLP | Microsoft Presidio 2.2.366 + spaCy 3.8.21 + phonenumbers 9.0.45 (isolated worker) |
| Default spaCy model | `en_core_web_sm` 3.8.0 (LG evaluated; not default) |
| Configuration | python-dotenv |
| Tests | pytest 9.2.0, pytest-django 4.14.0 |
| Frontend language | TypeScript 7.0 (`strict`, no `any`) |
| Frontend framework | React 19.3 + React Router 8.5 |
| Frontend build and styling | Vite 8.4 + Tailwind CSS 4.3 |
| Frontend UI | Radix UI primitives, shadcn/ui-style components, Lucide icons, Inter Variable |
| Frontend charts | Recharts 3.11 (profiling reports only, lazily loaded with the report route) |
| Frontend data and forms | TanStack Query 5.108, Axios 1.22, Zod 4.6, React Hook Form 7.93 |
| Frontend tests and lint | Vitest 5.1, Testing Library 16.3, jsdom 31.3, Oxlint 1.97 |

## Repository layout

```
.
â”œâ”€â”€ apps/
â”‚   â”œâ”€â”€ accounts/          # registration, login, profiles, roles
â”‚   â”œâ”€â”€ datasets/          # metadata, upload, validation, access
â”‚   â”‚   â””â”€â”€ services/      # ingestion, schema inference, CSV validation
â”‚   â”œâ”€â”€ evaluation/        # privacy/utility jobs, API, worker evaluation service
â”‚   â”œâ”€â”€ exchange/          # exchange requests, delivery, reports, audit, access rules
â”‚   â”œâ”€â”€ ml_worker/         # subprocess client, safe environment, error contract
â”‚   â”œâ”€â”€ profiling/         # report model, profiling engine, sensitive layer
â”‚   â””â”€â”€ synthesis/         # generated datasets, API, worker generation service
â”œâ”€â”€ config/                # Django settings, URLs, pagination, meta views
â”œâ”€â”€ docs/                  # architecture, database, API, Sprint 1/2 reports
â”œâ”€â”€ media/datasets/        # private uploaded files (ignored except .gitkeep)
â”œâ”€â”€ tests/                 # isolated pytest suites and fake worker
â”œâ”€â”€ workers/ml/            # standalone Python 3.12 JSON worker
â”œâ”€â”€ .venv-ml/              # ignored Python 3.12 worker environment
├── frontend/              # React + TypeScript workspace (Frontend Sprint 2)
│   ├── src/               # shell, design system, auth, features, tests
│   ├── public/            # ASDE favicon
│   ├── .env.example       # VITE_* template (no secrets)
│   └── README.md          # frontend setup, architecture, testing
â”œâ”€â”€ .env.example           # documented environment template (no secrets)
â”œâ”€â”€ .env                   # local secrets, ignored by Git
â”œâ”€â”€ manage.py
â”œâ”€â”€ pytest.ini
â”œâ”€â”€ requirements.txt
â”œâ”€â”€ requirements-ml.txt    # pinned worker dependencies
â””â”€â”€ requirements-optional.txt  # deprecated redirect; installs nothing
```

## Prerequisites

- Windows 10/11 with PowerShell (the project is developed and verified there).
- PostgreSQL 14+; this checkout was verified with **PostgreSQL 18**.
- Python 3.15.2 for the Django core `.venv` (the existing Sprint 1 environment).
- Python 3.12.10 for the isolated `.venv-ml` worker environment.
- A PostgreSQL role that can create databases if you want to run the test suite.
- Node.js 22.22+ (Node 24 or 26 recommended) and npm for the `frontend/`
  workspace; verified with Node.js 26.13.0.

### Python environment note

ASDE deliberately uses two environments:

| Environment | Python | Purpose |
|---|---|---|
| `.venv` | 3.15.2 | Django, DRF, Pandas 3, tests and the Sprint 1 API |
| `.venv-ml` | 3.12.10 | SDV/CTGAN, Presidio/spaCy/phonenumbers worker commands |

SDV 2.2.0 and Presidio 2.2.366 require Python `<3.15`, and SDV requires
`pandas<3`. They therefore cannot be installed into the existing core `.venv`.
Do not replace, upgrade or downgrade the Sprint 1 `.venv` to solve this.
Python 3.12 is installed alongside Python 3.15.

The worker environment is git-ignored. It must be created locally; never commit
it.

### Presidio note

Presidio is **not installed in the core `.venv`**. It lives only in `.venv-ml`.
Profiling sends one bounded batch of sampled values per run to the worker `pii`
command through a private JSON request file and receives aggregate entity counts
only. Raw values, matched spans and text never cross back, and are not logged,
stored or returned by the API.

By default, if the worker, Presidio, spaCy, `phonenumbers` or the configured
language model is unavailable, ASDE continues with the documented
regex/column-name fallback and records safe `pii_worker_status` metadata.
Setting `ASDE_PII_FALLBACK_TO_REGEX=False` makes that failure fail profiling
with a safe `profiling_failed` response instead. Setting
`ASDE_ENABLE_PRESIDIO=False` skips the worker entirely.

The default model is **`en_core_web_sm` 3.8.0**. `en_core_web_lg` 3.8.0 was also
evaluated on representative PII examples; it did not improve detection on that
set, used roughly three times the memory and took longer to initialise. The
model can be changed with `ASDE_PRESIDIO_SPACY_MODEL`, but the worker must have
that model installed. The model is English-only: Devanagari/Nepali-script values
and Nepal citizenship numbers are not detected by value; Nepal PAN detection is
context-gated. See [docs/sprint-2-stage-a.md](docs/sprint-2-stage-a.md) and
[docs/sprint-2-stage-c.md](docs/sprint-2-stage-c.md) for measurements and
limitations.

## Installation

Core environment (existing Sprint 1 environment):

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

### ML/NLP worker environment

Install Python 3.12.10 alongside Python 3.15 if it is not already present. This
checkout uses an isolated user-level install at
`%LOCALAPPDATA%\Programs\Python\Python312\python.exe`, with PATH left unchanged.

```powershell
# Confirm both interpreters are visible
py -0p

# Create the isolated worker environment; do not touch .venv
py -3.12 -m venv .venv-ml
.\.venv-ml\Scripts\python.exe -m pip install --upgrade pip
.\.venv-ml\Scripts\python.exe -m pip install -r requirements-ml.txt

# Selected default spaCy model (not distributed on PyPI)
.\.venv-ml\Scripts\python.exe -m pip install `
  https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl
```

Verify the worker and installed versions:

```powershell
.\.venv-ml\Scripts\python.exe -m workers.ml --help
.\.venv\Scripts\python.exe -m pytest tests/test_ml_worker.py -q
```

`requirements-optional.txt` is deprecated and installs nothing. It remains only
to redirect older instructions to `requirements-ml.txt`.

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
| `ASDE_MAX_DATASET_CELLS` | Maximum records Ã— columns (default 10,000,000). |
| `ASDE_SCHEMA_SAMPLE_ROWS` | Rows sampled for initial type inference. |
| `ASDE_PROFILE_TOP_VALUES` | Categorical top-N value frequencies. |
| `ASDE_SENSITIVE_VALUE_SAMPLE_SIZE` | Regex value sample per column (default 100). |
| `ASDE_ENABLE_PRESIDIO` | Opt in/out of worker-based Presidio PII detection (default `True`). |
| `ASDE_PRESIDIO_SPACY_MODEL` | Explicit spaCy model used by the worker (default `en_core_web_sm`). |
| `ASDE_PII_WORKER_TIMEOUT_SECONDS` | PII worker timeout per profiling run (default 120 seconds). |
| `ASDE_PII_WORKER_MAX_VALUES` | Total worker PII value cap per profiling run (default 2,000). |
| `ASDE_PII_WORKER_COLUMN_SAMPLE_SIZE` | Worker PII sample cap per column (default 20). |
| `ASDE_PII_WORKER_MAX_TEXT_LENGTH` | Maximum characters sent per PII value (default 1,000). |
| `ASDE_PII_FALLBACK_TO_REGEX` | Degrade to regex/column heuristics on worker failure (default `True`); `False` fails profiling safely. |
| `ASDE_ML_WORKER_PYTHON` | Path to the Python 3.12 `.venv-ml` interpreter. |
| `ASDE_ML_WORKER_TIMEOUT_SECONDS` | Per-command worker timeout for generic client calls (default 120 seconds). |
| `ASDE_ML_WORKER_MAX_REQUEST_BYTES` | JSON request size limit for the worker (default 10 MB). |
| `ASDE_ML_WORKER_MAX_RESPONSE_BYTES` | JSON response size limit for the worker (default 10 MB). |
| `ASDE_SYNTHESIS_TIMEOUT_SECONDS` | Synchronous generation timeout (default 600 seconds). |
| `ASDE_SYNTHESIS_MAX_ROWS` | Maximum generated rows (default 50,000). |
| `ASDE_SYNTHESIS_MAX_TRAINING_ROWS` | Deterministic training-row cap (default 10,000). |
| `ASDE_SYNTHESIS_MAX_INPUT_BYTES` | Maximum private source copy (default 25 MB). |
| `ASDE_SYNTHESIS_MAX_OUTPUT_BYTES` | Maximum generated CSV size (default 50 MB). |
| `ASDE_SYNTHESIS_CTGAN_DEFAULT_EPOCHS` / `ASDE_SYNTHESIS_CTGAN_MAX_EPOCHS` | CTGAN epoch bounds (default 100 / 300). |
| `ASDE_SYNTHESIS_CTGAN_DEFAULT_BATCH_SIZE` / `..._MIN_...` / `..._MAX_...` | CTGAN batch-size bounds (defaults 500 / 10 / 1000; multiples of 10). |
| `ASDE_SYNTHESIS_MIN_CTGAN_ROWS` | Minimum source rows for CTGAN (default 2). |
| `ASDE_EVALUATION_TIMEOUT_SECONDS` | Synchronous evaluation timeout (default 300 seconds). |
| `ASDE_EVALUATION_MAX_INPUT_BYTES` | Maximum private source/synthetic copy size (default 25 MB, hard worker cap 100 MB). |
| `ASDE_EVALUATION_MAX_ROWS` | Maximum rows read per dataset before truncation (default 50,000). |
| `ASDE_EVALUATION_TSTR_MAX_ROWS` | Deterministic TSTR row cap per dataset (default 10,000). |
| `ASDE_EVALUATION_MIA_MAX_ROWS` | Deterministic MIA sample cap per dataset (default 5,000). |
| `ASDE_EVALUATION_DCR_MAX_ROWS` | Deterministic DCR sample cap per dataset (default 1,000). |
| `ASDE_SENSITIVE_COLUMN_RULES_JSON` | Optional JSON override for column-name classification rules. |
| `DJANGO_SECURE_SSL_REDIRECT`, `DJANGO_SESSION_COOKIE_SECURE`, `DJANGO_CSRF_COOKIE_SECURE`, `DJANGO_SECURE_HSTS_*` | HTTPS hardening switches. |

## Database setup

The application expects PostgreSQL; SQLite is intentionally not the primary
database.

### Option A â€” use an existing PostgreSQL server

As a PostgreSQL superuser (for example `postgres`):

```sql
CREATE ROLE asde LOGIN PASSWORD 'replace-with-a-strong-password' CREATEDB;
CREATE DATABASE asde_dev OWNER asde;
```

Set `POSTGRES_PORT=5432`, `POSTGRES_DB=asde_dev`, `POSTGRES_USER=asde` and the
password in `.env`. The `CREATEDB` privilege lets pytest-django create an
isolated `test_asde_dev` database.

### Option B â€” project-local PostgreSQL cluster (verification setup)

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

## Frontend (Sprint 2 dataset management and profiling)

The `frontend/` workspace is a React + TypeScript + Vite application
integrated with the existing Django API. It does not replace or modify the
backend. Sprint 1 delivered authentication, the shell, design system and API
client; Sprint 2 adds dataset management and real persisted profiling reports.

### What is real vs placeholder

| Area | Status | Backing |
|---|---|---|
| Sign in / create account | Real | `POST /api/v1/accounts/login/`, `POST /api/v1/accounts/register/` |
| Session restore / sign out | Real | `GET /api/v1/accounts/me/`, `POST /api/v1/accounts/logout/` |
| Overview | Real | Signed-in profile plus live `GET /api/v1/health/` result and module availability |
| Datasets (`/datasets`, `/datasets/:datasetId`) | Real | `GET/POST /api/v1/datasets/`, `GET/DELETE /api/v1/datasets/{uuid}/`, `POST /api/v1/datasets/{uuid}/validate/`: list/upload/detail/delete, metadata/schema, validation issues and latest profiling summary |
| Profiling (`/profiling`, `/profiling/:datasetId`) | Real | `GET /api/v1/datasets/` status index plus `GET/POST /api/v1/datasets/{uuid}/profile/`: latest persisted report, quality/missing/column/sensitive-data views, Recharts charts from persisted data, synchronous run/re-profile |
| Settings | Real (read-only) | Profile fields from `GET /api/v1/accounts/me/`; the backend exposes no profile editing endpoint |
| Synthesis, Evaluation, Exchange | Honest placeholders | Planned-module pages with no fake tables, charts, numbers or controls yet |
| Protected routes, responsive shell, design system, API client, charts | Real | Shared `apiClient`, TanStack Query cache, lazy routes and accessible Recharts visualisations |

### Run locally with the dev proxy

Start the backend first (see [Migrations and first run](#migrations-and-first-run)),
then:

```powershell
Set-Location .\frontend
npm install
Copy-Item .env.example .env.local   # optional; defaults match local development
npm run dev
```

Vite serves the app at `http://localhost:5173` and proxies `/api` requests to
`http://127.0.0.1:8000` (`VITE_API_PROXY_TARGET`). The Vite dev proxy is used
because the backend currently has no CORS configuration. Do not commit
`.env.local`; only `.env.example` belongs in Git. Every `VITE_*` value is
exposed to browser code, so never place secrets in them.

| Variable | Default | Purpose |
|---|---|---|
| `VITE_API_BASE_URL` | `/api/v1` | Axios base URL; use an absolute URL only for production or direct API access |
| `VITE_API_PROXY_TARGET` | `http://127.0.0.1:8000` | Django origin used by the Vite dev proxy (development only) |
| `VITE_API_TIMEOUT_MS` | `15000` | Request timeout in milliseconds |
| `VITE_MAX_UPLOAD_SIZE_BYTES` | `26214400` (25 MB) | Client-side upload size guard mirroring the backend `ASDE_MAX_UPLOAD_SIZE_BYTES`; the backend remains authoritative |

The backend accepts only `.csv` files and paginates datasets newest first with
`page`/`page_size` (no search, filter or sort parameters). Uploads and profiling
runs are synchronous; the UI exposes loading, refetching, empty, error/retry,
403/404 and structured validation states without inventing metrics. Profiling
reports contain persisted numeric summary statistics, missing-value counts and
backend-capped categorical top values; the API returns no histogram bins or raw
samples, so no numeric histograms are drawn. Only the authentication token is
stored in `localStorage`; dataset and report data stay in the in-memory query
cache.

### Frontend scripts

Run inside `frontend/`:

| Command | Purpose |
|---|---|
| `npm run dev` | Start the Vite dev server with the `/api` proxy |
| `npm run typecheck` | TypeScript project check (`tsc -b`) |
| `npm run lint` | Oxlint React/TypeScript/oxc rules |
| `npm run test` | Vitest + React Testing Library suite (single run) |
| `npm run test:watch` | Vitest watch mode |
| `npm run build` | Typecheck and production build to `frontend/dist/` |
| `npm run preview` | Preview the production build locally |

### Auth and API behaviour

- Uses the existing DRF `TokenAuthentication`: `POST /accounts/login/` and
  `POST /accounts/register/` return `{ token, user }`; protected requests send
  `Authorization: Token <key>`.
- The token is stored in `localStorage` under `asde.auth.token` (the backend
  issues non-expiring tokens with no refresh flow). A saved token is verified
  with `GET /accounts/me/` on load: a 401 clears it silently, while a network
  or server failure keeps it and shows a notice on the sign-in screen.
- Signing out calls `POST /accounts/logout/` and always clears the local
  session even when the request fails.
- API errors are normalised into one `ApiError` shape (DRF `detail`, field
  errors, structured `{code, message, errors}` including CSV validation issues,
  cancellation, network and timeout failures).
- Protected dataset and profiling requests use the same `Authorization: Token`
  header. A `401` clears the token and query cache and shows the session-ended
  notice; `403` shows access denied; `404` shows not found (including
  out-of-range dataset pages with a return to page 1).
- Uploads send multipart `FormData` (`file` plus optional trimmed `name`/
  `description`) with a client-side size guard defaulting to 25 MB, disable the
  form while pending, show progress when available and abort the client request
  on cancel. Backend field errors map to form fields and structured CSV
  validation issues are listed with row/column details when provided.
- Dataset detail shows persisted metadata/schema, re-validation results and the
  latest profiling summary. Profiling runs synchronously via
  `POST /datasets/{uuid}/profile/` (validating first if needed), stores a new
  immutable report, and the profile workspace displays that latest report.
  Query keys and invalidation keep dataset lists/details, profiling summaries
  and reports in sync after upload, validation, deletion and profiling actions.
  There are no mock metrics, numeric histograms, report-history browser,
  polling or fake search/filter controls.
- Registration sends only documented fields (`username`, `email`, `password`,
  `password_confirm`, optional `first_name`/`last_name`) and never a role.
- See [`frontend/README.md`](frontend/README.md) for architecture, design
  tokens, the route map and detailed test coverage.

### Production limitation (CORS and routing)

The backend intentionally has no CORS configuration. `VITE_API_BASE_URL=/api/v1`
therefore expects the production web server to serve the built SPA and
reverse-proxy `/api` to Django on the same origin, with SPA history fallback to
`index.html` for deep links. If the SPA is hosted on a separate origin, set an
absolute `VITE_API_BASE_URL` **and** configure Django with explicit CORS
allow-listed origins; that backend configuration is not part of this sprint.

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
python -m pytest tests/test_ml_worker.py -q
python -m pytest tests/test_pii_detection.py -q
python -m pytest tests/test_synthesis.py -q
python -m pytest tests/test_evaluation.py -q
python -m pytest tests/test_exchange.py -q
python -m pytest tests/test_exchange_audit.py -q
python -m pytest tests/test_exchange_download.py -q
python -m pytest tests/test_exchange_report.py -q
python -m pytest tests/test_exchange_sprint3b_integration.py -q
```

The tests use PostgreSQL and create an isolated test database. The database role
therefore needs `CREATEDB` (the documented role creation grants it). Test media
files are written to temporary directories, not the repository.

`tests/test_ml_worker.py` uses a fake worker for failure, timeout and protocol
tests, and automatically checks the real `.venv-ml` worker when it is present.
`tests/test_pii_detection.py` covers worker-based profiling, tamper rejection,
failure fallbacks, API metadata and raw-value safety, plus real Presidio/Nepal
recognizer smoke tests when `.venv-ml` exists. The general profiling suites use a
deterministic fake PII worker so they stay fast and independent of Presidio.
`tests/test_synthesis.py` uses the same fake worker for generation failure modes
and runs real Gaussian Copula/CTGAN smoke tests when `.venv-ml` exists.
`tests/test_evaluation.py` covers deterministic service/API persistence,
validation, failure/timeout/cleanup modes, sensitive-data prevention, worker
payload validation and real `.venv-ml` statistical/TSTR/MIA/DCR smoke tests.
`tests/test_exchange.py` covers model/database constraints, creation
validation and eligibility, ownership/admin authorization and 404 hiding,
lifecycle transitions, forged-field rejection, list filtering/pagination,
error mapping, schema documentation and concurrent create/decision races.
`tests/test_exchange_download.py`, `tests/test_exchange_report.py`,
`tests/test_exchange_audit.py` and `tests/test_exchange_sprint3b_integration.py`
cover approved streaming delivery, checksum/size/filename/header integrity and
audit semantics, report authorization/selection/error mapping, append-only audit
retention and atomic failure rollback, history/audit visibility and filters,
sensitive-data exclusion, the complete API workflow and OpenAPI/API-root schema
documentation. The full suite skips the real-worker checks on machines without
`.venv-ml`.

Latest verified result (17 December 2026):

```text
379 passed in 671.80s (0:11:11) — 0 failed, 0 skipped
```

The exact timing and command results are recorded in
[docs/sprint-3-stage-b.md](docs/sprint-3-stage-b.md).

### Frontend tests

```powershell
Set-Location .\frontend
npm install
npm run test
```

The frontend suite uses Vitest, React Testing Library and jsdom. A mock Axios
adapter (`installMockApi` / `installAuthenticatedMockApi`) is installed on the
real `apiClient`, so tests exercise the actual interceptors, services, TanStack
Query hooks, providers and router. Coverage includes dataset list/upload/detail/
delete and error states, query invalidation, profiling index/report loading/
empty/error paths, missing/numeric/categorical rendering, chart data builders,
multipart/auth headers, nested active navigation and protected routes. Latest
verified result (18 December 2026):

```text
Test Files  16 passed (16)
Tests       98 passed (98)
```

Typecheck, lint and production build were also verified on the same date:

```powershell
npm run typecheck   # tsc -b, no errors
npm run lint        # oxlint, no warnings or errors
npm run build       # tsc -b && vite build, success (code-split lazy routes)
```

The backend was not modified by the frontend sprints; the 379-passed backend
result above remains the last recorded backend run.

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
- Keep the ML/NLP worker in its isolated `.venv-ml`; do not install worker
  packages into the core `.venv`.
- The worker receives a minimal whitelisted environment. Do not add Django
  secrets, database credentials or bearer tokens to that environment.
- Worker requests and responses use server-controlled temporary JSON files.
  Keep request/response size limits and timeouts enabled; never pass raw PII on
  the worker command line or log it. PII analysis sends only bounded sampled
  values (20 per column, 2,000 per run by default) and accepts aggregate counts
  only; malformed or tampered worker metadata is rejected and falls back safely.
- Synthetic generation runs only on a private temporary copy of a validated
  source. Keep `ASDE_SYNTHESIS_MAX_*`, CTGAN epoch/batch limits and the synthesis
  timeout aligned with available CPU, memory and request-worker capacity.
- Generated CSVs are private and only available through the authenticated
  download endpoint. Do not add a public media route.
- Evaluation runs on private temporary copies of the source and synthetic CSVs,
  verifies checksums before and after the worker call, and accepts only
  validated aggregate metrics, controlled warnings and safe numeric dotted
  engine versions (for example `1.10.0` or `3.12.10`).
  Keep `ASDE_EVALUATION_*` limits and timeout aligned with available memory/CPU.
- Exchange requests store workflow metadata only. Approved delivery must remain
  requester-only, re-check status/eligibility and checksum/size at download time,
  keep files private and never expose storage paths, tokens or signed URLs.
  Lifecycle updates must keep row locking and database constraints enabled.
- Exchange audit events are append-only through model/admin guards and the
  service layer; keep the API read-only, keep the validator restrictions in
  place, and do not persist raw data, paths, justification, credentials or
  session identifiers in `metadata`. Restrict direct database write/delete
  privileges in production if tamper-resistant retention is required.
- Evaluation report retrieval reads persisted evaluation rows only; it must
  never trigger a new worker run or expose rows/raw values. Keep its
  requester-approved/owner/admin access rules and deterministic selection order.
- A synthetic CSV is not automatically anonymous, and Stage D evaluation is not
  a formal anonymity proof. MIA is a single distinguishability baseline and DCR
  is an encoded, sampled nearest-neighbor measure; do not publish or describe a
  dataset as fully anonymous based on these metrics alone.
- Profiling is synchronous in Sprint 1. Put a production queue in front of it
  before accepting large concurrent workloads.
- Backend CORS is still intentionally not configured. The frontend uses the
  Vite dev proxy locally and expects a same-origin `/api` reverse proxy in
  production. If the SPA is hosted on a separate origin, add explicit
  allow-listed CORS origins (and trusted CSRF origins if session auth is used)
  before exposing the API.
- Frontend DRF tokens are stored in `localStorage`, so any XSS on the frontend
  origin can read the bearer token. Serve the app and API over HTTPS, avoid
  untrusted scripts and add suitable security headers.
- Upload validation is structural, not malware scanning. If untrusted users can
  upload files, scan files and isolate storage/workers appropriately.
- The sensitive-data layer is heuristic and sampled. It is **not** an
  anonymisation guarantee. Devanagari/Nepali-script values and Nepal citizenship
  numbers are not detected by value; nine-digit PAN detection requires PAN/tax
  context in the column name or value.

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
- ML/NLP worker timeout: 120 seconds per command by default.
- PII worker: 120-second timeout, 20 values per column and 2,000 values per
  profiling run by default; regex sampling remains 100 values per column.
- Worker JSON request/response limits: 10 MB each by default.
- Synthetic generation: synchronous, 600-second default timeout.
- Synthetic generation limits: 50,000 output rows, 10,000 training rows,
  25 MB private input copy, 50 MB output, maximum 200 columns.
- CTGAN defaults: 100 epochs, batch size 500; maximum 300 epochs, batch size
  1,000; batch size must be a multiple of 10.
- Training rows above the cap are sampled deterministically and reported in
  `generation_metadata` as `training_rows_capped`.
- Evaluation: synchronous, 300-second default timeout; 25 MB maximum private
  input copy per dataset; 50,000 rows read per dataset by default (truncated with
  warnings); deterministic TSTR/MIA/DCR sample caps of 10,000/5,000/1,000 rows
  per dataset; maximum 200 columns by default (hard worker cap 1,000).
- Evaluation truncation/sample caps are reported in job `metadata.warnings`;
  DCR near-duplicate counts use a fixed 0.05 scaled-distance threshold recorded
  in the result, and exact matches compare canonical raw row keys.
- Exchange request justification: optional, trimmed, maximum 2,000 characters;
  NUL and non-string values are rejected. At most one pending request exists per
  requester and synthetic dataset; after a terminal decision a new request may
  be submitted. Terminal decisions are immutable and record actor/timestamp
  (cancellation records the requester as actor). Deleting a dataset, synthetic
  dataset, requester or owner cascades to requests; deleting a decision actor
  sets `decided_by` to null while retaining the terminal status and timestamp.
- Exchange download streams the private CSV in 1 MiB chunks after the full
  SHA-256 checksum and stored file size match; it does not buffer the full file
  in memory. A missing/corrupt/unverifiable artifact returns 409
  `exchange_download_unavailable`; non-approved requester access returns 409
  `exchange_not_approved`. Successful delivery initiation writes one
  `dataset_downloaded` event with safe metadata (`file_size`,
  `checksum_verified`). Because HTTP streaming cannot confirm complete client
  receipt, the audit event proves authorized delivery started, not full transfer.
- Exchange audit event metadata validation: JSON object only; maximum nesting
  depth 4, at most 50 items per object/array, strings at most 500 characters, and
  forbidden keys/values are rejected (for example paths, raw content, tokens,
  passwords, cookies, sessions, justification, email/phone/address and raw
  rows). Delete/update of an existing audit event is refused; `SET_NULL` foreign
  keys preserve events when users, requests or synthetic datasets are deleted.
  Audit read/write failures return safe 500 `exchange_audit_failed` with no
  internal details.
- Exchange evaluation-report selection: optional `evaluation` UUID must belong
  to the exchange's synthetic dataset and be `completed`; otherwise the latest
  completed evaluation by `completed_at DESC NULLS LAST`, `created_at DESC`,
  `id DESC` is returned. No completed evaluation returns 409
  `exchange_report_unavailable` with `evaluation_status` set to the latest
  evaluation status or `null` when none exists. The response includes
  `selection` and `available_completed_evaluations`; access is not audited for
  failed attempts.
- Exchange history and audit-event lists are read-only, paginated (default 20,
  maximum 100) and newest first. Audit metadata and timestamps are retained for
  administrators even if the underlying request/dataset/user was deleted.
- Worker commands: `capabilities`, `evaluate`, `generate` and `pii` (worker
  version `0.4.0`, protocol version 1).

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
- [Sprint 2 Stage A — worker foundation](docs/sprint-2-stage-a.md)
- [Sprint 2 Stage B — synthetic generation](docs/sprint-2-stage-b.md)
- [Sprint 2 Stage C — worker-based PII detection](docs/sprint-2-stage-c.md)
- [Sprint 2 Stage D — privacy and utility evaluation](docs/sprint-2-stage-d.md)
- [Sprint 3 Stage A — exchange request workflow](docs/sprint-3-stage-a.md)
- [Sprint 3 Stage B — secure delivery, audit and report retrieval](docs/sprint-3-stage-b.md)
- [Adult Census benchmark instructions](docs/benchmark-dataset.md)
- [Frontend guide](frontend/README.md)

## Known limitations

- Sprint 3B provides authenticated streaming delivery, append-only audit events,
  history/audit APIs and persisted evaluation-report retrieval. It deliberately
  does not add signed URLs, download tokens, request expiry, notifications, bulk
  actions, an audit dashboard UI, frontend or deployment changes. Approval does
  not change synthetic-dataset list visibility outside exchange endpoints, and
  owners/admins keep using the existing synthetic download endpoint.
- Delivery audit records capture successful delivery initiation only; an HTTP
  server cannot verify that a client received every byte after streaming starts.
  Audit events are append-only at the application/model/admin layer, not a
  tamper-evident hash chain or WORM storage; a database superuser could still
  alter rows.
- Failed/unauthenticated/non-approved download and report attempts are not
  audited (they return safe errors/404 without writing events). There is no
  download byte-range/resume support, background delivery job, rate limiting on
  download/report endpoints or signed-URL delegation.
- Report retrieval returns persisted completed evaluations only; it does not
  trigger an evaluation run. If multiple evaluations exist, clients should pass
  `?evaluation=<uuid>` for a specific report; otherwise deterministic
  latest-completed selection is used. Report access auditing records only safe
  identifiers/selection/status, not metrics or raw values.
- Exchange requests and audit events record the owner at creation as a snapshot.
  Dataset/synthetic uploads remain owner-scoped; there is no ownership-transfer
  API. Audit events survive request/dataset/actor deletion as nullable history
  and are visible to administrators only once their request is deleted.
- Evaluation is empirical and bounded, not a formal privacy guarantee. MIA is a
  single non-adaptive logistic-regression distinguishability baseline (source
  rows vs synthetic rows) and does not model adaptive attackers, shadow models
  or differential privacy. DCR is a sampled nearest-neighbor distance in a
  deterministic scaled numeric/one-hot encoded feature space and depends on
  encoding, rows and caps; it is not a non-membership or reidentification proof.
  Statistical utility compares aggregate marginals, not semantic equivalence or
  full joint distributions. TSTR uses simple baseline models, one target column
  and a deterministic split.
- Evaluation is synchronous and bounded; large inputs are truncated/subsampled
  with warnings and there is no queue, progress streaming, cancellation or
  background worker. Evaluation is available for classification/regression
  targets configured on the source schema; datasets with insufficient rows or
  classes return `unavailable` TSTR/MIA/DCR statuses.
- Synthetic generation is synchronous and bounded. Large datasets/CTGAN runs
  can time out; there is no queue, progress reporting or cancellation.
- Synthetic rows are not automatically anonymous. High-cardinality text,
  identifier-like columns and rare categories can be reproduced; use Stage D
  results as one input to manual review, not as an anonymity certificate.
- The ML/NLP worker exposes `capabilities`, `evaluate`, `generate` and `pii`.
  Profiling uses the worker for Presidio PII detection; if it fails and fallback
  is enabled, regex/column-name heuristics still run with safe metadata. With
  `ASDE_PII_FALLBACK_TO_REGEX=False`, worker failure fails profiling safely.
- Profiling is synchronous; no Celery/queue implementation yet.
- The frontend covers Sprint 1 authentication/shell/settings plus Sprint 2
  dataset management and profiling. Synthesis, Evaluation and Exchange remain
  honest placeholder pages with no frontend API integration yet. There is no
  profile editing, password change, password reset or email-verification UI
  because the backend exposes no endpoints for those flows.
- Frontend profiling is synchronous and displays only the latest persisted
  report; there is no report-history browser, polling/progress stream or
  cancellation for the profile POST, and every successful re-profile stores a
  new immutable backend report. Numeric columns are shown as summary statistics
  only because the profiling API returns no histogram bins or raw samples;
  categorical charts use backend-capped persisted top values, not complete
  frequency tables. Redacted columns are excluded from charts with a notice.
- Dataset uploads are single-request multipart uploads guarded client-side to
  25 MB by default (`VITE_MAX_UPLOAD_SIZE_BYTES`, mirroring the authoritative
  backend limit). Invalid CSV uploads return structured validation issues;
  uploads and profiling run synchronously on the backend, so aborting a client
  upload does not cancel server work already in progress.
- The datasets API supports only `page`/`page_size` pagination; the frontend
  intentionally has no fake search, filtering, sorting, rename, download/export
  or raw-row preview controls because the backend exposes no such endpoints or
  response fields.
- Backend CORS remains unconfigured. Local development uses the Vite `/api`
  proxy; production requires either a same-origin reverse proxy or explicit
  backend CORS allow-listing, plus SPA history fallback to `index.html`.
- Frontend DRF tokens live in `localStorage` and never expire (the backend has
  no refresh flow); the app must be served over HTTPS and protected from XSS.
- Presidio is not installed in the core `.venv`. Regex fallback detects emails,
  phones, SSNs, UK NI numbers and US passport-like values plus column-name
  heuristics; free-text names require the isolated Presidio/spaCy worker.
- PII detection is sampled and bounded (20 values per column, 2,000 per run by
  default), so coverage is incomplete and rare or obfuscated values can be
  missed. The default worker NLP model (`en_core_web_sm`) is English-only:
  Devanagari/Nepali-script values and Nepal citizenship numbers are not detected
  by value. Nepal phone detection is region-validated with `phonenumbers`, and
  nine-digit PAN detection is context-gated with no checksum validation.
- `ORGANIZATION` detections are reported but do not by themselves trigger column
  redaction; column-name classifications can still redact a column.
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
| PII worker warning in logs | The worker, Presidio, `phonenumbers` or its spaCy model is unavailable; regex/column-name fallback is active unless `ASDE_PII_FALLBACK_TO_REGEX=False`. Check `pii_worker_status` and `pii_worker_error_code` in the report. |
| `ML/NLP worker environment is not available` | Check `ASDE_ML_WORKER_PYTHON`; create `.venv-ml` and install `requirements-ml.txt`. |
| Worker reports missing spaCy model | Install the selected `en_core_web_sm-3.8.0` wheel into `.venv-ml`, or change `ASDE_PRESIDIO_SPACY_MODEL` to an installed model. |
| PII profiling failed with fallback disabled | Either restore the `.venv-ml` PII worker/model or set `ASDE_PII_FALLBACK_TO_REGEX=True`; the safe `profile_error` explains the cause. |
| PII worker timeout | Raise `ASDE_PII_WORKER_TIMEOUT_SECONDS` only after checking the sampled workload; NLP model loading is slower than ordinary profiling. |
| Synthesis timeout | Raise `ASDE_SYNTHESIS_TIMEOUT_SECONDS` only after checking rows, training cap, epochs and machine capacity. A 504 means no synthetic row was stored and partial temporary output was removed. |
| CTGAN request rejected | Use `batch_size` between 10 and 1,000, a multiple of 10, `epochs` between 1 and the configured maximum, and at least two source records. |
| Synthesis returns 409 | The source must be validated and its stored checksum must match the private copy. Re-validate or re-upload a damaged dataset. |
| Evaluation returns 409 `evaluation_not_completed` | Results are only available after `status` is `completed`; poll the evaluation status endpoint. Other 409s indicate the source/synthetic dataset is unvalidated, unreadable, oversized or failed its integrity check. |
| Evaluation timeout | Raise `ASDE_EVALUATION_TIMEOUT_SECONDS` only after checking row caps, columns and machine capacity. A 504 records a failed job and removes temporary copies. |
| Evaluation TSTR/MIA/DCR `unavailable` | The dataset is too small or lacks at least two target classes/non-null rows; inspect the safe `reason` field. Other metrics may still be `completed`. |
| Swagger UI assets do not load | Swagger UI loads its JavaScript from a CDN; ensure browser network access. |
| Static/admin styles missing | Run `python manage.py collectstatic` for a production static host. |
| Frontend proxy error / `ECONNREFUSED` | Start the Django server at `http://127.0.0.1:8000` or set `VITE_API_PROXY_TARGET` in `frontend/.env.local`. |
| Frontend shows "Unable to reach the ASDE server" | Confirm the backend is running and the frontend is served with the `/api` proxy (`npm run dev` locally, or a same-origin reverse proxy in production). |
| CORS error in a separately hosted frontend | Serve the SPA and API from the same origin or add explicit backend CORS allow-listed origins. |

## Project identity

**ASDE - Assessed Synthetic Data Exchange**
**Current milestone: Sprint 1 complete; Sprint 2 Stages A–D implemented; Sprint 3 Stages A–B exchange request, secure delivery, audit and report retrieval implemented; Frontend Sprint 1 foundation and Sprint 2 dataset management and profiling implemented**

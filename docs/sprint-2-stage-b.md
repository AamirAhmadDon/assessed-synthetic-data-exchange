# Sprint 2 Stage B — Synthetic Data Generation

## 1. Scope

Stage B adds synthetic tabular generation to ASDE through the isolated Python
3.12 ML worker. It supports two explicit SDV models:

| API value | Model | Intended use |
|---|---|---|
| `gaussian_copula` | `sdv.single_table.GaussianCopulaSynthesizer` | Fast baseline for mixed tabular data. |
| `ctgan` | `sdv.single_table.CTGANSynthesizer` | Slower neural model for complex conditional structure. |

Stage B deliberately does **not** implement privacy/utility evaluation (Stage D),
asynchronous job queues, Celery, Docker, or comparative model selection. A
generated dataset is an artifact for later evaluation, not a claim of anonymity.
Worker-based PII detection is a separate Stage C integration documented in
[sprint-2-stage-c.md](sprint-2-stage-c.md).

## 2. Architecture

```mermaid
sequenceDiagram
    actor U as Authenticated owner
    participant API as Synthesis API
    participant S as Generation service
    participant FS as Private file storage
    participant DB as PostgreSQL
    participant W as Python 3.12 worker (SDV)

    U->>API: POST /datasets/{id}/synthetic/
    API->>API: Validate model, rows, seed and config
    API->>S: generate_synthetic_dataset(dataset, ...)
    S->>DB: Require status=validated
    S->>FS: Open source CSV read-only
    S->>S: Copy to private workspace + SHA-256
    S->>S: Compare stored checksum
    S->>W: --request request.json (paths and limits only)
    W->>W: Read private CSV
    W->>W: Detect metadata, train selected model, sample rows
    W->>W: Write generated CSV in workspace
    W->>W: Validate columns, rows, size, NUL bytes
    W-->>S: response.json (safe aggregate metadata only)
    S->>S: Hash private source again
    S->>S: Re-validate generated CSV in the core environment
    S->>FS: Store generated CSV under synthetic/YYYY/MM/
    S->>DB: Insert SyntheticDataset row
    S->>S: Remove temporary workspace
    API-->>U: 201 generated metadata
```

Boundaries:

- Dataset values never enter process arguments, logs or API errors.
- The worker receives a **private copy**, never the stored source file.
- Only CSV and JSON cross the Python 3.15 / Python 3.12 boundary. DataFrames,
  pickles and model objects do not.
- The core environment re-validates generated output with its own code; worker
  output is never trusted blindly.
- The worker returns column names, SDV `sdtype` strings, counts, warning codes
  and package versions. It does not return SDV's full metadata because that
  document can contain real category values.

## 3. Data model

`SyntheticDataset` is stored separately from `Dataset`. It does not reuse the
upload lifecycle because a generated artifact has different provenance and
deletion semantics.

| Field | Purpose |
|---|---|
| `id` | UUID public identifier. |
| `source_dataset` | Required FK; generated outputs cascade with their source. |
| `name` | Display name chosen by the requester. |
| `model_type` | `gaussian_copula` or `ctgan`. |
| `random_seed` | Effective seed, including a server-generated seed. |
| `generation_config` | Effective model options and limits. |
| `generation_metadata` | Safe aggregate worker metadata, checksums, warnings. |
| `schema` | Source schema retained for consumers. |
| `row_count`, `column_count` | Generated dimensions. |
| `file` | Private generated CSV. |
| `file_size`, `checksum_sha256` | Integrity metadata. |
| `duration_ms` | End-to-end service duration. |
| `created_at` | Ordering. |

Access follows the source dataset: the owner, or an explicit administrator
(`is_staff` or ASDE `admin` role). Cross-user requests return 404. Deleting a
source dataset cascades to generated rows, and a `post_delete` signal schedules
file removal after the database transaction commits.

## 4. API

All endpoints require authentication.

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/v1/datasets/{dataset_id}/synthetic/` | List outputs for a source. |
| `POST` | `/api/v1/datasets/{dataset_id}/synthetic/` | Generate one output. |
| `GET` | `/api/v1/synthetic/{id}/` | Retrieve metadata. |
| `DELETE` | `/api/v1/synthetic/{id}/` | Delete the row and stored file. |
| `GET` | `/api/v1/synthetic/{id}/download/` | Authenticated CSV download. |

Generation request:

```json
{
  "model_type": "gaussian_copula",
  "row_count": 500,
  "random_seed": 123456,
  "name": "Nepal survey synthetic sample"
}
```

CTGAN request:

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

Rules:

- The source must already be `validated`; otherwise the API returns 409.
- `random_seed` is optional. If omitted, the server generates one and records it.
- Gaussian Copula rejects a non-empty `config`.
- CTGAN accepts only `epochs` and `batch_size`; unknown keys are rejected.
- `batch_size` must be between 10 and 1,000 and a multiple of 10.
- The generated CSV has exactly the source column names, order and requested
  row count.

Error contract:

| Status | Code | Meaning |
|---:|---|---|
| 400 | `synthesis_invalid_request` | Invalid model, row count, seed or config. |
| 404 | — | Source/output not found or not visible. |
| 409 | `synthesis_conflict` | Source not validated, unreadable, oversized or failed integrity. |
| 500 | `synthesis_failed` | Safe internal generation/storage failure. |
| 503 | `synthesis_worker_unavailable` | Worker interpreter or environment missing. |
| 504 | `synthesis_timeout` | Worker exceeded the synthesis timeout. |

Bodies use `{"code": "...", "message": "..."}`. Worker paths, tracebacks and
source values are not included. Serializer field errors keep the standard DRF
shape.

The generated CSV is never served through `MEDIA_URL`. The download endpoint
uses authenticated file streaming and a safe attachment filename.

## 5. Safeguards

Stage B implements the approved safeguards explicitly:

1. **Idempotent cleanup after database failure.** The generated file is saved
   under a server-generated storage name before the row is inserted. If the row
   insert fails, cleanup checks whether the row exists; it deletes the candidate
   file only when no row was committed. The `post_delete` signal covers ordinary
   deletions.
2. **Source integrity before and after generation.** The source is copied into
   a private workspace while its SHA-256 is computed. The stored checksum is
   compared before the worker runs, and the private copy is hashed again after
   the worker returns. The worker never receives the stored source path.
3. **Timeout and partial-output cleanup.** Every generation call passes
   `ASDE_SYNTHESIS_TIMEOUT_SECONDS` to the subprocess client, including CTGAN.
   A timed-out process is killed by the client; the service's
   `TemporaryDirectory` removes partial output on success, error, timeout and
   worker failure. The worker also deletes a failed output file before returning.
4. **Bounded execution.** Input bytes, output bytes, rows, columns, training
   rows, epochs and batch size are capped. CTGAN needs at least two training
   rows; a one-row source returns 409.
5. **PII-safe responses and logs.** No dataset values are sent to the worker as
   arguments or returned in generation metadata. Errors expose only stable
   codes and safe messages; exception messages from pandas/SDV are not copied
   into API responses or logs. Warnings are restricted to controlled prefixes;
   unexpected metadata fields from a worker are ignored.

The service also verifies the generated CSV independently: exact header, exact
row count, consistent field counts, valid UTF-8, no NUL bytes, non-empty output
and configured size limit.

## 6. Defaults and configuration

| Setting | Default |
|---|---:|
| `ASDE_SYNTHESIS_TIMEOUT_SECONDS` | 600 seconds |
| `ASDE_SYNTHESIS_MAX_ROWS` | 50,000 |
| `ASDE_SYNTHESIS_MAX_TRAINING_ROWS` | 10,000 |
| `ASDE_SYNTHESIS_MAX_INPUT_BYTES` | 25 MB |
| `ASDE_SYNTHESIS_MAX_OUTPUT_BYTES` | 50 MB |
| `ASDE_SYNTHESIS_CTGAN_DEFAULT_EPOCHS` | 100 |
| `ASDE_SYNTHESIS_CTGAN_MAX_EPOCHS` | 300 |
| `ASDE_SYNTHESIS_CTGAN_DEFAULT_BATCH_SIZE` | 500 |
| `ASDE_SYNTHESIS_CTGAN_MIN_BATCH_SIZE` | 10 |
| `ASDE_SYNTHESIS_CTGAN_MAX_BATCH_SIZE` | 1,000 |
| `ASDE_SYNTHESIS_MIN_CTGAN_ROWS` | 2 |

The training-row cap is intentional. Synchronous CTGAN on a full 250,000-row
dataset is not realistic in a request/response API. When the cap applies, the
worker records `training_rows_capped`, `training_row_count` and
`source_row_count`; the result is transparent rather than silent.

## 7. Reproducibility

The effective seed is always recorded. Before training, the worker seeds
Python's `random`, NumPy and PyTorch. SDV 2.2.0 does not expose a universal
`random_state` constructor argument for both synthesizers, so reproducibility
is best-effort:

- repeated runs with the same seed, package versions, platform and input should
  produce the same output;
- upgrading SDV, CTGAN, PyTorch, NumPy or pandas can change results;
- CTGAN training is sensitive to library and hardware details.

The generated file and its checksum are recorded so a later Stage D evaluation
can identify exactly which artifact was assessed.

## 8. Privacy limitations

**Synthetic rows are not automatically anonymous.** Stage B does not run
distance-to-closest-record, membership inference or attribute inference tests;
those belong to Stage D.

Known limitations:

- SDV can reproduce real high-cardinality text, identifier-like columns or rare
  categories. The worker flags `high_cardinality_text` when a non-null column has
  more than 20 unique values and more than 50% uniqueness, but the warning is
  heuristic.
- Low-cardinality categories can be copied exactly, which may be expected for
  schema fidelity but can still disclose a sensitive category.
- Gaussian Copula preserves marginal distributions and pairwise dependence, not
  all complex relationships.
- CTGAN can produce implausible numeric values and is much slower. It also has
  a significant cold-start cost in this environment.
- All-null columns are preserved as null in the output and flagged with
  `all_null_column`; constant columns are flagged with `constant_column`.
- SDV metadata is not exposed. Only per-column `sdtype` values cross the worker
  boundary.
- The system does not claim that a synthetic dataset is safe to publish. Manual
  review and Stage D evaluation are required.

These limitations apply to any source geography. Nepal-specific PII concerns
(names, addresses, citizenship numbers, PAN, local phone formats) are **not**
solved by generation and are not assessed in Stage B. Stage C adds worker-based
sensitive-value detection, including validated Nepal phone formats and
context-gated PAN detection (see
[sprint-2-stage-c.md](sprint-2-stage-c.md)); Stage D will address empirical
privacy risk. Column names and values can still be memorised by a synthesizer
regardless of country.

## 9. Verification

Stage B tests cover:

- Gaussian Copula and CTGAN success through the fake worker;
- real Gaussian Copula and real CTGAN execution through `.venv-ml`;
- exact columns, row counts, checksums and stored files;
- source checksum mismatch, missing source file and input-size limit;
- tampered private copy detection;
- invalid model/config/row count;
- worker command error, crash, protocol error, timeout and unavailability;
- wrong columns, wrong rows, malformed/NUL/invalid-UTF-8 output, missing output,
  oversized output and metadata mismatch;
- temporary-directory cleanup after success and failure;
- database-persistence failure cleanup;
- API authentication, ownership, administrator access, create/list/retrieve/
  download/delete, error statuses and OpenAPI paths;
- source values absent from metadata, logs and API errors.

Run:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_synthesis.py -q
.\.venv\Scripts\python.exe -m pytest tests/test_ml_worker.py -q
```

Real SDV tests are skipped automatically when `.venv-ml` is absent.

## 10. Known Stage B limitations

- Generation is synchronous. A 600-second timeout protects the API but ties up a
  request worker; a queue is future work.
- There is no cancel endpoint, progress reporting or job status.
- The generated CSV is stored and downloadable, but no dataset preview or
  re-profiling path is added yet.
- Model configuration is intentionally small; no per-column sdtype overrides,
  primary/foreign keys or multi-table synthesis.
- The worker uses the source schema as-is. It does not infer or enforce
  per-column privacy constraints.
- No Stage D privacy/utility metrics exist yet, so the UI/API must not label an
  output as "safe" or "anonymous".

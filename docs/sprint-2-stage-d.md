# Sprint 2 Stage D — Privacy and Utility Evaluation

## 1. Scope

Stage D compares one generated `SyntheticDataset` with its source `Dataset`
using bounded evaluation in the isolated Python 3.12 worker (`.venv-ml`). The
Django core environment stays free of scikit-learn and other ML dependencies.

Delivered behaviour:

- New `apps.evaluation` Django app with persisted `EvaluationJob` records,
  ownership derived from the source dataset, admin review access and
  cross-user 404 hiding.
- Synchronous, bounded evaluation service that validates configuration before
  creating a job, copies both CSVs into a private temporary workspace, verifies
  checksums before and after the worker call, invokes the worker once, strictly
  validates aggregate results and persists completion or safe failure metadata.
- New worker command `evaluate` (worker version bumped `0.3.0` → `0.4.0`) with
  statistical utility, TSTR classification/regression, a membership-inference
  distinguishability baseline and distance-to-closest-record (DCR) metrics.
- Authenticated API endpoints for creating/listing evaluations for a synthetic
  dataset, listing the current user's evaluations, retrieving status and
  retrieving results; OpenAPI schema updated with the `evaluation` tag.
- Bounded bytes, rows, columns, TSTR/MIA/DCR sample sizes and timeout;
  truncation/caps are reported as controlled warnings.
- Raw source/synthetic rows, category labels, worker stderr, free-text errors
  and internal paths are never returned, persisted in metrics or logged.
- Comprehensive deterministic fake-worker tests plus real `.venv-ml` smoke
  tests.

Explicitly **not** added: formal differential privacy, an adaptive or
shadow-model membership-inference framework, attribute inference, dataset
exchange workflows, background queues, Celery, Docker, or any ML dependency in
the core `.venv`. No deployment is implied by this report; all results below are
from local verification.

## 2. Architecture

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

The worker receives only server-controlled temporary file paths, the source
column/schema list, validated configuration and limits. Dataset values never
appear on the command line or in the worker request JSON. Temporary request,
response and input files are removed by `MLWorkerClient` and the service on
every outcome.

## 3. Data model, lifecycle and ownership

`EvaluationJob` stores:

- UUID primary key; `owner` copied from the source dataset owner at creation;
  `source_dataset` and `synthetic_dataset` foreign keys (both cascade on
  delete);
- `status` (`pending`, `running`, `completed`, `failed`; `pending` is reserved
  for a future queue);
- `configuration` (effective target column, task type, seed and bounded
  limits);
- `metrics` (validated aggregate results and static limitations for completed
  jobs; empty otherwise);
- `metadata` (safe worker/engine versions, warnings and private input
  checksums/sizes);
- `failure_code` / `failure_message` (stable safe values for failed jobs);
- `started_at`, `completed_at`, `duration_ms`, `created_at`, `updated_at`.

Indexes cover owner+created, synthetic+created and source+created listing
paths; a check constraint keeps `duration_ms >= 0`. See
[database-design.md §3.6 and §4.7](database-design.md) for the full schema and
JSON document shapes.

### Lifecycle

```text
request validation (before row creation)
  |-- invalid target/task/seed/schema --> 400, no job row created
  |
  +--> EvaluationJob created as running
         |-- worker metrics validated and persisted --> completed
         |-- runtime conflict / worker failure / timeout /
         |   protocol error / invalid metrics ----------> failed
         +-- pending is reserved for a future asynchronous queue
```

Evaluation is synchronous in Stage D. Source-status/relationship/schema checks
and configuration validation run before creating the row. Once the row exists,
runtime conflicts (unreadable, empty or oversized input copy; checksum
mismatch), worker unavailable/timeout/failure, protocol errors and invalid
worker metrics mark the job `failed` with a safe `failure_code` and
`failure_message`. Failed jobs remain visible through the status/list endpoints,
but the results endpoint returns 409 `evaluation_not_completed`. Deleting the
source dataset, synthetic dataset or owner cascades to evaluation jobs.
Evaluation jobs are append-only; each request creates a new record. No
evaluation input copies are stored in Django file storage or the database.

Ownership is enforced by queryset scoping: non-admin users only see jobs with
`owner = request.user`; staff users and ASDE `admin` role users see all jobs.
Creating an evaluation requires visibility of the synthetic dataset (and hence
its source). Cross-user access returns 404, not 403.

## 4. API

Base path `/api/v1/`; all endpoints require authentication. Full schemas and
additional examples are in [api-documentation.md §7](api-documentation.md).

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/synthetic/{synthetic_id}/evaluations/` | List evaluations for one visible synthetic dataset (newest first, unpaginated array). |
| `POST` | `/synthetic/{synthetic_id}/evaluations/` | Create and synchronously run an evaluation. |
| `GET` | `/evaluations/` | Paginated list of visible evaluations (current user's, or all for admins). |
| `GET` | `/evaluations/{id}/` | Retrieve status, configuration, metadata, failure info and `results_url`. |
| `GET` | `/evaluations/{id}/results/` | Retrieve aggregate metrics for a completed job; 409 `evaluation_not_completed` otherwise. |

### Create request and response examples

Request body — all fields are optional:

```json
{
  "target_column": "income",
  "task_type": "classification",
  "random_seed": 123456
}
```

Validation rules:

- `target_column` must exist in the source schema (trimmed); unknown columns
  are rejected with `evaluation_invalid_request` (400).
- `task_type` is `classification` or `regression`. It defaults to
  `classification` when a target is supplied. Specifying `task_type` without a
  target is rejected. `regression` requires an `integer`/`float` target in the
  source schema.
- `random_seed` is an integer `0..4294967295`; if omitted, a random seed is
  generated and stored in `configuration`.
- Request validation errors occur before a job row is created.

`POST /api/v1/synthetic/{synthetic_id}/evaluations/` response **201** (illustrative
values; actual metrics are on the results endpoint):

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

`GET /api/v1/evaluations/{id}/` returns the same job object shape (200), or 404
for missing/cross-user jobs. `GET /api/v1/evaluations/` returns a paginated
object with `count`, `next`, `previous` and a `results` array of job objects.
`GET /api/v1/synthetic/{synthetic_id}/evaluations/` returns a JSON array of job
objects for that synthetic dataset.

### Results response example

`GET /api/v1/evaluations/{id}/results/` response **200** for a completed job:

```json
{
  "id": "9b2f4c1e-2c4a-4f77-9d0e-4a5b6c7d8e9f",
  "source_dataset": "3f54f7c8-2f7a-4a4d-9d1a-3b7b3f9a1c22",
  "synthetic_dataset": "c0e6d5b8-7a53-4e60-8f8d-1a2b3c4d5e6f",
  "status": "completed",
  "configuration": {"target_column": "income", "task_type": "classification", "random_seed": 123456, "limits": {"max_input_bytes": 26214400, "max_rows": 50000, "max_columns": 200, "tstr_max_rows": 10000, "mia_max_rows": 5000, "dcr_max_rows": 1000, "dcr_near_duplicate_threshold": 0.05}},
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
  "metadata": {"worker": {"version": "0.4.0", "protocol_version": 1, "duration_ms": 4210}, "engine": {"sklearn_version": "1.10.0", "pandas_version": "2.3.3", "numpy_version": "2.4.6", "python_version": "3.12.10"}, "warnings": [], "source": {"checksum_sha256": "<sha256>", "checksum_configured": true, "checksum_verified": true, "size_bytes": 3974305}, "synthetic": {"checksum_sha256": "<sha256>", "checksum_configured": true, "checksum_verified": true, "size_bytes": 18234}},
  "completed_at": "2026-12-17T10:15:04Z"
}
```

For a non-completed job the results endpoint returns **409**:

```json
{"code": "evaluation_not_completed", "message": "Evaluation results are not available until the evaluation completes."}
```

### Safe error contract

```json
{"code": "evaluation_timeout", "message": "Privacy and utility evaluation timed out."}
```

| Code | HTTP | Cause |
|---|---:|---|
| `evaluation_invalid_request` | 400 | Invalid target/task/seed/configuration. |
| DRF field errors | 400 | Malformed request JSON or invalid serializer fields. |
| `evaluation_conflict` | 409 | Source not validated; missing/empty/oversized input file; checksum mismatch; malformed schema. |
| `evaluation_not_completed` | 409 | Results requested while status is not `completed` (including `failed`). |
| `evaluation_failed` | 500 | Worker command/protocol error, unexpected service failure or invalid worker metrics. |
| `evaluation_worker_unavailable` | 503 | Worker interpreter/packages unavailable. |
| `evaluation_timeout` | 504 | Worker exceeded `ASDE_EVALUATION_TIMEOUT_SECONDS`. |

Handled runtime failures after the job row exists are persisted as
`status="failed"` with the safe code/message; the request still returns the
corresponding error status. The failed job remains visible via list/status
endpoints.

## 5. Worker `evaluate` command

### Request payload

```json
{
  "source_path": "C:\\...\\source.csv",
  "synthetic_path": "C:\\...\\synthetic.csv",
  "columns": ["age", "city", "income"],
  "schema": [
    {"name": "age", "inferred_type": "integer"},
    {"name": "city", "inferred_type": "categorical"},
    {"name": "income", "inferred_type": "categorical"}
  ],
  "configuration": {
    "target_column": "income",
    "task_type": "classification",
    "random_seed": 123456
  },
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

Worker-side validation rejects unknown payload/config/limit keys, duplicate or
invalid column names, schema/column mismatches, unsupported schema types,
invalid targets, identical/missing paths, unreadable/empty/oversized CSVs,
parse errors, non-UTF-8 input and header/schema mismatches. Hard caps: 100 MB
input, 1,000,000 rows, 1,000 columns, 500-character column names and
`dcr_near_duplicate_threshold <= 10`.

### Result payload

The worker returns only aggregate values: `summary`, `statistical_utility`,
`tstr`, `mia`, `dcr`, `engine` (scikit-learn/pandas/NumPy/Python versions) and
`warnings` (`source_rows_truncated`, `synthetic_rows_truncated`,
`tstr_rows_capped`, `mia_rows_capped`, `dcr_rows_capped`). The full JSON shape
is documented in [database-design.md §4.7](database-design.md).

The core service rejects missing/extra structural mismatches, out-of-range
probabilities, non-finite numbers, inconsistent row/truncation counts,
mismatched DCR threshold/ordering/counts, invalid status/reason combinations,
unsafe engine version strings and unknown/duplicate warnings. Engine version
strings must be numeric dotted versions (for example `1.10.0` or `3.12.10`).
Unknown extra fields returned by the worker are ignored and never persisted or
logged. The static `limitations` array in `metrics` is added by the core, not
trusted from the worker.

## 6. Metric definitions and interpretation

### Statistical utility

For each source-schema column:

- **Numeric** (`integer`/`float`): finite values are coerced; mean and
  population standard deviation (`ddof=0`) are computed. Differences are
  absolute differences. `relative_error = (mean_difference + std_difference) /
  max(|source_mean|, source_std, 1e-9)` and
  `distribution_similarity = 1 / (1 + relative_error)`. If one side has no
  numeric values, similarity is `0`; if both are empty, `1`.
- **Categorical** (all other schema types): non-null values are compared as
  strings. `total_variation_distance = 0.5 * sum(|p_source - p_synthetic|)` over
  the category union; `category_coverage = shared_categories /
  union_categories`; `distribution_similarity = 1 - total_variation_distance`.
- Missing rates are computed per side; `missing_rate_difference` is their
  absolute difference. Column similarity is
  `distribution_similarity * (1 - missing_rate_difference)`. The overall
  `score` is the mean column similarity and `mean_missing_rate_difference` is
  the mean missing-rate difference.

**Score interpretation:** `score` is bounded in `[0, 1]`. A value near `1`
means the synthetic and source marginals are close in means/standard deviations
(numeric) or category proportions (categorical), and missing rates are similar;
a lower value means larger marginal discrepancy. It is a heuristic
goodness-of-marginal-similarity indicator, not a probability, not a utility
certificate and **not a privacy metric**. A synthetic dataset can have a high
similarity score by copying source values or leaking rare categories; that
would be a privacy concern rather than evidence of safety. Conversely, low
similarity can indicate poor utility or simply distribution shift. This metric
does not measure correlations between columns, joint distributions, semantic
plausibility or downstream value, so always interpret it with TSTR, DCR, MIA
and manual review.

### TSTR (train on synthetic, test on real)

- Supported task types are `classification` and `regression`; both require an
  explicit `target_column`. With none configured, `tstr.status` is
  `not_configured`.
- Rows with missing target values are dropped. Feature columns are the
  remaining schema columns, encoded with median imputation + missing indicators
  + standard scaling for numeric features and one-hot encoding (unknown
  categories ignored, max 20 categories) for categorical features.
- Deterministically capped at `tstr_max_rows` per dataset using the seed.
- **Classification**: target values are stringified (numeric labels formatted
  canonically). Requires at least two source classes and two synthetic classes.
  A seeded ~75/25 source split is stratified when each class has at least two
  rows; otherwise unstratified. `LogisticRegression(max_iter=1000)` is trained on
  synthetic rows and evaluated on the held-out source split, reporting
  `accuracy`, `balanced_accuracy`, `macro_f1` and `class_count`.
- **Regression**: requires numeric target; `Ridge(alpha=1.0)` is trained on
  synthetic rows and evaluated on the held-out source split, reporting `mae`,
  `rmse` and nullable `r2` (null when the test target has fewer than two rows
  or zero variance).
- Insufficient rows/classes or no feature columns yield `unavailable` with a
  safe `reason` such as `insufficient_rows`, `insufficient_target_classes`,
  `synthetic_insufficient_target_classes` or `no_feature_columns`.

**Interpretation and limitations:** higher classification accuracy/balanced
accuracy/macro-F1 or lower regression MAE/RMSE (and higher R²) suggests the
synthetic data preserved the predictive relationship for that target under the
chosen baseline model, preprocessing, row cap and seeded split. TSTR is a
utility signal only: it says nothing by itself about privacy, and a synthetic
dataset with high TSTR could still leak records. It uses one target, one
simple linear model family and one random split per run; it is not a
hyperparameter-tuned or exhaustive utility benchmark.

### MIA distinguishability baseline

- Deterministically samples up to `mia_max_rows` source and synthetic rows.
- Requires at least two rows per side; otherwise `unavailable` with
  `insufficient_rows`.
- Labels source rows as `1` (members) and synthetic rows as `0` (non-members);
  each side is seeded-split ~75/25 into train/test.
- A `LogisticRegression(max_iter=1000)` attacker is trained on the combined
  training split in the same encoded feature space and evaluated on the test
  split, reporting `attack_auc`, `attack_accuracy`, `balanced_accuracy`,
  `member_rows`, `non_member_rows`, `train_rows` and `test_rows`.

**Threat model and interpretation:** the baseline models a non-adaptive attacker
with access to the encoded source-schema features of labelled examples, trying
to distinguish source records (treated as hypothetical "members") from
synthetic records (treated as "non-members"). `attack_auc` is the ROC-AUC for
ranking source rows above synthetic rows; `attack_accuracy` and
`balanced_accuracy` measure binary classification on the held-out split. Values
near `0.5` (chance level for AUC and balanced accuracy) mean this attacker
struggles to distinguish the two distributions; values closer to `1` indicate
they are easily separable. A low score does **not** prove privacy: it can occur
when synthetic rows copy source rows so both labels look alike, or simply when
marginals are similar; high scores indicate distributional difference, which
may be good or bad for utility/privacy depending on the use case.

This is a **distributional distinguishability baseline**, not a full
membership-inference attack and not a formal guarantee against all membership
inference attacks. It does not test whether a specific record was in the
generator's training data, and it does not include shadow models, adaptive
attackers, auxiliary knowledge, repeated restarts or differential privacy. Use
it as one empirical signal alongside DCR, statistical utility, TSTR and manual
review.

### DCR (distance to closest record)

- Deterministically samples up to `dcr_max_rows` source reference rows and
  synthetic query rows using the recorded seed.
- **Preprocessing:** numeric features are coerced to numeric, non-finite values
  treated as missing, imputed with the median fit on the combined sampled source
  and synthetic frames plus missing indicators, and standardized
  (`StandardScaler`); categorical features use the string token `"__missing__"`
  for missing values and one-hot encoding with unknown categories ignored and at
  most 20 categories. The preprocessor is fit on the combined sampled frames.
- **Distance calculation:** Euclidean distance is computed from each synthetic
  query row to all sampled source reference rows; the nearest distance per query
  is summarised as `mean_distance`, `median_distance`, `min_distance`,
  `p05_distance` and `p95_distance` (rounded to 6 decimals).
- **Exact matches:** detected by comparing canonical raw row keys (numeric values
  as floats with missing equal; categorical values as strings; missing
  categorical represented by the same token), complementing the encoded
  distance matrix. This is used because mathematically identical encoded rows
  can produce tiny non-zero Euclidean distances after floating-point/BLAS
  computation; comparing keys after the same parsing and coercion ensures
  identical source/synthetic records are detected reliably. Exact matches have
  nearest distance forced to `0.0` and are counted in `exact_match_count` /
  `exact_match_rate`.
- **Near duplicates:** `near_duplicate_count` counts synthetic queries whose
  nearest distance is at or below the fixed
  `near_duplicate_threshold` (`0.05` scaled Euclidean distance), with
  `near_duplicate_rate` relative to synthetic query rows. Near duplicates
  include exact matches; the core validates that near count is not less than
  exact count and that the reported threshold matches the configured value.
- Requires at least one row per side; otherwise `unavailable` with
  `insufficient_rows`.

**Interpretation and limitations:** larger DCR distances generally indicate
synthetic rows are farther from source records, while exact/near duplicates are
signals for manual review of copying or reidentification risk. DCR is **not a
proof of anonymity**: distances depend on feature encoding, scaling, category
cardinality, missing-value handling, sampling caps and dataset size; unencoded
text memorisation can persist despite large encoded distances; small distances
do not prove reidentification or membership, and large distances do not prove
non-membership. The fixed `0.05` threshold is a documented heuristic, not a
universal privacy cutoff.

### What the evaluation scores do and do not establish

| Metric | What it can indicate | What it does not establish |
|---|---|---|
| Statistical utility | Marginal distribution similarity by column | Privacy, semantic quality, joint relationships or downstream utility |
| TSTR | Predictive utility for one target/model/split | General utility, privacy or anonymity |
| MIA baseline | Whether one simple classifier can separate source and synthetic rows | Formal resistance to all membership-inference attacks or anonymity |
| DCR | Distance/duplicate signals in an encoded sampled feature space | Non-membership, non-reidentification or anonymity proof |

No single score or combination in Stage D certifies a synthetic dataset as safe
to publish. Statistical similarity does not establish privacy; MIA is not a
formal guarantee against all membership inference attacks; DCR is not proof of
anonymity. Results are empirical evidence for manual review.

## 7. Configuration and environment variables

| Setting / environment variable | Default |
|---|---:|
| `ASDE_EVALUATION_TIMEOUT_SECONDS` | 300 seconds |
| `ASDE_EVALUATION_MAX_INPUT_BYTES` | 25 MB per dataset (hard worker cap 100 MB) |
| `ASDE_EVALUATION_MAX_ROWS` | 50,000 rows per dataset (hard worker cap 1,000,000) |
| `ASDE_EVALUATION_TSTR_MAX_ROWS` | 10,000 rows per dataset |
| `ASDE_EVALUATION_MIA_MAX_ROWS` | 5,000 rows per dataset |
| `ASDE_EVALUATION_DCR_MAX_ROWS` | 1,000 rows per dataset |
| `ASDE_MAX_DATASET_COLUMNS` | 200 (hard worker cap 1,000) |

Example `.env` entries (defaults shown):

```dotenv
ASDE_EVALUATION_TIMEOUT_SECONDS=300
ASDE_EVALUATION_MAX_INPUT_BYTES=26214400
ASDE_EVALUATION_MAX_ROWS=50000
ASDE_EVALUATION_TSTR_MAX_ROWS=10000
ASDE_EVALUATION_MIA_MAX_ROWS=5000
ASDE_EVALUATION_DCR_MAX_ROWS=1000
```

All values are clamped in the service before being sent to the worker and
recorded in `configuration.limits`; `dcr_near_duplicate_threshold` is fixed at
`0.05`. Rows beyond `max_rows` are read only up to `max_rows + 1` to detect
truncation; truncation and sample caps produce controlled warnings
(`source_rows_truncated`, `synthetic_rows_truncated`, `tstr_rows_capped`,
`mia_rows_capped`, `dcr_rows_capped`). Evaluation is synchronous; there is no
queue, progress streaming or cancellation in Stage D.

## 8. Worker isolation and execution safeguards

- The worker runs in the separate Python 3.12 `.venv-ml` environment; Django and
  scikit-learn are never mixed into the core `.venv`. The core invokes the
  worker as a subprocess with a minimal whitelisted environment (no Django
  secrets, database credentials or bearer tokens).
- Requests and responses travel through server-controlled temporary JSON files,
  not command-line arguments; `evaluate` is registered in the worker command
  table and imports pandas/NumPy/scikit-learn lazily.
- Worker payload contains only private temporary paths, column names/types,
  configuration and limits; no row values, category labels or source storage
  paths.
- Both stored CSVs are copied to a private temp directory with a byte cap and
  SHA-256 computed; stored checksums are compared when present; both copies are
  re-hashed after the worker run to detect modification.
- Core validates and whitelists every metric/engine/warning field; unknown or
  leaky worker fields are ignored and never persisted or logged. Engine version
  strings must be numeric dotted versions.
- Worker result contains aggregate statistics only; no category values,
  frequency labels, row examples, nearest-record identifiers or free-text error
  details. Worker errors use controlled codes/messages and the core maps them to
  static safe API messages.
- Database stores only aggregate metrics/metadata plus input checksums/sizes.
- Temporary workspace is removed on success, conflict, worker failure, timeout
  or invalid output.
- Cross-user access returns 404; admins (`is_staff` or ASDE `admin`) can review.
  Metrics, limitations and warning metadata are API-visible only to authorized
  users.

## 9. Test coverage and actual verification results

`tests/test_evaluation.py` (83 tests) covers:

- deterministic service success and persisted configuration/metrics/metadata;
- request configuration validation (target/task/seed combinations, missing
  target, regression type rules, no job row on pre-execution errors);
- source/synthetic status and relationship conflicts, empty/malformed files,
  size limits and checksum verification/tamper detection;
- worker failure, timeout, unavailable and protocol-error mapping plus failure
  persistence and safe messages;
- strict validation of malformed/out-of-range worker metrics, numeric dotted
  engine versions (accepting e.g. `1.10.0`/`3.12.10`, rejecting arbitrary
  sensitive strings), DCR threshold/count/order invariants and leaky extra
  fields;
- sensitive-data prevention (raw values, category labels, internal paths and
  worker text absent from metrics/API/logs);
- API auth, ownership isolation, admin visibility, list/detail/results schema,
  409 before completion, 404 hiding and pagination;
- worker payload validation (unknown keys, invalid columns/schema/config/limits,
  categorical target with regression rejected while numeric age + regression is
  accepted, identical/missing paths, empty/malformed/oversized CSV inputs);
- real `.venv-ml` smoke tests for statistical utility, TSTR classification and
  regression, MIA, DCR, missing values and deterministic seeds, including
  identical source/synthetic datasets where all DCR exact matches and near
  duplicates must be reported.

Other suites use the deterministic autouse fake evaluation worker in
`tests/conftest.py`; real-worker tests skip when `.venv-ml` is unavailable.

### Verification results (local, 17 December 2026)

- `pytest tests/test_evaluation.py -q`: **83 passed** in 56.55s; 0 failed,
  0 skipped.
- Real-worker smoke selection (`pytest tests -k real_worker -v -rs`): **9
  passed**, 252 deselected in 109.93s (0:01:49); 0 skipped. This ran the 3
  evaluation real-worker tests (identical-dataset statistical/TSTR/MIA/DCR,
  regression TSTR, missing/all-null columns), 2 PII real-worker tests, 3
  synthesis real-worker tests and the real-worker capabilities test, confirming
  the tests actually executed against `.venv-ml`.
- Full suite after documentation changes (`pytest -q -rs`): **261 passed** in
  269.99s (0:04:29); 0 failed, 0 skipped.
- `manage.py check`: `System check identified no issues (0 silenced).`
- `manage.py makemigrations --check --dry-run`: `No changes detected`.
- `manage.py spectacular --validate --file "$env:TEMP\asde-openapi.yaml"`:
  schema generated with **0 errors** and **1 warning** — the existing
  drf-spectacular enum naming collision for fields named `status`, resolved as
  `Status5e4Enum`; it was not hidden or suppressed.
- Real worker CLI: `.venv-ml\Scripts\python.exe -m workers.ml --help` exits 0
  and prints the request/response usage. A real `capabilities` invocation
  returned `ok=true`, worker version `0.4.0`, protocol version `1`, Python
  `3.12.10`, and commands `capabilities,evaluate,generate,pii`.
- No deployment was performed; verification was local only.

## 10. Known limitations and future improvements

- No formal privacy guarantee (no differential privacy, k-anonymity or
  non-membership proof). Results are empirical evidence to support manual
  review, not an anonymity certificate.
- MIA is a single non-adaptive distinguishability baseline; it does not model
  realistic adaptive attackers, shadow models, auxiliary data or generator
  training membership directly, and a low score is not proof of privacy.
- DCR depends on encoding, sampling and the fixed distance threshold; it does
  not capture semantic or textual memorisation by itself and is not proof of
  anonymity.
- Statistical utility is marginal-only and heuristic; TSTR uses one simple
  model family and one seeded split per run. Neither establishes privacy or
  general utility.
- Evaluation is synchronous with fixed caps; a task queue, progress reporting,
  cancellation, configurable encodings, shadow-model MIA and richer utility
  models are future improvements.
- Evaluation does not automatically mark a synthetic dataset as publishable or
  anonymous, and does not integrate with the PII report beyond sharing the
  source/synthetic datasets. Publication decisions should combine Stage C PII
  findings, Stage D metrics and manual review.

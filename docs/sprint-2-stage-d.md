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
the core `.venv`.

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

## 3. Data model and ownership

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

Ownership is enforced by queryset scoping: non-admin users only see jobs with
`owner = request.user`; staff users and ASDE `admin` role users see all jobs.
Creating an evaluation requires visibility of the synthetic dataset (and hence
its source). Cross-user access returns 404, not 403.

## 4. API

Base path `/api/v1/`; all endpoints require authentication. See
[api-documentation.md §7](api-documentation.md) for full examples.

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/synthetic/{synthetic_id}/evaluations/` | List evaluations for one visible synthetic dataset (newest first). |
| `POST` | `/synthetic/{synthetic_id}/evaluations/` | Create and synchronously run an evaluation. |
| `GET` | `/evaluations/` | Paginated list of visible evaluations (current user's, or all for admins). |
| `GET` | `/evaluations/{id}/` | Retrieve status, configuration, metadata, failure info and `results_url`. |
| `GET` | `/evaluations/{id}/results/` | Retrieve aggregate metrics for a completed job; 409 `evaluation_not_completed` otherwise. |

### Request body

All fields are optional:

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

### Safe error contract

```json
{"code": "evaluation_timeout", "message": "Privacy and utility evaluation timed out."}
```

| Code | HTTP | Cause |
|---|---:|---|
| `evaluation_invalid_request` | 400 | Invalid target/task/seed/configuration. |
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
unsafe engine version strings and unknown/duplicate warnings. Unknown extra
fields returned by the worker are ignored and never persisted or logged. The
static `limitations` array in `metrics` is added by the core, not trusted from
the worker.

## 6. Metric definitions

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

This is a marginal-distribution heuristic. It does not measure correlations
between columns, joint distributions, semantic plausibility or downstream
value.

### TSTR (train on synthetic, test on real)

- A target column is required; with none configured, `tstr.status` is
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

This is a **distributional distinguishability baseline**, not a full
membership-inference attack. It does not test whether a specific record was in
the generator's training data, and it does not include shadow models, adaptive
attackers, auxiliary knowledge or multiple restarts. A low score means the
attacker struggles to separate source rows from synthetic rows; that can
indicate similarity/utility but can also occur when synthetic rows simply copy
source rows. High scores indicate distributional differences. It is not an
anonymity proof.

### DCR (distance to closest record)

- Deterministically samples up to `dcr_max_rows` source reference rows and
  synthetic query rows.
- Features are encoded as above (numeric median imputation with missing
  indicators and scaling; categorical one-hot encoding capped at 20 categories).
  Euclidean distance is computed from each synthetic query row to all sampled
  source reference rows; the nearest distance per query is summarised as
  `mean_distance`, `median_distance`, `min_distance`, `p05_distance` and
  `p95_distance`.
- Exact matches are detected on canonical raw row keys (numeric values compared
  as floats with missing equal; categorical values as strings), complementing
  the distance matrix so floating-point rounding does not hide identical rows.
  `near_duplicate_count` counts nearest distances at or below the fixed
  `near_duplicate_threshold` (0.05), with rates relative to synthetic query
  rows. Exact matches have distance forced to `0.0`.
- Requires at least one row per side; otherwise `unavailable` with
  `insufficient_rows`.

DCR is an encoded, sampled nearest-neighbor measure. Distances depend on feature
encoding, scaling, category cardinality, missing-value handling, sample caps and
dataset size. A large DCR can coexist with memorisation of unencoded text, and a
small DCR does not prove reidentification or membership. Conversely, exact or
near duplicates are direct signals for manual review, not a complete privacy
audit.

## 7. Configuration and bounds

| Setting | Default |
|---|---:|
| `ASDE_EVALUATION_TIMEOUT_SECONDS` | 300 seconds |
| `ASDE_EVALUATION_MAX_INPUT_BYTES` | 25 MB per dataset (hard worker cap 100 MB) |
| `ASDE_EVALUATION_MAX_ROWS` | 50,000 rows per dataset (hard worker cap 1,000,000) |
| `ASDE_EVALUATION_TSTR_MAX_ROWS` | 10,000 rows per dataset |
| `ASDE_EVALUATION_MIA_MAX_ROWS` | 5,000 rows per dataset |
| `ASDE_EVALUATION_DCR_MAX_ROWS` | 1,000 rows per dataset |
| `ASDE_MAX_DATASET_COLUMNS` | 200 (hard worker cap 1,000) |

All values are clamped in the service before being sent to the worker and
recorded in `configuration.limits`. Rows beyond `max_rows` are read only up to
`max_rows + 1` to detect truncation; truncation and sample caps produce
controlled warnings. Evaluation is synchronous; there is no queue, progress
streaming or cancellation in Stage D.

## 8. Security and sensitive-data safeguards

- Worker payload contains only paths, column names/types, configuration and
  limits; no row values, category labels or source file paths outside the
  private temp workspace.
- Both stored CSVs are copied to a private temp directory with a byte cap and
  SHA-256 computed; stored checksums are compared when present; both copies are
  re-hashed after the worker run.
- Core validates and whitelists every metric/engine/warning field; unknown or
  leaky worker fields are ignored and never persisted or logged.
- Worker result contains aggregate statistics only; no category values,
  frequency labels, row examples, nearest-record identifiers or free-text error
  details. Worker errors use controlled codes/messages and the core maps them to
  static safe API messages.
- Database stores only aggregate metrics/metadata plus input checksums/sizes.
- Temporary workspace is removed on success, conflict, worker failure, timeout
  or invalid output.
- Cross-user access returns 404; admins (`is_staff` or ASDE `admin`) can review.
- Metrics, limitations and warning metadata are API-visible only to authorized
  users.

## 9. Tests and verification

`tests/test_evaluation.py` (83 tests) covers:

- deterministic service success and persisted configuration/metrics/metadata;
- request configuration validation (target/task/seed combinations, missing
  target, regression type rules, no job row on pre-execution errors);
- source/synthetic status and relationship conflicts, empty/malformed files,
  size limits and checksum verification/tamper detection;
- worker failure, timeout, unavailable and protocol-error mapping plus failure
  persistence and safe messages;
- strict validation of malformed/out-of-range worker metrics, bad engine
  versions, DCR threshold/count/order invariants and leaky extra fields;
- sensitive-data prevention (raw values, category labels, internal paths and
  worker text absent from metrics/API/logs);
- API auth, ownership isolation, admin visibility, list/detail/results schema,
  409 before completion, 404 hiding and pagination;
- worker payload validation (unknown keys, invalid columns/schema/config/limits,
  identical/missing paths, empty/malformed/oversized CSV inputs);
- real `.venv-ml` smoke tests for statistical utility, TSTR classification and
  regression, MIA, DCR, missing values and deterministic seeds.

Other suites use the deterministic autouse fake evaluation worker in
`tests/conftest.py`; real-worker tests skip when `.venv-ml` is unavailable.

Verification commands and results are recorded in the final delivery summary:
`pytest -q`, `manage.py check`, `manage.py makemigrations --check --dry-run` and
`manage.py spectacular --validate`.

## 10. Known limitations and future work

- No formal privacy guarantee (no differential privacy, k-anonymity or
  non-membership proof). Results are empirical evidence to support manual
  review.
- MIA is a single non-adaptive distinguishability baseline; it does not model
  realistic attackers or generator training membership directly.
- DCR depends on encoding, sampling and distance threshold; it does not capture
  semantic or textual memorisation by itself.
- Statistical utility is marginal-only and heuristic; TSTR uses one simple model
  family and one seeded split per run.
- Evaluation is synchronous with fixed caps; a task queue, progress reporting,
  cancellation, configurable encodings, shadow-model MIA and richer utility
  models are future work.
- Evaluation does not automatically mark a synthetic dataset as publishable or
  anonymous, and does not integrate with the PII report beyond sharing the
  source/synthetic datasets.

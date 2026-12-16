# Sprint 2 Stage C — Worker-Based PII Detection

## 1. Scope

Stage C replaces the in-process Presidio import in
`apps/profiling/services/sensitive.py` with a dedicated `pii` command in the
isolated Python 3.12 ML/NLP worker. Presidio, spaCy and `phonenumbers` remain
only in `.venv-ml`; the Django core `.venv` is unchanged.

Delivered behaviour:

- One bounded `pii` worker invocation per profiling run, containing sampled
  values for all analysed columns.
- Aggregate per-column entity counts and engine versions returned from the
  worker; raw values, matched spans and free text are never returned.
- Validated architecture with reviewed Nepal phone formats and context-gated
  Nepal PAN detection.
- Configurable regex/column-name fallback with safe metadata on worker failure.
- Strict core-side validation of worker payloads and results.
- `phonenumbers==9.0.45` promoted to a direct dependency in
  `requirements-ml.txt` (same pinned version).
- Worker version bumped to `0.3.0`; exposed commands are `capabilities`,
  `generate` and `pii`.

Explicitly **not** added: Stage D privacy/utility evaluation, Celery, Docker,
queues, dataset exchange workflows or any core-environment ML dependency.

## 2. Architecture

```mermaid
sequenceDiagram
    participant API as Profiling API
    participant E as Profiling engine
    participant S as Sensitive-data service
    participant C as MLWorkerClient
    participant W as workers.ml pii
    participant DB as PostgreSQL

    API->>E: create_profile_report(dataset)
    E->>E: Load bounded DataFrame, infer schema
    E->>S: analyze_sensitive_data(df)
    S->>S: Regex sample (100/column) + column-name rules
    S->>S: Deterministic round-robin worker sampling
    S->>C: run("pii", payload, timeout=120s)
    C->>W: request.json in private temp directory
    W->>W: Validate payload; lazy import Presidio/spaCy/phonenumbers
    W->>W: Analyse values; count unique entity matches per value
    W-->>C: response.json (aggregate counts + engine versions only)
    C-->>S: Protocol-validated response
    S->>S: Strict result validation; merge with regex findings
    S-->>E: Sensitive-data document with method/sampling metadata
    E->>DB: Store immutable report without raw values
```

The core never passes dataset values on the command line. Values travel only in
the server-controlled request JSON file, and temporary files are removed by
`MLWorkerClient` after success, timeout or failure.

## 3. Worker `pii` command

### Request payload

```json
{
  "columns": [
    {
      "column_index": 0,
      "context": ["pan number", "pan", "number"],
      "values": ["123456789"]
    }
  ],
  "entities": [
    "PERSON",
    "ORGANIZATION",
    "LOCATION",
    "EMAIL_ADDRESS",
    "PHONE_NUMBER",
    "US_SSN",
    "UK_NHS",
    "US_PASSPORT",
    "US_DRIVER_LICENSE",
    "CREDIT_CARD",
    "IBAN_CODE",
    "IP_ADDRESS",
    "NP_PAN"
  ],
  "max_values": 2000,
  "max_columns": 200,
  "max_text_length": 1000,
  "spacy_model": "en_core_web_sm",
  "language": "en"
}
```

Validation in `workers/ml/pii.py` rejects:

- non-object payloads, missing/non-integer limits, out-of-range limits;
- invalid `spacy_model` names or unsupported languages (`language` must be
  `"en"`);
- empty, unknown or duplicate entity lists;
- empty/oversized column lists, out-of-range/duplicate `column_index` values;
- empty/non-list values, non-string values, values containing NUL bytes or
  exceeding `max_text_length`, and total values exceeding `max_values`;
- context lists that are too long, contain non-strings, NUL bytes or oversized
  entries.

### Response payload

```json
{
  "columns": [
    {
      "column_index": 0,
      "sample_size": 1,
      "detections": [
        {"entity_type": "NP_PAN", "match_count": 1}
      ]
    }
  ],
  "column_count": 1,
  "value_count": 1,
  "detected_entity_types": ["NP_PAN"],
  "engine": {
    "presidio_version": "2.2.366",
    "spacy_version": "3.8.21",
    "spacy_model": "en_core_web_sm",
    "spacy_model_version": "3.8.0",
    "phonenumbers_version": "9.0.45",
    "python_version": "3.12.10"
  }
}
```

Entity matches are counted at most once per entity type per value. No matched
text, spans, offsets or input values appear in the response. Worker exception
messages are reduced to exception class names because third-party exception
text can contain input values.

`workers/ml/capabilities.py` reports `commands: ["capabilities", "generate",
"pii"]` and includes `phonenumbers` in its package list. Presidio/spaCy/
phonenumbers imports are lazy inside `analyze_pii()` so `capabilities` and
`generate` do not pay the NLP import cost.

## 4. Presidio and Nepal-specific recognizers

The worker creates the Presidio `AnalyzerEngine` lazily with
`NlpEngineProvider` and the explicit `spacy_model` supplied by the core
(`ASDE_PRESIDIO_SPACY_MODEL`, default `en_core_web_sm`). Configuration details:

- spaCy labels map `PER`/`PERSON` → `PERSON`, `ORG`/`ORGANIZATION` →
  `ORGANIZATION` and location labels → `LOCATION`; non-requested labels such as
  dates, numbers, money, products and quantities are ignored.
- Presidio's default `PhoneRecognizer` is removed and replaced by the reviewed
  Nepal recognizer, so generic non-Nepal ten-digit strings are not accepted by
  the worker.
- Score threshold is `0.5`; Presidio's context-aware enhancer uses
  `context_matching_mode="whole_word"`.

### Nepal phone recognizer

`_NepalPhoneRecognizer` uses:

```python
phonenumbers.PhoneNumberMatcher(text, "NP")
```

A candidate is emitted as `PHONE_NUMBER` only when
`phonenumbers.is_valid_number(match.number)` is true and
`phonenumbers.region_code_for_number(match.number) == "NP"`. Accepted forms
verified in the real worker include:

- `9841234567`, `+977-9841234567`, `+977 1 4412345`, `01-4412345`,
  `014412345`, `061-512345`
- `9779841234567`, `009779841234567`, `+977-01-4412345`
- numbers embedded in text such as `Call +977-9841234567 now` and
  `Phone: 061-512345.`

Rejected forms include nine-digit numbers (`123456789`), generic ten-digit
numbers (`1234567890`), dates (`2024-01-01`, `01/01/2024`, `01-01-2020`) and
citizenship-like strings (`12-34-56789`). The regex layer in the core remains a
coarser documented heuristic when the worker is unavailable.

### Nepal PAN recognizer

Nepal PAN is a nine-digit identifier with no checksum. `_NepalPanRecognizer` is
a `PatternRecognizer` for `NP_PAN` with pattern `(?<!\d)\d{9}(?!\d)` and base
score `0.4`, below the `0.5` analysis threshold. Presidio's
`LemmaContextAwareEnhancer(context_matching_mode="whole_word")` boosts the score
only when a context word appears in the value or in the context list supplied to
`analyzer.analyze(..., context=...)`.

The core supplies normalized column-name terms (for example `pan_number` →
`["pan number", "pan", "number"]`). Context words include:

`pan`, `pan number`, `pan no`, `pan no.`, `pan card`, `pan_number`, `pan_no`,
`permanent`, `permanent account`, `permanent account number`, `tax`, `taxpayer`,
`tax payer`, `ird`, `inland`, `revenue`, `vat`.

Verified behaviour:

- `123456789` in a `pan_number` column or a `permanent account number` context
  is detected as `NP_PAN`.
- `123456789` in an unrelated `reference` column is not detected.
- `PAN 123456789` and `tax 123456789` are detected via value context.
- `12-34-56789-12345` (citizenship-like) and `12-34-56789` are not detected as
  `NP_PAN`.

### Documented unsupported Nepal values

- **Citizenship numbers** have no dedicated value recognizer and are unsupported
  by default in Stage C.
- **Devanagari/Nepali-script text** is not analysed as PII by the English-only
  spaCy model; for example `राम बहादुर` produces no `PERSON` detection.
- Column-name heuristics still apply regardless of script, and every report
  includes explicit limitations and a review disclaimer.

## 5. Sampling and result validation

### Sampling

| Layer | Default | Behaviour |
|---|---:|---|
| Regex | `ASDE_SENSITIVE_VALUE_SAMPLE_SIZE=100` | First non-null values per column; retains previous regex contract. |
| Worker per column | `ASDE_PII_WORKER_COLUMN_SAMPLE_SIZE=20` | First non-null values per column, also limited to the regex sample. |
| Worker total | `ASDE_PII_WORKER_MAX_VALUES=2000` | Deterministic round-robin across columns; stops when cap is reached. |
| Worker text | `ASDE_PII_WORKER_MAX_TEXT_LENGTH=1000` | Values are truncated before submission (hard worker cap 10,000). |

Round-robin sampling selects the first value from each column in order, then the
second from each, and so on until the per-column or total cap is reached. This
prevents early columns from consuming the whole budget when many columns exist.

`sensitive_data.method.sampling` records:

- `strategy`: `"first_non_null_values_round_robin"`
- `regex_value_sample_limit`
- `worker_per_column_sample_limit`
- `worker_value_cap`
- `worker_columns_submitted`
- `worker_values_submitted`
- `worker_values_omitted_by_cap`
- `worker_incomplete_coverage`
- `dataset_value_coverage_incomplete`

### Core-side result validation

`apps/profiling/services/sensitive.py` accepts a worker result only when:

- `columns` is a list containing exactly the submitted `column_index` values,
  each once, in object form;
- each column's `sample_size` equals the number of submitted values;
- detections are objects with allow-listed `entity_type` values, no duplicate
  entity types (including zero-count duplicates), and integer `match_count`
  where `0 <= match_count <= sample_size` (booleans rejected);
- `column_count` and `value_count` are exact integers matching the request;
- `detected_entity_types` matches the sorted set computed from the column
  detections;
- `engine.spacy_model` equals the configured model and version strings match a
  conservative pattern.

Unknown extra worker fields (for example injected `raw_values` or `leak`
fields) are ignored rather than copied into the report. Any validation failure
produces `pii_worker_status="invalid_result"`, `presidio_available=False` and
the normal fallback path.

## 6. Profiling integration, redaction and failure handling

Worker detections are merged with regex detections as separate
`detected_entities` entries with `source="presidio"` and
`sample_size`/`match_ratio` based on that column's submitted worker sample.
Worker entity types are accepted only from the requested allow-list, which adds
`ORGANIZATION` and `NP_PAN` to the existing Presidio entity set.

Redaction policy:

- `_REDACT_ENTITY_TYPES` adds `NP_PAN`; a column with a detected `NP_PAN`,
  `PHONE_NUMBER` or other direct-identifier entity has categorical top values
  replaced by `[redacted]` and numeric summaries suppressed.
- `ORGANIZATION` is reported as a detected entity but is deliberately **not**
  added to `_REDACT_ENTITY_TYPES`. A direct-identifier column-name
  classification can still redact such a column.

`method` metadata keeps the existing fields and adds:

- `pii_worker_status`: `ok`, `disabled`, `skipped`, `analysis_error`,
  `unavailable`, `timeout`, `command_error`, `failed`, `protocol_error` or
  `invalid_result`
- `pii_worker_error_code`: sanitized `[a-z0-9_]{1,50}` worker code for
  `command_error`, otherwise `null` (invalid/missing codes become
  `worker_error`)
- `pii_worker_value_cap`
- `pii_worker_engine`: Presidio/spaCy/model/phonenumbers/Python versions when
  the worker status is `ok`; `{}` otherwise
- `sampling`

Behaviour:

- `ASDE_ENABLE_PRESIDIO=False`: no worker invocation; `pii_worker_status` is
  `disabled`; regex and column-name results are returned; `presidio_error` is
  false.
- Worker unavailable, timeout, command error, crash, protocol error or invalid
  result with `ASDE_PII_FALLBACK_TO_REGEX=True` (default): profiling still
  completes with regex/column-name results, safe metadata and `presidio_error`
  true. No raw source values are logged, returned or stored.
- Same failure with `ASDE_PII_FALLBACK_TO_REGEX=False`: `analyze_sensitive_data`
  raises `SensitiveAnalysisUnavailable`; the profiling engine converts it to a
  safe `ProfilingError`, marks `profile_status="failed"`, stores no report and
  the API returns a safe `500 profiling_failed` response.
- Worker/payload/response size limits and timeouts remain enforced by the
  existing `MLWorkerClient`.

## 7. Configuration

Added to `config/settings.py` and documented in `.env.example`:

| Variable | Default | Purpose |
|---|---:|---|
| `ASDE_PII_WORKER_TIMEOUT_SECONDS` | 120 | Timeout passed to the worker client for the `pii` command. |
| `ASDE_PII_WORKER_MAX_VALUES` | 2000 | Total value cap per profiling run. |
| `ASDE_PII_WORKER_COLUMN_SAMPLE_SIZE` | 20 | Per-column worker sample cap. |
| `ASDE_PII_WORKER_MAX_TEXT_LENGTH` | 1000 | Per-value character cap before submission. |
| `ASDE_PII_FALLBACK_TO_REGEX` | `True` | Fall back to regex/column-name heuristics on worker failure; `False` fails profiling safely. |

Existing settings retained: `ASDE_ENABLE_PRESIDIO` (default `True`),
`ASDE_PRESIDIO_SPACY_MODEL` (default `en_core_web_sm`),
`ASDE_SENSITIVE_VALUE_SAMPLE_SIZE` (default `100`) and the worker path/size
limits.

## 8. Files changed

- `workers/ml/pii.py`: new `pii` command, payload validation, lazy Presidio
  setup, Nepal phone/PAN recognizers and aggregate response builder.
- `workers/ml/__main__.py`: registers the `pii` command.
- `workers/ml/capabilities.py`: reports `pii` and `phonenumbers`.
- `workers/ml/__init__.py`: worker version `0.3.0`.
- `requirements-ml.txt`: `phonenumbers==9.0.45` moved to direct dependencies.
- `config/settings.py`: Stage C PII settings.
- `apps/profiling/services/sensitive.py`: replaces in-process Presidio with
  worker invocation, sampling, validation, metadata, fallback and expanded
  limitations.
- `apps/profiling/services/engine.py`: accepts an injectable PII client in
  `create_profile_report`, uses shared empty method metadata and safely maps
  strict fallback failure.
- `tests/fake_ml_worker.py`: deterministic fake `pii` handler and tamper/failure
  modes.
- `tests/conftest.py`, `tests/test_profiling.py`: autouse fake PII worker for
  fast deterministic profiling suites.
- `tests/test_ml_worker.py`: updated capabilities command/package assertions.
- `tests/test_pii_detection.py`: new Stage C profiling, validation, safety, API
  and real-worker tests.
- `.env.example`, `README.md`, `docs/architecture.md`,
  `docs/api-documentation.md`, `docs/database-design.md`,
  `docs/sprint-2-stage-b.md` and this report.

## 9. Verification

Stage C tests cover:

- fake-worker profiling integration, merged regex/presidio detections, redaction
  and `NP_PAN` metadata;
- configured timeout, bounded payload limits and column context;
- deterministic round-robin sampling, value caps and incomplete-coverage
  metadata;
- timeout, unavailable worker, structured error, malformed protocol and
  tamper/unknown-extra-field results;
- strict fallback disabled (`SensitiveAnalysisUnavailable` / profiling failure);
- disabled Presidio (`pii_worker_status="disabled"`);
- raw source values absent from sensitive data, column statistics, logs and API
  responses;
- payload validation cases in the core environment;
- API metadata, fallback behaviour and OpenAPI integration;
- real `.venv-ml` Presidio/Nepal recognizer smoke tests (skipped only when
  `.venv-ml` is absent): accepted Nepal phone formats, rejected generic/date/
  citizenship-like values, context-gated PAN and Devanagari non-detection.

Focused command:

```powershell
.\.venv\Scripts\python.exe -m pytest tests\test_pii_detection.py tests\test_profiling.py tests\test_ml_worker.py tests\test_api_integration.py tests\test_dataset_validation.py -q
```

Full-suite result (16 December 2026):

```text
178 passed in 332.60s (0:05:32)
```

Framework checks all passed:

- `manage.py check` — no issues.
- `manage.py makemigrations --check --dry-run` — no changes detected.
- `manage.py spectacular --validate` — schema valid.

## 10. Known limitations and design decisions

- PAN detection has no checksum validation and is intentionally context-gated;
  nine-digit numbers without PAN/tax context are not flagged as PAN.
- Nepal citizenship numbers and Devanagari script are not detected by value.
- The default spaCy model is English-only (`en_core_web_sm`); other languages
  require explicit model/language work outside Stage C.
- Worker PII analysis is synchronous and batches all values in one invocation.
  A large 200-column dataset still submits at most 2,000 values per profiling
  run, with 120 seconds default timeout; slower hardware or model loads can hit
  the timeout and fall back.
- Worker results are aggregate-only, so individual values cannot be reviewed
  from the report and rare/obfuscated values outside the sample can be missed.
- `ORGANIZATION` is reported but not redaction-triggering by itself.
- Existing profiling response fields were preserved; new metadata fields are
  additive.
- Synthetic generation from Stage B is unchanged.

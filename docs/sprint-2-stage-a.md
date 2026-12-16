# Sprint 2 Stage A — ML/NLP Worker Foundation

**Status:** complete and verified locally on 16 December 2026.
**Scope:** environment isolation, pinned ML/NLP dependencies, worker protocol,
Django-side client, model selection and failure tests.
**Not in scope:** synthetic generation, PII integration into profiling, utility
or privacy evaluation, API endpoints, database changes, background queues.

## 1. Environment

| Item | Verified state |
|---|---|
| Core interpreter | Python 3.15.2 in `.venv` |
| Core framework | Django 5.2.20, DRF 3.18.3, Pandas 3.1.2, NumPy 2.5.5 |
| Worker interpreter | Python 3.12.10 in `.venv-ml` |
| Python 3.12 location | `%LOCALAPPDATA%\Programs\Python\Python312\python.exe` |
| Python launcher | `py -0p` lists both 3.15 and 3.12 |
| PATH | `python` still resolves to the project `.venv\Scripts\python.exe` |
| Existing `.venv` | Not modified, upgraded, downgraded or replaced |
| `.venv-ml` | Git-ignored by the existing `.venv*/` rule |
| Repo baseline | Sprint 1 at `fd37041`, clean before Stage A changes |
| Git push | No push performed |

Python 3.12 was installed with `PrependPath=0` and without replacing the
existing launcher or Python 3.15 installation.

## 2. Installed worker dependencies

`requirements-ml.txt` pins both direct and resolved transitive versions. The
verified direct versions are:

| Package | Version |
|---|---:|
| SDV | 2.2.0 |
| CTGAN | 0.13.0 |
| Copulas | 0.15.0 |
| RDT | 2.1.0 |
| SDMetrics | 0.33.1 |
| Presidio Analyzer | 2.2.366 |
| spaCy | 3.8.21 |
| PyTorch | 2.15.0+cpu |
| scikit-learn | 1.10.0 |
| NumPy | 2.4.6 |
| Pandas | 2.3.3 |
| SciPy | 1.18.1 |
| `en_core_web_sm` | 3.8.0 (selected default) |
| `en_core_web_lg` | 3.8.0 (comparison only) |

Validation performed:

- `pip check` → `No broken requirements found.`
- all direct packages import successfully in `.venv-ml`;
- `pip install --dry-run --no-index -r requirements-ml.txt` reports all
  requirements satisfied;
- the worker `capabilities` command reports the same versions;
- the core `.venv` contains none of SDV, CTGAN, Presidio, spaCy or scikit-learn.

The spaCy model wheels are not PyPI packages. The selected model is installed
from the pinned 3.8.0 release wheel, as documented in `requirements-ml.txt` and
the README.

## 3. Worker protocol

Files added:

```text
apps/ml_worker/__init__.py
apps/ml_worker/client.py
apps/ml_worker/exceptions.py
workers/__init__.py
workers/ml/__init__.py
workers/ml/__main__.py
workers/ml/capabilities.py
workers/ml/protocol.py
```

Design decisions:

- The Django core creates a temporary `asde-ml-*` directory for each command.
- The request and response are JSON files inside that directory. Sensitive
  values are not passed as command-line arguments.
- The worker runs via `subprocess.run(..., shell=False)` with:
  - an explicit `.venv-ml` interpreter;
  - a per-command timeout (default 120 seconds);
  - request and response size limits (default 10 MB each);
  - a whitelisted environment that excludes Django secrets, database
    credentials and tokens;
  - temporary-directory cleanup on success, timeout and failure.
- Client exceptions distinguish:
  - unavailable worker executable;
  - timeout;
  - non-zero worker exit;
  - malformed/mismatched protocol response;
  - structured worker command errors.
- The worker exposed only `capabilities` in Stage A. It reports Python and
  installed package/model versions without importing heavy libraries. Later
  stages added `generate` (Stage B) and `pii` (Stage C).
- Heavy imports remain lazy and command-specific for later stages.

## 4. spaCy model comparison

Method: the same Presidio `AnalyzerEngine` and `NlpEngineProvider` configuration
was run against eight representative English PII examples. Matching required the
same entity type and an overlapping text span. Only these target entities were
counted: PERSON, EMAIL_ADDRESS, PHONE_NUMBER, CREDIT_CARD, US_SSN, IP_ADDRESS,
LOCATION and ORG.

| Measurement | `en_core_web_sm` | `en_core_web_lg` |
|---|---:|---:|
| Presidio import | 4.135 s | 4.180 s |
| Engine/model load | 0.685 s | 1.719 s |
| Analysis, eight examples | 0.748 s | 0.334 s |
| Total process wall time | 6.123 s | 6.877 s |
| Working set after load | 293.4 MB | 867.9 MB |
| Working set after analysis | 297.8 MB | 872.5 MB |
| TP / FP / FN | 14 / 2 / 6 | 14 / 2 / 6 |
| Precision / recall / F1 | 0.875 / 0.700 / 0.778 | 0.875 / 0.700 / 0.778 |

Decision: use **`en_core_web_sm` 3.8.0** as the default. The large model did not
improve detection on this representative set, needed about three times the
memory and took longer to initialise. This is a small English-only comparison,
not a general quality claim. Nepal-specific identifiers and Nepali text will
need explicit, reviewed pattern recognizers (added in Stage C; see
[sprint-2-stage-c.md](sprint-2-stage-c.md)).

Additional measurements under the exact restricted worker environment:

- Worker `capabilities`: median 357.5 ms wall time, about 117 ms inside the
  worker (new process startup dominates).
- Presidio + spaCy one-shot analysis with `en_core_web_sm`: about 6.1 seconds
  including interpreter/import/model startup.
- Heavy import of SDV, PyTorch, Presidio and spaCy under the restricted
  environment: about 20.8 seconds wall time; imports 17.8 s, model load 1.2 s,
  analysis 0.4 s.
- This confirms later profiling must batch values into one worker invocation
  per run rather than launching a model per value. Generation calls also need
  timeouts sized for cold imports.

## 5. Tests and checks

| Check | Result |
|---|---|
| Full core test suite | **78 passed in 57.45 s** |
| New worker tests | 14 passed |
| Existing Sprint 1 tests | 64 passed, unchanged |
| Real `.venv-ml` capabilities check | Passed |
| Fake worker success/error/timeout/oversized/malformed tests | Passed |
| Minimal-environment secret filtering | Passed |
| `manage.py check` | No issues |
| `makemigrations --check --dry-run` | No changes detected |
| OpenAPI schema validation | Passed |
| Worker CLI `--help` | Passed |

The tests cover missing worker executable, timeout, non-zero exit, malformed
JSON, missing response, protocol-version mismatch, command mismatch, command
errors, request/response size limits, JSON validation, temporary-file cleanup,
environment filtering and a real worker capabilities probe.

## 6. Files changed in Stage A

- `config/settings.py`: worker path, timeout, request/response limits and
  explicit spaCy model setting.
- `.env.example`: documented worker settings and default model.
- `requirements-ml.txt`: pinned Python 3.12 worker environment.
- `requirements-optional.txt`: deprecated redirect; installs nothing.
- `apps/ml_worker/`: subprocess client and typed exceptions.
- `workers/ml/`: standalone JSON worker and capabilities command.
- `tests/fake_ml_worker.py`: protocol test double.
- `tests/test_ml_worker.py`: worker/client tests.
- `README.md`, `docs/architecture.md`: environment, protocol, model choice and
  performance documentation.
- This report.

No Sprint 1 model, migration, API or service behavior was changed.

## 7. Unresolved issues and decisions for later stages

1. **scikit-learn in the core environment:** the approved plan calls for
   scikit-learn in the core environment for utility/privacy metrics, but the
   Stage A authorization also says not to modify the existing Sprint 1 `.venv`.
   No core dependency was changed. Before Stage D, decide whether to:
   - add scikit-learn to the core `.venv` additively and update
     `requirements.txt`, or
   - run metric computation in the worker (which already has scikit-learn).
2. **Profiling integration (resolved in Stage C):** at Stage A completion,
   `apps/profiling/services/sensitive.py` still used its in-process Presidio
   import and regex fallback. Stage C wires the worker `pii` command into
   profiling; see [sprint-2-stage-c.md](sprint-2-stage-c.md).
3. **Worker commands (partly resolved):** Stage A exposed only `capabilities`.
   Stage B added `generate` and Stage C added `pii`, with payload limits and
   output validation. Evaluation commands remain later-stage work.
4. **Model wheel delivery:** spaCy model wheels are large and not on PyPI. The
   environment currently has both SM and LG models because LG was used for
   comparison; only SM is selected as default. A clean install needs network
   access and the documented wheel command.
5. **Synchronous execution:** the worker is invoked synchronously with a
   timeout. Row limits, CTGAN epoch limits and production queueing remain later
   stage work.
6. **Platform pinning:** `requirements-ml.txt` was resolved and verified on
   Windows CPython 3.12. A Linux deployment should re-resolve and verify the
   same direct pins rather than assuming Windows wheels.
7. **Git state:** Stage A changes are currently uncommitted and have not been
   pushed. Sprint 1 history is unchanged.

# Adult Census Benchmark Dataset

## 1. Purpose

The UCI **Adult Census Income** dataset is ASDE's Sprint 1 benchmark for
ingestion, validation and profiling. It is a realistic, moderately sized,
mixed-type tabular dataset with missing values, high-cardinality columns and
well-known quasi-identifiers.

This document describes how to obtain and prepare it. **The dataset is not
bundled with this repository and was not downloaded during verification.**
No benchmark timing or statistic in this document should be read as a measured
result from this checkout.

## 2. Provenance

- **Dataset:** Adult Census Income (a.k.a. "Adult" / "Census Income")
- **Source:** UCI Machine Learning Repository, dataset ID 2
- **URL:** <https://archive.ics.uci.edu/dataset/2/adult>
- **Original study:** R. Kohavi, "Scaling Up the Accuracy of Naive-Bayes
  Classifiers: A Decision-Tree Hybrid", KDD-96, 1996.
- **License:** Creative Commons Attribution 4.0 (CC BY 4.0) according to the UCI
  dataset page. Check the UCI page before redistribution; ASDE does not
  redistribute the data.
- **Task:** binary classification of whether annual income exceeds USD 50,000.

Do not commit downloaded data. `data/` is git-ignored in this repository.

## 3. Files and schema

The UCI download contains:

| File | Meaning |
|---|---|
| `adult.data` | Training/extraction records, comma-separated, **no header row**. |
| `adult.test` | Test records, **no header row**, prefixed by a metadata line starting with `|1x3 Cross validator`. |
| `adult.names` | Documentation of columns, types and categories. |

The 15 columns, in order, are:

```text
age
workclass
fnlwgt
education
education-num
marital-status
occupation
relationship
race
sex
capital-gain
capital-loss
hours-per-week
native-country
income
```

There are 14 input features and one target (`income`). The dataset contains
40,000+ records when train and test are combined; the exact count should be
recorded from the prepared file rather than assumed.

Important raw-format properties:

- Missing values are encoded as `?`, not as empty fields.
- Fields are separated by `, ` (comma + space) in the UCI files, so naive CSV
  parsing preserves leading spaces in categorical values.
- `adult.test` has a non-data first line and its `income` labels end with a
  period (`<=50K.`, `>50K.`), unlike `adult.data`.
- `adult.data` has no header, so uploading the raw file would cause the first
  record to be interpreted as the header.

## 4. Preparation

ASDE intentionally contains no Adult-specific preprocessing. Prepare a generic
UTF-8 CSV locally while keeping the original download unchanged.

### 4.1 Suggested layout

```text
data/
├── raw/
│   ├── adult.data
│   ├── adult.test
│   └── adult.names
└── processed/
    ├── adult_train.csv
    ├── adult_test.csv
    └── adult_all.csv
```

### 4.2 Normalization script

Save as `scripts/prepare_adult.py` (not committed data; the script itself can be
committed) or run the equivalent interactively. It:

1. adds the header;
2. strips the space after commas via `skipinitialspace` and per-field `strip()`;
3. converts the dataset's `?` missing marker to an empty field so ASDE's
   generic missing-value statistics reflect it;
4. skips blank lines and `adult.test`'s `|` metadata line;
5. writes UTF-8 CSV files.

```python
from __future__ import annotations

import csv
from pathlib import Path

HEADER = [
    "age", "workclass", "fnlwgt", "education", "education-num",
    "marital-status", "occupation", "relationship", "race", "sex",
    "capital-gain", "capital-loss", "hours-per-week", "native-country",
    "income",
]

RAW = Path("data/raw")
PROCESSED = Path("data/processed")
PROCESSED.mkdir(parents=True, exist_ok=True)


def prepare(source: Path, destination: Path, *, skip_metadata: bool = False) -> int:
    rows = 0
    with source.open("r", encoding="utf-8", newline="") as source_handle, \
         destination.open("w", encoding="utf-8", newline="") as destination_handle:
        reader = csv.reader(source_handle, skipinitialspace=True)
        writer = csv.writer(destination_handle)
        writer.writerow(HEADER)
        for row in reader:
            if not row or not "".join(row).strip():
                continue
            if skip_metadata and row[0].lstrip().startswith("|"):
                continue
            values = ["" if value.strip() == "?" else value.strip() for value in row]
            if skip_metadata and values[-1] in {"<=50K.", ">50K."}:
                values[-1] = values[-1].rstrip(".")
            if len(values) != len(HEADER):
                raise ValueError(f"Unexpected field count in {source}: {len(values)}")
            writer.writerow(values)
            rows += 1
    return rows


train_rows = prepare(RAW / "adult.data", PROCESSED / "adult_train.csv")
test_rows = prepare(RAW / "adult.test", PROCESSED / "adult_test.csv", skip_metadata=True)

with (PROCESSED / "adult_all.csv").open("w", encoding="utf-8", newline="") as output:
    writer = csv.writer(output)
    writer.writerow(HEADER)
    for path in (PROCESSED / "adult_train.csv", PROCESSED / "adult_test.csv"):
        with path.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.reader(handle)
            next(reader)  # header
            writer.writerows(reader)

print(f"train={train_rows} test={test_rows} combined={train_rows + test_rows}")
```

Run it from the repository root:

```powershell
python scripts\prepare_adult.py
```

Record the printed counts and the SHA-256 of each processed file. Do not edit
the files by hand between runs.

### 4.3 Verify before upload

```powershell
Get-Content .\data\processed\adult_train.csv -TotalCount 3
(Get-Item .\data\processed\adult_train.csv).Length
Get-FileHash .\data\processed\adult_train.csv -Algorithm SHA256
```

The first line must be the header above, the second must start with a numeric
`age`, and no line should contain a leading space after a comma.

## 5. ASDE benchmark protocol

Use a dedicated benchmark user, for example `benchmark_adult`, so the dataset is
not mixed with functional test data.

### 5.1 Functional checks

1. Upload `adult_train.csv` via `POST /api/v1/datasets/` with token auth.
2. Expect **201**, `status="validated"`, `profile_status="completed"`,
   `column_count=15`.
3. Confirm `record_count` equals the prepared row count.
4. Confirm `schema` has 15 entries in the documented order.
5. Retrieve `GET /api/v1/datasets/{id}/profile/`:
   - `summary.total_records` equals the row count;
   - `summary.total_columns == 15`;
   - numerical, categorical, boolean and datetime sections are present where
     applicable;
   - `quality_report.completeness_percentage` is below 100 because the three
     `?` columns contain missing values;
   - `sensitive_data.columns` includes quasi-identifier classifications for
     `age`, `workclass`, `education`, `marital-status`, `occupation`,
     `relationship`, `race`, `sex` and `native-country`;
   - `income` is classified as a sensitive attribute;
   - no value-level entities (email, SSN, etc.) are detected, because Adult
     contains none. This is expected and demonstrates the distinction between
     detected entities and inferred classifications.
6. Upload `adult_all.csv` and repeat; record whether the combined file is within
   the configured limits.
7. Repeat an upload of the same bytes and confirm the stored checksum
   (`checksum_sha256`) is identical across runs, even though the generated
   storage names differ.

### 5.2 Metrics to record

Run on a quiet machine and record the machine specification, Python version,
PostgreSQL version and ASDE commit. Suggested table:

| Metric | Train file | Combined file |
|---|---|---|
| File size (bytes) | | |
| SHA-256 | | |
| Records | | |
| Columns | | |
| Upload request wall time (s) | | |
| `duration_ms` from the report | | |
| Validation result | | |
| Profile status | | |
| Duplicate records | | |
| Missing cells / percentage | | |
| Sensitive columns flagged | | |
| Database row size (`pg_total_relation_size`) | | |
| Peak server memory (optional) | | |

Measure wall time with `Measure-Command` or an HTTP client that reports elapsed
time. Do not reuse the first request as a warm-cache measurement; perform at
least three runs and report the median.

```powershell
Measure-Command {
  Invoke-RestMethod -Method Post "http://127.0.0.1:8000/api/v1/datasets/" `
    -Headers @{ Authorization = "Token $token" } `
    -Form @{ file = Get-Item .\data\processed\adult_train.csv; name = "Adult train" } |
    Out-Null
}
```

Note that upload, validation and synchronous profiling all happen inside one
request, so wall time includes all three phases.

### 5.3 Sanity expectations

After normalization, reasonable sanity checks include:

- 15 columns;
- `income` has two categories (`<=50K`, `>50K`);
- `sex`, `race`, `relationship`, `marital-status` have small category counts;
- `native-country` is high-cardinality with a dominant `United-States` value;
- `capital-gain` and `capital-loss` are heavily zero-inflated;
- `fnlwgt` is an integer column with a very large range and is **not** a direct
  identifier under ASDE's default column-name rules;
- missing values are concentrated in `workclass`, `occupation` and
  `native-country`.

Record observed values; do not copy expected values from memory into the
benchmark table.

## 6. Privacy interpretation

Adult is a de-identified extract, but it is not anonymous in the
statistical-disclosure sense:

- `age`, `sex`, `race`, `marital-status`, `education`, `occupation`,
  `relationship`, `workclass`, `native-country` and `hours-per-week` are
  potential quasi-identifiers;
- `income` is a sensitive attribute;
- `fnlwgt` is a sampling weight and should not be treated as a feature without
  domain review.

ASDE's sensitive-data report is a **review aid**, not a re-identification risk
assessment and not an anonymisation guarantee. Any synthetic data generated from
Adult in later sprints must be evaluated with an explicit privacy model and
attack methodology.

## 7. Reproducibility checklist

- [ ] Downloaded from the official UCI URL.
- [ ] Raw files retained unchanged under `data/raw/` (git-ignored).
- [ ] Preparation script version and output counts recorded.
- [ ] SHA-256 recorded for raw and processed files.
- [ ] ASDE commit, Python, Django, Pandas, PostgreSQL versions recorded.
- [ ] Upload/profile timings measured at least three times.
- [ ] Report JSON archived outside the repository if it contains sensitive
      aggregates.
- [ ] No benchmark data, report, or credentials committed to Git.

## 8. Known limitations of this benchmark

- The dataset is a single, old (1994 census) extract and is not representative
  of modern data.
- ASDE does not infer Adult-specific semantics (`?` missing markers, `fnlwgt`
  meaning, income thresholds); preparation and interpretation remain manual.
- Profiling is synchronous, so timings include request handling and database
  writes, not just computation.
- The dataset was not downloaded or measured in this checkout; only the
  procedure is documented.

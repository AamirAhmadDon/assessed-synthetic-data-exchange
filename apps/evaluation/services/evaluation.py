"""Privacy and utility evaluation orchestration.

The service owns the boundary between Django and the isolated worker:

1. validate the request configuration and dataset relationship;
2. record a running evaluation job;
3. copy both CSVs into a private temporary workspace and verify checksums;
4. invoke the worker once with paths, schema and bounded configuration only;
5. strictly validate and whitelist aggregate worker metrics;
6. persist completion or safe failure metadata;
7. remove the temporary workspace on every outcome.

Dataset values never appear in the worker command line, logs or API errors.
"""

from __future__ import annotations

import hashlib
import logging
import math
import re
import secrets
import tempfile
import time
from pathlib import Path
from typing import Any

from django.conf import settings
from django.utils import timezone

from apps.evaluation.exceptions import (
    EvaluationConflictError,
    EvaluationError,
    EvaluationFailedError,
    EvaluationRequestError,
    EvaluationTimeoutError,
    EvaluationUnavailableError,
)
from apps.evaluation.models import EvaluationJob
from apps.ml_worker.client import MLWorkerClient, MLWorkerResponse
from apps.ml_worker.exceptions import (
    MLWorkerCommandError,
    MLWorkerFailed,
    MLWorkerProtocolError,
    MLWorkerTimeout,
    MLWorkerUnavailable,
)

logger = logging.getLogger(__name__)

_TASK_TYPES = {"classification", "regression"}
_NUMERIC_SCHEMA_TYPES = {"integer", "float"}
_ALLOWED_SCHEMA_TYPES = {
    "integer",
    "float",
    "boolean",
    "datetime",
    "categorical",
    "string",
    "unknown",
}
_ALLOWED_WARNINGS = frozenset(
    {
        "source_rows_truncated",
        "synthetic_rows_truncated",
        "tstr_rows_capped",
        "mia_rows_capped",
        "dcr_rows_capped",
    }
)
_VERSION_RE = re.compile(r"^[0-9]+(?:\.[0-9A-Za-z]+)*(?:[+-][0-9A-Za-z.-]+)?$")
_REASON_RE = re.compile(r"^[a-z0-9_]{1,80}$")
_SAFE_WORKER_CODE_RE = re.compile(r"^[a-z0-9_]{1,64}$")
_DCR_NEAR_DUPLICATE_THRESHOLD = 0.05

_LIMITATIONS = [
    (
        "Statistical utility compares aggregate column distributions (numeric "
        "mean/std and categorical total variation) and does not establish "
        "semantic equivalence or downstream performance."
    ),
    (
        "TSTR trains a simple baseline model on synthetic data and tests it on "
        "a held-out source split; results depend on the target column, task "
        "type, model class, preprocessing and random split."
    ),
    (
        "MIA is a distinguishability baseline that measures whether a logistic-"
        "regression attacker can tell source rows from synthetic rows. It is "
        "not a formal membership-inference guarantee or proof of anonymity."
    ),
    (
        "DCR measures nearest-record Euclidean distance in a deterministic "
        "encoded and scaled feature space for bounded samples. Distances are "
        "dataset- and encoding-dependent and do not prove non-membership, "
        "non-reidentification or anonymity."
    ),
    (
        "Evaluation is bounded by row, column, sample and timeout limits; "
        "truncation, subsampling and missing-value handling can affect every "
        "metric."
    ),
]


class _InvalidWorkerMetrics(Exception):
    """Internal signal for malformed or out-of-range worker output."""


def _invalid() -> None:
    raise _InvalidWorkerMetrics


def _require_mapping(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        _invalid()
    return value


def _require_list(value: Any) -> list[Any]:
    if not isinstance(value, list):
        _invalid()
    return value


def _require_int(
    value: Any,
    *,
    minimum: int = 0,
    maximum: int | None = None,
) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        _invalid()
    if value < minimum:
        _invalid()
    if maximum is not None and value > maximum:
        _invalid()
    return value


def _require_bool(value: Any) -> bool:
    if not isinstance(value, bool):
        _invalid()
    return value


def _require_number(
    value: Any,
    *,
    minimum: float | None = None,
    maximum: float | None = None,
    optional: bool = False,
) -> float | None:
    if value is None:
        if optional:
            return None
        _invalid()
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        _invalid()
    number = float(value)
    if not math.isfinite(number):
        _invalid()
    if minimum is not None and number < minimum:
        _invalid()
    if maximum is not None and number > maximum:
        _invalid()
    return number


def _require_probability(value: Any, *, optional: bool = False) -> float | None:
    return _require_number(value, minimum=0.0, maximum=1.0, optional=optional)


def _require_choice(value: Any, choices: set[str]) -> str:
    if not isinstance(value, str) or value not in choices:
        _invalid()
    return value


def _optional_reason(value: Any) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not _REASON_RE.fullmatch(value):
        _invalid()
    return value


def _source_schema(dataset) -> tuple[list[str], list[dict[str, str]], dict[str, str]]:
    """Return source columns, safe schema entries and inferred-type map."""
    columns: list[str] = []
    schema_entries: list[dict[str, str]] = []
    inferred_by_column: dict[str, str] = {}
    for entry in dataset.schema or []:
        if not isinstance(entry, dict):
            raise EvaluationConflictError("The source dataset schema is malformed.")
        name = entry.get("name")
        if not isinstance(name, str) or not name.strip():
            raise EvaluationConflictError("The source dataset schema is incomplete.")
        if name in inferred_by_column:
            raise EvaluationConflictError("The source dataset schema is malformed.")
        inferred_type = entry.get("inferred_type")
        if not isinstance(inferred_type, str) or inferred_type not in _ALLOWED_SCHEMA_TYPES:
            inferred_type = "unknown"
        columns.append(name)
        schema_entries.append({"name": name, "inferred_type": inferred_type})
        inferred_by_column[name] = inferred_type
    if not columns:
        raise EvaluationConflictError("The source dataset schema is incomplete.")
    if dataset.column_count is not None and len(columns) != dataset.column_count:
        raise EvaluationConflictError(
            "The source dataset schema does not match its metadata."
        )
    return columns, schema_entries, inferred_by_column


def normalize_evaluation_config(
    source_dataset,
    *,
    target_column: str | None = None,
    task_type: str | None = None,
    random_seed: int | None = None,
) -> dict[str, Any]:
    """Validate and expand an explicit evaluation configuration."""
    _, _, inferred_by_column = _source_schema(source_dataset)

    resolved_target: str | None = None
    if target_column is not None:
        if not isinstance(target_column, str):
            raise EvaluationRequestError("The target column must be a string.")
        resolved_target = target_column.strip()
        if not resolved_target or resolved_target not in inferred_by_column:
            raise EvaluationRequestError(
                "The selected target column does not exist in the source dataset."
            )

    if task_type is not None:
        if not isinstance(task_type, str) or task_type not in _TASK_TYPES:
            raise EvaluationRequestError("The evaluation task type is unsupported.")
        if resolved_target is None:
            raise EvaluationRequestError(
                "A target column is required when a task type is specified."
            )
    elif resolved_target is not None:
        task_type = "classification"

    if resolved_target is not None and task_type == "regression":
        if inferred_by_column[resolved_target] not in _NUMERIC_SCHEMA_TYPES:
            raise EvaluationRequestError(
                "Regression requires a numeric target column."
            )

    if random_seed is None:
        random_seed = secrets.randbelow(2**32)
    if (
        isinstance(random_seed, bool)
        or not isinstance(random_seed, int)
        or not 0 <= random_seed <= 2**32 - 1
    ):
        raise EvaluationRequestError("The random seed is outside the supported range.")

    max_rows = max(1, min(1_000_000, int(settings.ASDE_EVALUATION_MAX_ROWS)))
    max_columns = min(
        1_000,
        max(1, int(settings.ASDE_MAX_DATASET_COLUMNS)),
    )
    limits = {
        "max_input_bytes": max(
            1,
            min(100 * 1024 * 1024, int(settings.ASDE_EVALUATION_MAX_INPUT_BYTES)),
        ),
        "max_rows": max_rows,
        "max_columns": max_columns,
        "tstr_max_rows": max(
            1,
            min(int(settings.ASDE_EVALUATION_TSTR_MAX_ROWS), max_rows),
        ),
        "mia_max_rows": max(
            1,
            min(int(settings.ASDE_EVALUATION_MIA_MAX_ROWS), max_rows),
        ),
        "dcr_max_rows": max(
            1,
            min(int(settings.ASDE_EVALUATION_DCR_MAX_ROWS), max_rows),
        ),
        "dcr_near_duplicate_threshold": _DCR_NEAR_DUPLICATE_THRESHOLD,
    }
    return {
        "target_column": resolved_target,
        "task_type": task_type,
        "random_seed": random_seed,
        "limits": limits,
    }


def _hash_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _copy_to_workspace(
    dataset_obj,
    destination: Path,
    *,
    max_bytes: int,
    label: str,
) -> tuple[str, int, bool]:
    """Copy one stored dataset into the private workspace and verify its digest."""
    digest = hashlib.sha256()
    total = 0
    try:
        with dataset_obj.file.open("rb") as source, destination.open("wb") as target:
            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                total += len(chunk)
                if total > max_bytes:
                    raise EvaluationConflictError(
                        f"The {label} dataset exceeds the configured evaluation input limit."
                    )
                digest.update(chunk)
                target.write(chunk)
    except EvaluationError:
        raise
    except (OSError, ValueError) as exc:
        logger.warning(
            "Evaluation input file unavailable (dataset=%s, role=%s, error=%s).",
            getattr(dataset_obj, "id", None),
            label,
            exc.__class__.__name__,
        )
        raise EvaluationConflictError(
            f"The {label} dataset file could not be read."
        ) from exc

    if total <= 0:
        raise EvaluationConflictError(f"The {label} dataset file is empty.")
    checksum = digest.hexdigest()
    configured = (dataset_obj.checksum_sha256 or "").strip().lower()
    if configured and configured != checksum:
        raise EvaluationConflictError(
            f"The {label} dataset failed its integrity check."
        )
    return checksum, total, bool(configured)


def _safe_worker_code(code: Any) -> str:
    if isinstance(code, str) and _SAFE_WORKER_CODE_RE.fullmatch(code):
        return code
    return "worker_error"


def _run_worker(
    client: MLWorkerClient,
    payload: dict[str, Any],
    *,
    synthetic_id,
) -> MLWorkerResponse:
    try:
        return client.run(
            "evaluate",
            payload,
            timeout=settings.ASDE_EVALUATION_TIMEOUT_SECONDS,
        )
    except MLWorkerUnavailable as exc:
        logger.warning(
            "Evaluation worker unavailable (synthetic=%s).",
            synthetic_id,
        )
        raise EvaluationUnavailableError(
            "The evaluation service is unavailable."
        ) from exc
    except MLWorkerTimeout as exc:
        logger.warning(
            "Evaluation worker timed out (synthetic=%s).",
            synthetic_id,
        )
        raise EvaluationTimeoutError(
            "Privacy and utility evaluation timed out."
        ) from exc
    except MLWorkerCommandError as exc:
        logger.warning(
            "Evaluation worker rejected a command (synthetic=%s, worker_code=%s).",
            synthetic_id,
            _safe_worker_code(exc.worker_code),
        )
        raise EvaluationFailedError(
            "The evaluation worker could not process the datasets."
        ) from exc
    except (MLWorkerFailed, MLWorkerProtocolError) as exc:
        logger.error(
            "Evaluation worker failed (synthetic=%s, error=%s).",
            synthetic_id,
            exc.__class__.__name__,
        )
        raise EvaluationFailedError(
            "The evaluation worker failed to produce results."
        ) from exc


def _validate_summary_rows(
    summary: dict[str, Any],
    *,
    prefix: str,
    max_rows: int,
) -> tuple[int, int, bool]:
    rows_read = _require_int(summary.get(f"{prefix}_rows_read"), minimum=1)
    rows_used = _require_int(summary.get(f"{prefix}_rows_used"), minimum=1)
    truncated = _require_bool(summary.get(f"{prefix}_rows_truncated"))
    if truncated:
        if rows_used != max_rows or rows_read != rows_used + 1:
            _invalid()
    else:
        if rows_read != rows_used or rows_used > max_rows:
            _invalid()
    return rows_read, rows_used, truncated


def _validate_summary(
    raw_summary: Any,
    *,
    columns: list[str],
    configuration: dict[str, Any],
    limits: dict[str, Any],
) -> dict[str, Any]:
    summary = _require_mapping(raw_summary)
    reported_columns = _require_list(summary.get("columns"))
    if reported_columns != columns:
        _invalid()
    if any(not isinstance(column, str) for column in reported_columns):
        _invalid()
    column_count = _require_int(summary.get("column_count"), minimum=1)
    if column_count != len(columns):
        _invalid()
    source_read, source_used, source_truncated = _validate_summary_rows(
        summary,
        prefix="source",
        max_rows=limits["max_rows"],
    )
    synthetic_read, synthetic_used, synthetic_truncated = _validate_summary_rows(
        summary,
        prefix="synthetic",
        max_rows=limits["max_rows"],
    )
    if summary.get("target_column") != configuration["target_column"]:
        _invalid()
    if summary.get("task_type") != configuration["task_type"]:
        _invalid()
    return {
        "columns": list(columns),
        "column_count": column_count,
        "source_rows_read": source_read,
        "source_rows_used": source_used,
        "source_rows_truncated": source_truncated,
        "synthetic_rows_read": synthetic_read,
        "synthetic_rows_used": synthetic_used,
        "synthetic_rows_truncated": synthetic_truncated,
        "target_column": configuration["target_column"],
        "task_type": configuration["task_type"],
    }


def _validate_statistical_utility(
    raw_value: Any,
    *,
    columns: list[str],
    inferred_by_column: dict[str, str],
) -> dict[str, Any]:
    raw = _require_mapping(raw_value)
    score = _require_probability(raw.get("score"))
    mean_missing = _require_probability(raw.get("mean_missing_rate_difference"))
    raw_columns = _require_list(raw.get("columns"))
    if len(raw_columns) != len(columns):
        _invalid()

    parsed_columns: list[dict[str, Any]] = []
    for index, expected_column in enumerate(columns):
        entry = _require_mapping(raw_columns[index])
        if entry.get("column") != expected_column:
            _invalid()
        expected_kind = (
            "numeric"
            if inferred_by_column[expected_column] in _NUMERIC_SCHEMA_TYPES
            else "categorical"
        )
        column_type = _require_choice(
            entry.get("column_type"),
            {"numeric", "categorical"},
        )
        if column_type != expected_kind:
            _invalid()
        source_missing = _require_probability(entry.get("missing_rate_source"))
        synthetic_missing = _require_probability(
            entry.get("missing_rate_synthetic")
        )
        missing_difference = _require_probability(
            entry.get("missing_rate_difference")
        )
        if abs(missing_difference - abs(source_missing - synthetic_missing)) > 1e-4:
            _invalid()
        similarity = _require_probability(entry.get("similarity"))

        numeric = None
        categorical = None
        if column_type == "numeric":
            if entry.get("categorical") is not None:
                _invalid()
            raw_numeric = _require_mapping(entry.get("numeric"))
            numeric = {
                "source_mean": _require_number(
                    raw_numeric.get("source_mean"),
                    optional=True,
                ),
                "synthetic_mean": _require_number(
                    raw_numeric.get("synthetic_mean"),
                    optional=True,
                ),
                "mean_difference": _require_number(
                    raw_numeric.get("mean_difference"),
                    minimum=0.0,
                    optional=True,
                ),
                "source_std": _require_number(
                    raw_numeric.get("source_std"),
                    minimum=0.0,
                    optional=True,
                ),
                "synthetic_std": _require_number(
                    raw_numeric.get("synthetic_std"),
                    minimum=0.0,
                    optional=True,
                ),
                "std_difference": _require_number(
                    raw_numeric.get("std_difference"),
                    minimum=0.0,
                    optional=True,
                ),
                "similarity": _require_probability(raw_numeric.get("similarity")),
            }
        else:
            if entry.get("numeric") is not None:
                _invalid()
            raw_categorical = _require_mapping(entry.get("categorical"))
            categorical = {
                "total_variation_distance": _require_probability(
                    raw_categorical.get("total_variation_distance")
                ),
                "category_coverage": _require_probability(
                    raw_categorical.get("category_coverage")
                ),
                "similarity": _require_probability(
                    raw_categorical.get("similarity")
                ),
            }

        parsed_columns.append(
            {
                "column": expected_column,
                "column_type": column_type,
                "missing_rate_source": source_missing,
                "missing_rate_synthetic": synthetic_missing,
                "missing_rate_difference": missing_difference,
                "similarity": similarity,
                "numeric": numeric,
                "categorical": categorical,
            }
        )

    return {
        "score": score,
        "mean_missing_rate_difference": mean_missing,
        "columns": parsed_columns,
    }


def _validate_tstr(
    raw_value: Any,
    *,
    configuration: dict[str, Any],
    limits: dict[str, Any],
) -> dict[str, Any]:
    raw = _require_mapping(raw_value)
    status = _require_choice(
        raw.get("status"),
        {"completed", "not_configured", "unavailable"},
    )
    target_column = raw.get("target_column")
    if target_column != configuration["target_column"]:
        _invalid()
    task_type = raw.get("task_type")
    if task_type != configuration["task_type"]:
        _invalid()
    reason = _optional_reason(raw.get("reason"))
    train_rows = _require_int(
        raw.get("train_rows"),
        minimum=0,
        maximum=limits["tstr_max_rows"],
    )
    test_rows = _require_int(
        raw.get("test_rows"),
        minimum=0,
        maximum=limits["tstr_max_rows"],
    )
    raw_metrics = raw.get("metrics")

    metrics = None
    if status == "completed":
        if configuration["target_column"] is None or configuration["task_type"] is None:
            _invalid()
        if reason is not None:
            _invalid()
        if train_rows < 1 or test_rows < 1:
            _invalid()
        metric_map = _require_mapping(raw_metrics)
        if configuration["task_type"] == "classification":
            metrics = {
                "accuracy": _require_probability(metric_map.get("accuracy")),
                "balanced_accuracy": _require_probability(
                    metric_map.get("balanced_accuracy")
                ),
                "macro_f1": _require_probability(metric_map.get("macro_f1")),
                "class_count": _require_int(
                    metric_map.get("class_count"),
                    minimum=2,
                ),
            }
        else:
            metrics = {
                "mae": _require_number(metric_map.get("mae"), minimum=0.0),
                "rmse": _require_number(metric_map.get("rmse"), minimum=0.0),
                "r2": _require_number(metric_map.get("r2"), optional=True),
            }
    elif status == "not_configured":
        if configuration["target_column"] is not None:
            _invalid()
        if raw_metrics is not None or reason is not None:
            _invalid()
        if train_rows != 0 or test_rows != 0:
            _invalid()
    else:
        if raw_metrics is not None:
            _invalid()
        if reason is None:
            _invalid()

    return {
        "status": status,
        "reason": reason,
        "target_column": target_column,
        "task_type": task_type,
        "train_rows": train_rows,
        "test_rows": test_rows,
        "metrics": metrics,
    }


def _validate_mia(raw_value: Any, *, limits: dict[str, Any]) -> dict[str, Any]:
    raw = _require_mapping(raw_value)
    status = _require_choice(raw.get("status"), {"completed", "unavailable"})
    reason = _optional_reason(raw.get("reason"))
    method = raw.get("method")
    member_rows = _require_int(
        raw.get("member_rows"),
        minimum=0,
        maximum=limits["mia_max_rows"],
    )
    non_member_rows = _require_int(
        raw.get("non_member_rows"),
        minimum=0,
        maximum=limits["mia_max_rows"],
    )
    train_rows = _require_int(
        raw.get("train_rows"),
        minimum=0,
        maximum=member_rows + non_member_rows,
    )
    test_rows = _require_int(
        raw.get("test_rows"),
        minimum=0,
        maximum=member_rows + non_member_rows,
    )

    if status == "completed":
        if method != "distinguishability_logistic_regression":
            _invalid()
        if reason is not None:
            _invalid()
        if member_rows < 2 or non_member_rows < 2:
            _invalid()
        if train_rows < 2 or test_rows < 2:
            _invalid()
        if train_rows + test_rows != member_rows + non_member_rows:
            _invalid()
        return {
            "status": status,
            "reason": None,
            "method": method,
            "attack_auc": _require_probability(raw.get("attack_auc")),
            "attack_accuracy": _require_probability(raw.get("attack_accuracy")),
            "balanced_accuracy": _require_probability(
                raw.get("balanced_accuracy")
            ),
            "member_rows": member_rows,
            "non_member_rows": non_member_rows,
            "train_rows": train_rows,
            "test_rows": test_rows,
        }

    if method is not None:
        _invalid()
    if reason is None:
        _invalid()
    if train_rows != 0 or test_rows != 0:
        _invalid()
    for key in ("attack_auc", "attack_accuracy", "balanced_accuracy"):
        if raw.get(key) is not None:
            _invalid()
    return {
        "status": status,
        "reason": reason,
        "method": None,
        "attack_auc": None,
        "attack_accuracy": None,
        "balanced_accuracy": None,
        "member_rows": member_rows,
        "non_member_rows": non_member_rows,
        "train_rows": train_rows,
        "test_rows": test_rows,
    }


def _validate_dcr(raw_value: Any, *, limits: dict[str, Any]) -> dict[str, Any]:
    raw = _require_mapping(raw_value)
    status = _require_choice(raw.get("status"), {"completed", "unavailable"})
    reason = _optional_reason(raw.get("reason"))
    method = raw.get("method")
    direction = raw.get("direction")
    source_rows = _require_int(raw.get("source_reference_rows"), minimum=0)
    synthetic_rows = _require_int(raw.get("synthetic_query_rows"), minimum=0)
    threshold = _require_number(
        raw.get("near_duplicate_threshold"),
        minimum=0.0,
    )
    if threshold <= 0.0 or not math.isclose(
        threshold,
        float(limits["dcr_near_duplicate_threshold"]),
        rel_tol=0.0,
        abs_tol=1e-5,
    ):
        _invalid()
    exact_count = _require_int(raw.get("exact_match_count"), minimum=0)
    near_count = _require_int(raw.get("near_duplicate_count"), minimum=0)
    exact_rate = _require_probability(
        raw.get("exact_match_rate"),
        optional=status != "completed",
    )
    near_rate = _require_probability(
        raw.get("near_duplicate_rate"),
        optional=status != "completed",
    )

    if status == "completed":
        if method != "euclidean_scaled" or direction != "synthetic_to_source":
            _invalid()
        if reason is not None:
            _invalid()
        if not (1 <= source_rows <= limits["dcr_max_rows"]):
            _invalid()
        if not (1 <= synthetic_rows <= limits["dcr_max_rows"]):
            _invalid()
        mean_distance = _require_number(raw.get("mean_distance"), minimum=0.0)
        median_distance = _require_number(
            raw.get("median_distance"),
            minimum=0.0,
        )
        min_distance = _require_number(raw.get("min_distance"), minimum=0.0)
        p05_distance = _require_number(raw.get("p05_distance"), minimum=0.0)
        p95_distance = _require_number(raw.get("p95_distance"), minimum=0.0)
        if not (
            min_distance <= p05_distance + 1e-5
            and p05_distance <= median_distance + 1e-5
            and median_distance <= p95_distance + 1e-5
        ):
            _invalid()
        if exact_count > synthetic_rows or near_count > synthetic_rows:
            _invalid()
        if near_count < exact_count:
            _invalid()
        if abs(exact_rate - exact_count / synthetic_rows) > 1e-4:
            _invalid()
        if abs(near_rate - near_count / synthetic_rows) > 1e-4:
            _invalid()
        return {
            "status": status,
            "reason": None,
            "method": method,
            "direction": direction,
            "source_reference_rows": source_rows,
            "synthetic_query_rows": synthetic_rows,
            "mean_distance": mean_distance,
            "median_distance": median_distance,
            "min_distance": min_distance,
            "p05_distance": p05_distance,
            "p95_distance": p95_distance,
            "exact_match_count": exact_count,
            "exact_match_rate": exact_rate,
            "near_duplicate_threshold": threshold,
            "near_duplicate_count": near_count,
            "near_duplicate_rate": near_rate,
        }

    if method is not None or direction is not None:
        _invalid()
    if reason is None:
        _invalid()
    if exact_count != 0 or near_count != 0:
        _invalid()
    for key in (
        "mean_distance",
        "median_distance",
        "min_distance",
        "p05_distance",
        "p95_distance",
    ):
        if raw.get(key) is not None:
            _invalid()
    return {
        "status": status,
        "reason": reason,
        "method": None,
        "direction": None,
        "source_reference_rows": source_rows,
        "synthetic_query_rows": synthetic_rows,
        "mean_distance": None,
        "median_distance": None,
        "min_distance": None,
        "p05_distance": None,
        "p95_distance": None,
        "exact_match_count": 0,
        "exact_match_rate": None,
        "near_duplicate_threshold": threshold,
        "near_duplicate_count": 0,
        "near_duplicate_rate": None,
    }


def _validate_engine(raw_value: Any) -> dict[str, str | None]:
    raw = _require_mapping(raw_value)
    engine: dict[str, str | None] = {}
    for key in ("sklearn_version", "pandas_version", "numpy_version"):
        value = raw.get(key)
        if value is not None:
            if (
                not isinstance(value, str)
                or len(value) > 64
                or not _VERSION_RE.fullmatch(value)
            ):
                _invalid()
            engine[key] = value
        else:
            engine[key] = None
    python_version = raw.get("python_version")
    if (
        not isinstance(python_version, str)
        or len(python_version) > 64
        or not _VERSION_RE.fullmatch(python_version)
    ):
        _invalid()
    engine["python_version"] = python_version
    return engine


def _validate_warnings(
    raw_value: Any,
    *,
    source_truncated: bool,
    synthetic_truncated: bool,
) -> list[str]:
    raw_warnings = _require_list(raw_value)
    if len(raw_warnings) > len(_ALLOWED_WARNINGS):
        _invalid()
    warnings: list[str] = []
    for item in raw_warnings:
        if not isinstance(item, str) or item not in _ALLOWED_WARNINGS or item in warnings:
            _invalid()
        warnings.append(item)
    if ("source_rows_truncated" in warnings) != source_truncated:
        _invalid()
    if ("synthetic_rows_truncated" in warnings) != synthetic_truncated:
        _invalid()
    return warnings


def _validate_worker_result(
    response: MLWorkerResponse,
    *,
    columns: list[str],
    schema_entries: list[dict[str, str]],
    configuration: dict[str, Any],
    limits: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, str | None], list[str]]:
    result = response.result
    if not isinstance(result, dict):
        _invalid()
    inferred_by_column = {
        entry["name"]: entry["inferred_type"] for entry in schema_entries
    }
    summary = _validate_summary(
        result.get("summary"),
        columns=columns,
        configuration=configuration,
        limits=limits,
    )
    statistical_utility = _validate_statistical_utility(
        result.get("statistical_utility"),
        columns=columns,
        inferred_by_column=inferred_by_column,
    )
    tstr = _validate_tstr(
        result.get("tstr"),
        configuration=configuration,
        limits=limits,
    )
    mia = _validate_mia(result.get("mia"), limits=limits)
    dcr = _validate_dcr(result.get("dcr"), limits=limits)
    engine = _validate_engine(result.get("engine"))
    warnings = _validate_warnings(
        result.get("warnings", []),
        source_truncated=summary["source_rows_truncated"],
        synthetic_truncated=summary["synthetic_rows_truncated"],
    )
    metrics = {
        "summary": summary,
        "statistical_utility": statistical_utility,
        "tstr": tstr,
        "mia": mia,
        "dcr": dcr,
        "limitations": list(_LIMITATIONS),
    }
    return metrics, engine, warnings


def _safe_worker_meta(response: MLWorkerResponse) -> dict[str, Any]:
    meta: dict[str, Any] = {}
    if isinstance(response.meta, dict):
        worker_version = response.meta.get("worker_version")
        protocol_version = response.meta.get("protocol_version")
        duration_ms = response.meta.get("duration_ms")
        if (
            isinstance(worker_version, str)
            and len(worker_version) <= 64
            and _VERSION_RE.fullmatch(worker_version)
        ):
            meta["version"] = worker_version
        if isinstance(protocol_version, int) and not isinstance(protocol_version, bool):
            meta["protocol_version"] = protocol_version
        if isinstance(duration_ms, (int, float)) and not isinstance(duration_ms, bool):
            if math.isfinite(float(duration_ms)):
                meta["duration_ms"] = max(0, int(round(float(duration_ms))))
    return meta


def _mark_failed(
    job: EvaluationJob,
    exc: EvaluationError,
    *,
    started_perf: float,
) -> None:
    duration_ms = max(0, int(round((time.perf_counter() - started_perf) * 1000)))
    now = timezone.now()
    failure_code = (exc.code or "evaluation_failed")[:100]
    failure_message = (exc.message or EvaluationFailedError.default_message)[:500]
    try:
        EvaluationJob.objects.filter(pk=job.pk).update(
            status=EvaluationJob.Status.FAILED,
            failure_code=failure_code,
            failure_message=failure_message,
            completed_at=now,
            duration_ms=duration_ms,
            updated_at=now,
        )
        job.status = EvaluationJob.Status.FAILED
        job.failure_code = failure_code
        job.failure_message = failure_message
        job.completed_at = now
        job.duration_ms = duration_ms
    except Exception as exc_mark:  # pragma: no cover - defensive persistence guard
        logger.error(
            "Could not persist evaluation failure metadata (evaluation=%s, error=%s).",
            job.id,
            exc_mark.__class__.__name__,
        )


def create_evaluation_job(
    *,
    synthetic_dataset,
    target_column: str | None = None,
    task_type: str | None = None,
    random_seed: int | None = None,
    client: MLWorkerClient | None = None,
) -> EvaluationJob:
    """Create, execute and persist one privacy/utility evaluation."""
    try:
        return _create_evaluation_job(
            synthetic_dataset=synthetic_dataset,
            target_column=target_column,
            task_type=task_type,
            random_seed=random_seed,
            client=client,
        )
    except EvaluationError:
        raise
    except Exception as exc:
        logger.error(
            "Unexpected evaluation failure (synthetic=%s, error=%s).",
            getattr(synthetic_dataset, "id", None),
            exc.__class__.__name__,
        )
        raise EvaluationFailedError() from exc


def _create_evaluation_job(
    *,
    synthetic_dataset,
    target_column: str | None,
    task_type: str | None,
    random_seed: int | None,
    client: MLWorkerClient | None,
) -> EvaluationJob:
    source_dataset = synthetic_dataset.source_dataset
    if source_dataset.status != source_dataset.Status.VALIDATED:
        raise EvaluationConflictError(
            "The source dataset must be validated before evaluation."
        )

    columns, schema_entries, _ = _source_schema(source_dataset)
    configuration = normalize_evaluation_config(
        source_dataset,
        target_column=target_column,
        task_type=task_type,
        random_seed=random_seed,
    )
    limits = configuration["limits"]

    started_at = timezone.now()
    job = EvaluationJob.objects.create(
        owner=source_dataset.owner,
        source_dataset=source_dataset,
        synthetic_dataset=synthetic_dataset,
        status=EvaluationJob.Status.RUNNING,
        configuration=configuration,
        started_at=started_at,
    )
    started_perf = time.perf_counter()

    try:
        with tempfile.TemporaryDirectory(prefix="asde-evaluation-") as temp_dir:
            workspace = Path(temp_dir)
            source_path = workspace / "source.csv"
            synthetic_path = workspace / "synthetic.csv"

            source_checksum, source_size, source_configured = _copy_to_workspace(
                source_dataset,
                source_path,
                max_bytes=limits["max_input_bytes"],
                label="source",
            )
            synthetic_checksum, synthetic_size, synthetic_configured = (
                _copy_to_workspace(
                    synthetic_dataset,
                    synthetic_path,
                    max_bytes=limits["max_input_bytes"],
                    label="synthetic",
                )
            )

            payload = {
                "source_path": str(source_path),
                "synthetic_path": str(synthetic_path),
                "columns": columns,
                "schema": schema_entries,
                "configuration": {
                    "target_column": configuration["target_column"],
                    "task_type": configuration["task_type"],
                    "random_seed": configuration["random_seed"],
                },
                "limits": limits,
            }
            worker = client or MLWorkerClient()
            response = _run_worker(
                worker,
                payload,
                synthetic_id=synthetic_dataset.id,
            )

            if _hash_file(source_path) != source_checksum:
                raise EvaluationFailedError(
                    "A private evaluation input copy changed during evaluation."
                )
            if _hash_file(synthetic_path) != synthetic_checksum:
                raise EvaluationFailedError(
                    "A private evaluation input copy changed during evaluation."
                )

            try:
                metrics, engine, warnings = _validate_worker_result(
                    response,
                    columns=columns,
                    schema_entries=schema_entries,
                    configuration=configuration,
                    limits=limits,
                )
            except _InvalidWorkerMetrics as exc:
                raise EvaluationFailedError(
                    "The evaluation worker returned invalid metrics."
                ) from exc

            duration_ms = max(
                0,
                int(round((time.perf_counter() - started_perf) * 1000)),
            )
            completed_at = timezone.now()
            metadata = {
                "worker": _safe_worker_meta(response),
                "engine": engine,
                "warnings": warnings,
                "source": {
                    "checksum_sha256": source_checksum,
                    "checksum_configured": source_configured,
                    "checksum_verified": True,
                    "size_bytes": source_size,
                },
                "synthetic": {
                    "checksum_sha256": synthetic_checksum,
                    "checksum_configured": synthetic_configured,
                    "checksum_verified": True,
                    "size_bytes": synthetic_size,
                },
            }
            job.metrics = metrics
            job.metadata = metadata
            job.status = EvaluationJob.Status.COMPLETED
            job.failure_code = ""
            job.failure_message = ""
            job.completed_at = completed_at
            job.duration_ms = duration_ms
            job.save(
                update_fields=[
                    "metrics",
                    "metadata",
                    "status",
                    "failure_code",
                    "failure_message",
                    "completed_at",
                    "duration_ms",
                    "updated_at",
                ]
            )
    except EvaluationError as exc:
        _mark_failed(job, exc, started_perf=started_perf)
        raise
    except Exception as exc:
        logger.error(
            "Unexpected evaluation execution failure (evaluation=%s, synthetic=%s, error=%s).",
            job.id,
            synthetic_dataset.id,
            exc.__class__.__name__,
        )
        safe_error = EvaluationFailedError()
        _mark_failed(job, safe_error, started_perf=started_perf)
        raise safe_error from exc

    logger.info(
        "Evaluation completed (evaluation=%s, source=%s, synthetic=%s, duration_ms=%s).",
        job.id,
        source_dataset.id,
        synthetic_dataset.id,
        job.duration_ms,
    )
    return job

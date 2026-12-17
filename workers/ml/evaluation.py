"""Privacy and utility evaluation command for the isolated Python 3.12 worker.

Only the standard library is imported eagerly. Pandas, NumPy and scikit-learn
are loaded inside the command functions so unrelated worker commands remain
fast.

The core service copies the source and synthetic CSV files into a private
temporary workspace and invokes this command with filesystem paths, the dataset
schema and bounded configuration only. The response contains aggregate metric
values, counts and engine versions only: no source values, category labels, row
examples or free-text worker errors are ever returned.
"""

from __future__ import annotations

import importlib.metadata as package_metadata
import math
import platform
from pathlib import Path
from typing import Any

from workers.ml.protocol import WorkerError

_ALLOWED_SCHEMA_TYPES = {
    "integer",
    "float",
    "boolean",
    "datetime",
    "categorical",
    "string",
    "unknown",
}
_NUMERIC_SCHEMA_TYPES = {"integer", "float"}
_TASK_TYPES = {"classification", "regression"}

_TOP_LEVEL_KEYS = {
    "source_path",
    "synthetic_path",
    "columns",
    "schema",
    "configuration",
    "limits",
}
_CONFIG_KEYS = {"target_column", "task_type", "random_seed"}
_LIMIT_KEYS = {
    "max_input_bytes",
    "max_rows",
    "max_columns",
    "tstr_max_rows",
    "mia_max_rows",
    "dcr_max_rows",
    "dcr_near_duplicate_threshold",
}

_MAX_ROWS_HARD_LIMIT = 1_000_000
_MAX_COLUMNS_HARD_LIMIT = 1_000
_MAX_INPUT_BYTES_HARD_LIMIT = 100 * 1024 * 1024
_MAX_COLUMN_NAME_LENGTH = 500
_MAX_ONEHOT_CATEGORIES = 20
_MAX_DCR_THRESHOLD = 10.0

_WARNING_SOURCE_TRUNCATED = "source_rows_truncated"
_WARNING_SYNTHETIC_TRUNCATED = "synthetic_rows_truncated"
_WARNING_TSTR_CAPPED = "tstr_rows_capped"
_WARNING_MIA_CAPPED = "mia_rows_capped"
_WARNING_DCR_CAPPED = "dcr_rows_capped"


def _package_version(name: str) -> str | None:
    try:
        return package_metadata.version(name)
    except package_metadata.PackageNotFoundError:
        return None


def _version_summary() -> dict[str, str | None]:
    return {
        "sklearn_version": _package_version("scikit-learn"),
        "pandas_version": _package_version("pandas"),
        "numpy_version": _package_version("numpy"),
        "python_version": platform.python_version(),
    }


def _require_mapping(value: Any, label: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise WorkerError("invalid_request", f"{label} must be a JSON object.")
    return value


def _reject_unknown_keys(mapping: dict[str, Any], allowed: set[str], label: str) -> None:
    unknown = sorted(set(mapping) - allowed)
    if unknown:
        raise WorkerError(
            "invalid_request",
            f"{label} contains unsupported option(s): {', '.join(unknown)}.",
        )


def _require_string(
    mapping: dict[str, Any],
    key: str,
    *,
    max_length: int = 1_000,
) -> str:
    value = mapping.get(key)
    if not isinstance(value, str):
        raise WorkerError("invalid_request", f"'{key}' must be a string.")
    cleaned = value.strip()
    if not cleaned:
        raise WorkerError("invalid_request", f"'{key}' must be a non-empty string.")
    if len(cleaned) > max_length or "\x00" in cleaned:
        raise WorkerError("invalid_request", f"'{key}' exceeds the size limit.")
    return cleaned


def _require_int(
    mapping: dict[str, Any],
    key: str,
    *,
    minimum: int,
    maximum: int | None = None,
) -> int:
    value = mapping.get(key)
    if isinstance(value, bool) or not isinstance(value, int):
        raise WorkerError("invalid_request", f"'{key}' must be an integer.")
    if value < minimum:
        raise WorkerError("invalid_request", f"'{key}' is below the supported minimum.")
    if maximum is not None and value > maximum:
        raise WorkerError("invalid_request", f"'{key}' exceeds the supported maximum.")
    return value


def _require_positive_number(
    mapping: dict[str, Any],
    key: str,
    *,
    maximum: float,
) -> float:
    value = mapping.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise WorkerError("invalid_request", f"'{key}' must be a number.")
    number = float(value)
    if not math.isfinite(number) or number <= 0.0 or number > maximum:
        raise WorkerError("invalid_request", f"'{key}' is outside the supported range.")
    return number


def _validate_payload(payload: Any) -> dict[str, Any]:
    """Validate and normalise an evaluation request payload."""
    payload = _require_mapping(payload, "Evaluation payload")
    _reject_unknown_keys(payload, _TOP_LEVEL_KEYS, "Evaluation payload")

    source_path = _require_string(payload, "source_path")
    synthetic_path = _require_string(payload, "synthetic_path")

    raw_limits = _require_mapping(payload.get("limits"), "'limits'")
    _reject_unknown_keys(raw_limits, _LIMIT_KEYS, "'limits'")
    max_input_bytes = _require_int(
        raw_limits,
        "max_input_bytes",
        minimum=1,
        maximum=_MAX_INPUT_BYTES_HARD_LIMIT,
    )
    max_rows = _require_int(
        raw_limits,
        "max_rows",
        minimum=1,
        maximum=_MAX_ROWS_HARD_LIMIT,
    )
    max_columns = _require_int(
        raw_limits,
        "max_columns",
        minimum=1,
        maximum=_MAX_COLUMNS_HARD_LIMIT,
    )
    tstr_max_rows = _require_int(
        raw_limits,
        "tstr_max_rows",
        minimum=1,
        maximum=max_rows,
    )
    mia_max_rows = _require_int(
        raw_limits,
        "mia_max_rows",
        minimum=1,
        maximum=max_rows,
    )
    dcr_max_rows = _require_int(
        raw_limits,
        "dcr_max_rows",
        minimum=1,
        maximum=max_rows,
    )
    dcr_threshold = _require_positive_number(
        raw_limits,
        "dcr_near_duplicate_threshold",
        maximum=_MAX_DCR_THRESHOLD,
    )

    raw_columns = payload.get("columns")
    if not isinstance(raw_columns, list) or not raw_columns:
        raise WorkerError("invalid_request", "'columns' must be a non-empty list.")
    if len(raw_columns) > max_columns:
        raise WorkerError("invalid_request", "'columns' exceeds the column limit.")
    columns: list[str] = []
    for item in raw_columns:
        if not isinstance(item, str):
            raise WorkerError("invalid_request", "'columns' entries must be strings.")
        cleaned = item.strip()
        if not cleaned or len(cleaned) > _MAX_COLUMN_NAME_LENGTH or "\x00" in cleaned:
            raise WorkerError("invalid_request", "'columns' contains an invalid column name.")
        if cleaned in columns:
            raise WorkerError("invalid_request", "'columns' must not contain duplicates.")
        columns.append(cleaned)

    raw_schema = payload.get("schema")
    if not isinstance(raw_schema, list) or len(raw_schema) != len(columns):
        raise WorkerError("invalid_request", "'schema' must match the column list.")
    schema_specs: list[tuple[str, str]] = []
    inferred_by_column: dict[str, str] = {}
    for index, raw_entry in enumerate(raw_schema):
        if not isinstance(raw_entry, dict):
            raise WorkerError("invalid_request", "'schema' entries must be objects.")
        name = raw_entry.get("name")
        inferred_type = raw_entry.get("inferred_type")
        if not isinstance(name, str) or name.strip() != columns[index]:
            raise WorkerError("invalid_request", "'schema' does not match the column order.")
        if not isinstance(inferred_type, str) or inferred_type not in _ALLOWED_SCHEMA_TYPES:
            raise WorkerError("invalid_request", "'schema' contains an unsupported type.")
        kind = "numeric" if inferred_type in _NUMERIC_SCHEMA_TYPES else "categorical"
        schema_specs.append((columns[index], kind))
        inferred_by_column[columns[index]] = inferred_type

    raw_config = _require_mapping(payload.get("configuration"), "'configuration'")
    _reject_unknown_keys(raw_config, _CONFIG_KEYS, "'configuration'")
    target_column = raw_config.get("target_column")
    if target_column is not None:
        if not isinstance(target_column, str) or not target_column.strip():
            raise WorkerError("invalid_target", "'target_column' must be a column name.")
        target_column = target_column.strip()
        if target_column not in columns:
            raise WorkerError(
                "invalid_target",
                "The selected target column does not exist in the source dataset.",
            )
    task_type = raw_config.get("task_type")
    if task_type is not None:
        if not isinstance(task_type, str) or task_type not in _TASK_TYPES:
            raise WorkerError("invalid_target", "'task_type' is unsupported.")
        if target_column is None:
            raise WorkerError(
                "invalid_target",
                "A target column is required when a task type is specified.",
            )
    if target_column is not None and task_type is None:
        raise WorkerError(
            "invalid_target",
            "A task type is required when a target column is selected.",
        )
    if target_column is not None and task_type == "regression":
        if inferred_by_column[target_column] not in _NUMERIC_SCHEMA_TYPES:
            raise WorkerError(
                "invalid_target",
                "Regression requires a numeric target column.",
            )
    random_seed = _require_int(
        raw_config,
        "random_seed",
        minimum=0,
        maximum=2**32 - 1,
    )

    return {
        "source_path": source_path,
        "synthetic_path": synthetic_path,
        "columns": columns,
        "schema_specs": schema_specs,
        "configuration": {
            "target_column": target_column,
            "task_type": task_type,
            "random_seed": random_seed,
        },
        "limits": {
            "max_input_bytes": max_input_bytes,
            "max_rows": max_rows,
            "max_columns": max_columns,
            "tstr_max_rows": tstr_max_rows,
            "mia_max_rows": mia_max_rows,
            "dcr_max_rows": dcr_max_rows,
            "dcr_near_duplicate_threshold": dcr_threshold,
        },
    }


def _read_frame(
    path: Path,
    *,
    expected_columns: list[str],
    limits: dict[str, Any],
):
    """Read a bounded CSV and validate its exact header."""
    import pandas as pd

    try:
        size = path.stat().st_size
    except OSError as exc:
        raise WorkerError("input_unreadable", "An evaluation input CSV could not be read.") from exc
    if size <= 0:
        raise WorkerError("invalid_input", "An evaluation input CSV is empty.")
    if size > limits["max_input_bytes"]:
        raise WorkerError("input_too_large", "An evaluation input CSV exceeds the size limit.")

    try:
        frame = pd.read_csv(
            path,
            encoding="utf-8-sig",
            nrows=limits["max_rows"] + 1,
            low_memory=False,
        )
    except (
        OSError,
        UnicodeDecodeError,
        pd.errors.ParserError,
        pd.errors.EmptyDataError,
        ValueError,
    ) as exc:
        raise WorkerError("invalid_input", "An evaluation input CSV could not be parsed.") from exc

    actual_columns = [str(column) for column in frame.columns]
    if actual_columns != expected_columns:
        raise WorkerError(
            "schema_mismatch",
            "The evaluation input columns do not match the expected schema.",
        )
    if len(frame) <= 0:
        raise WorkerError("invalid_input", "An evaluation input CSV has no data rows.")

    rows_read = int(len(frame))
    truncated = rows_read > limits["max_rows"]
    if truncated:
        frame = frame.iloc[: limits["max_rows"]]
    frame = frame.reset_index(drop=True)
    return frame, {
        "rows_read": rows_read,
        "rows_used": int(len(frame)),
        "truncated": bool(truncated),
        "size_bytes": int(size),
    }


def _round(value: Any, digits: int = 6) -> float | None:
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    rounded = round(number, digits)
    if rounded == 0.0:
        return 0.0
    return rounded


def _clamp01(value: Any) -> float | None:
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return max(0.0, min(1.0, number))


def _numeric_summary(series) -> dict[str, float] | None:
    import numpy as np
    import pandas as pd

    values = pd.to_numeric(series, errors="coerce")
    values = values.replace([np.inf, -np.inf], np.nan).dropna()
    if len(values) == 0:
        return None
    return {
        "mean": float(values.mean()),
        "std": float(values.std(ddof=0)),
        "median": float(values.median()),
    }


def _category_distribution(series):
    values = series.dropna().astype(str)
    if values.empty:
        return None
    return values.value_counts(normalize=True, dropna=True)


def _statistical_utility(
    source_frame,
    synthetic_frame,
    schema_specs: list[tuple[str, str]],
) -> dict[str, Any]:
    columns_result: list[dict[str, Any]] = []
    missing_differences: list[float] = []
    column_similarities: list[float] = []

    for column, kind in schema_specs:
        source_series = source_frame[column]
        synthetic_series = synthetic_frame[column]
        source_missing = float(source_series.isna().mean()) if len(source_series) else 0.0
        synthetic_missing = (
            float(synthetic_series.isna().mean()) if len(synthetic_series) else 0.0
        )
        missing_difference = abs(source_missing - synthetic_missing)
        missing_differences.append(missing_difference)

        if kind == "numeric":
            source_stats = _numeric_summary(source_series)
            synthetic_stats = _numeric_summary(synthetic_series)
            if source_stats is None and synthetic_stats is None:
                distribution_similarity = 1.0
                numeric_result = {
                    "source_mean": None,
                    "synthetic_mean": None,
                    "mean_difference": None,
                    "source_std": None,
                    "synthetic_std": None,
                    "std_difference": None,
                    "similarity": 1.0,
                }
            elif source_stats is None or synthetic_stats is None:
                distribution_similarity = 0.0
                numeric_result = {
                    "source_mean": _round(
                        source_stats["mean"] if source_stats else None
                    ),
                    "synthetic_mean": _round(
                        synthetic_stats["mean"] if synthetic_stats else None
                    ),
                    "mean_difference": None,
                    "source_std": _round(
                        source_stats["std"] if source_stats else None
                    ),
                    "synthetic_std": _round(
                        synthetic_stats["std"] if synthetic_stats else None
                    ),
                    "std_difference": None,
                    "similarity": 0.0,
                }
            else:
                mean_difference = abs(
                    source_stats["mean"] - synthetic_stats["mean"]
                )
                std_difference = abs(source_stats["std"] - synthetic_stats["std"])
                scale = max(
                    abs(source_stats["mean"]),
                    source_stats["std"],
                    1e-9,
                )
                relative_error = (mean_difference + std_difference) / scale
                distribution_similarity = 1.0 / (1.0 + relative_error)
                numeric_result = {
                    "source_mean": _round(source_stats["mean"]),
                    "synthetic_mean": _round(synthetic_stats["mean"]),
                    "mean_difference": _round(mean_difference),
                    "source_std": _round(source_stats["std"]),
                    "synthetic_std": _round(synthetic_stats["std"]),
                    "std_difference": _round(std_difference),
                    "similarity": _round(_clamp01(distribution_similarity)),
                }
            categorical_result = None
        else:
            source_distribution = _category_distribution(source_series)
            synthetic_distribution = _category_distribution(synthetic_series)
            if source_distribution is None and synthetic_distribution is None:
                total_variation_distance = 0.0
                category_coverage = 1.0
            elif source_distribution is None or synthetic_distribution is None:
                total_variation_distance = 1.0
                category_coverage = 0.0
            else:
                all_categories = source_distribution.index.union(
                    synthetic_distribution.index
                )
                source_probabilities = source_distribution.reindex(
                    all_categories,
                    fill_value=0.0,
                )
                synthetic_probabilities = synthetic_distribution.reindex(
                    all_categories,
                    fill_value=0.0,
                )
                total_variation_distance = 0.5 * float(
                    (source_probabilities - synthetic_probabilities).abs().sum()
                )
                total_variation_distance = _clamp01(total_variation_distance) or 0.0
                shared = source_distribution.index.intersection(
                    synthetic_distribution.index
                )
                category_coverage = (
                    len(shared) / len(all_categories) if len(all_categories) else 1.0
                )
                category_coverage = _clamp01(category_coverage) or 0.0
            distribution_similarity = 1.0 - total_variation_distance
            categorical_result = {
                "total_variation_distance": _round(total_variation_distance),
                "category_coverage": _round(category_coverage),
                "similarity": _round(_clamp01(distribution_similarity)),
            }
            numeric_result = None

        column_similarity = (
            _clamp01(distribution_similarity) or 0.0
        ) * (1.0 - _clamp01(missing_difference))
        column_similarity = _clamp01(column_similarity) or 0.0
        column_similarities.append(column_similarity)
        columns_result.append(
            {
                "column": column,
                "column_type": kind,
                "missing_rate_source": _round(source_missing),
                "missing_rate_synthetic": _round(synthetic_missing),
                "missing_rate_difference": _round(missing_difference),
                "similarity": _round(column_similarity),
                "numeric": numeric_result,
                "categorical": categorical_result,
            }
        )

    mean_missing_difference = (
        sum(missing_differences) / len(missing_differences)
        if missing_differences
        else 0.0
    )
    score = (
        sum(column_similarities) / len(column_similarities)
        if column_similarities
        else 0.0
    )
    return {
        "score": _round(_clamp01(score)),
        "mean_missing_rate_difference": _round(_clamp01(mean_missing_difference)),
        "columns": columns_result,
    }


def _prepare_feature_frame(frame, schema_specs: list[tuple[str, str]]):
    import numpy as np
    import pandas as pd

    prepared: dict[str, Any] = {}
    for column, kind in schema_specs:
        if kind == "numeric":
            series = pd.to_numeric(frame[column], errors="coerce")
            prepared[column] = series.replace([np.inf, -np.inf], np.nan)
        else:
            prepared[column] = frame[column].where(
                frame[column].notna(),
                "__missing__",
            ).astype(str)
    return pd.DataFrame(prepared, index=frame.index)


def _make_preprocessor(
    numeric_features: list[str],
    categorical_features: list[str],
    *,
    sparse_output: bool,
):
    from sklearn.compose import ColumnTransformer
    from sklearn.impute import SimpleImputer
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import OneHotEncoder, StandardScaler

    transformers = []
    if numeric_features:
        transformers.append(
            (
                "num",
                Pipeline(
                    [
                        (
                            "imputer",
                            SimpleImputer(
                                strategy="median",
                                add_indicator=True,
                                keep_empty_features=True,
                            ),
                        ),
                        (
                            "scaler",
                            StandardScaler(with_mean=not sparse_output),
                        ),
                    ]
                ),
                numeric_features,
            )
        )
    if categorical_features:
        transformers.append(
            (
                "cat",
                OneHotEncoder(
                    handle_unknown="ignore",
                    sparse_output=sparse_output,
                    max_categories=_MAX_ONEHOT_CATEGORIES,
                ),
                categorical_features,
            )
        )
    return ColumnTransformer(
        transformers,
        remainder="drop",
        sparse_threshold=0.3 if sparse_output else 0.0,
    )


def _sample_frame(frame, cap: int, seed: int):
    if len(frame) > cap:
        sampled = frame.sample(n=cap, random_state=seed).reset_index(drop=True)
        return sampled, True
    return frame.reset_index(drop=True), False


def _cap_features_and_target(X, y, cap: int, seed: int):
    if len(X) > cap:
        indices = X.sample(n=cap, random_state=seed).index
        X = X.loc[indices].reset_index(drop=True)
        y = y.loc[indices].reset_index(drop=True)
        return X, y, True
    return X.reset_index(drop=True), y.reset_index(drop=True), False


def _format_numeric_label(value: Any) -> str:
    number = float(value)
    if number.is_integer():
        return str(int(number))
    return repr(number)


def _tstr_unavailable(
    *,
    target_column: str,
    task_type: str,
    reason: str,
) -> dict[str, Any]:
    return {
        "status": "unavailable",
        "reason": reason,
        "target_column": target_column,
        "task_type": task_type,
        "train_rows": 0,
        "test_rows": 0,
        "metrics": None,
    }


def _run_tstr(
    source_frame,
    synthetic_frame,
    schema_specs: list[tuple[str, str]],
    configuration: dict[str, Any],
    limits: dict[str, Any],
):
    import numpy as np
    import pandas as pd
    from sklearn.linear_model import LogisticRegression, Ridge
    from sklearn.metrics import (
        accuracy_score,
        balanced_accuracy_score,
        f1_score,
        mean_absolute_error,
        mean_squared_error,
        r2_score,
    )
    from sklearn.model_selection import train_test_split
    from sklearn.pipeline import Pipeline

    target_column = configuration["target_column"]
    task_type = configuration["task_type"]
    seed = configuration["random_seed"]

    if target_column is None:
        return (
            {
                "status": "not_configured",
                "reason": None,
                "target_column": None,
                "task_type": None,
                "train_rows": 0,
                "test_rows": 0,
                "metrics": None,
            },
            False,
        )

    feature_specs = [item for item in schema_specs if item[0] != target_column]
    if not feature_specs:
        return (
            _tstr_unavailable(
                target_column=target_column,
                task_type=task_type,
                reason="no_feature_columns",
            ),
            False,
        )

    feature_columns = [name for name, _ in feature_specs]
    numeric_features = [name for name, kind in feature_specs if kind == "numeric"]
    categorical_features = [
        name for name, kind in feature_specs if kind == "categorical"
    ]
    target_kind = next(kind for name, kind in schema_specs if name == target_column)
    max_rows = limits["tstr_max_rows"]

    if task_type == "classification":
        if target_kind == "numeric":
            source_numeric = pd.to_numeric(
                source_frame[target_column],
                errors="coerce",
            ).replace([np.inf, -np.inf], np.nan)
            synthetic_numeric = pd.to_numeric(
                synthetic_frame[target_column],
                errors="coerce",
            ).replace([np.inf, -np.inf], np.nan)
            source_mask = source_numeric.notna()
            synthetic_mask = synthetic_numeric.notna()
            y_source = (
                source_numeric.loc[source_mask]
                .map(_format_numeric_label)
                .reset_index(drop=True)
            )
            y_synthetic = (
                synthetic_numeric.loc[synthetic_mask]
                .map(_format_numeric_label)
                .reset_index(drop=True)
            )
        else:
            source_mask = source_frame[target_column].notna()
            synthetic_mask = synthetic_frame[target_column].notna()
            y_source = (
                source_frame.loc[source_mask, target_column]
                .astype(str)
                .reset_index(drop=True)
            )
            y_synthetic = (
                synthetic_frame.loc[synthetic_mask, target_column]
                .astype(str)
                .reset_index(drop=True)
            )
        X_source = _prepare_feature_frame(
            source_frame.loc[source_mask].reset_index(drop=True),
            feature_specs,
        )
        X_synthetic = _prepare_feature_frame(
            synthetic_frame.loc[synthetic_mask].reset_index(drop=True),
            feature_specs,
        )
        if len(y_source) < 2 or len(y_synthetic) < 2:
            return (
                _tstr_unavailable(
                    target_column=target_column,
                    task_type=task_type,
                    reason="insufficient_rows",
                ),
                False,
            )
        if int(pd.unique(y_source).size) < 2:
            return (
                _tstr_unavailable(
                    target_column=target_column,
                    task_type=task_type,
                    reason="insufficient_target_classes",
                ),
                False,
            )
        if int(pd.unique(y_synthetic).size) < 2:
            return (
                _tstr_unavailable(
                    target_column=target_column,
                    task_type=task_type,
                    reason="synthetic_insufficient_target_classes",
                ),
                False,
            )

        X_source, y_source, source_capped = _cap_features_and_target(
            X_source,
            y_source,
            max_rows,
            seed,
        )
        X_synthetic, y_synthetic, synthetic_capped = _cap_features_and_target(
            X_synthetic,
            y_synthetic,
            max_rows,
            seed,
        )
        capped = source_capped or synthetic_capped
        if int(pd.unique(y_source).size) < 2:
            return (
                _tstr_unavailable(
                    target_column=target_column,
                    task_type=task_type,
                    reason="insufficient_target_classes",
                ),
                capped,
            )
        if int(pd.unique(y_synthetic).size) < 2:
            return (
                _tstr_unavailable(
                    target_column=target_column,
                    task_type=task_type,
                    reason="synthetic_insufficient_target_classes",
                ),
                capped,
            )

        test_rows = max(1, int(round(len(X_source) * 0.25)))
        if test_rows >= len(X_source):
            test_rows = len(X_source) - 1
        if test_rows < 1:
            return (
                _tstr_unavailable(
                    target_column=target_column,
                    task_type=task_type,
                    reason="insufficient_rows",
                ),
                capped,
            )
        class_counts = y_source.value_counts()
        stratify = None
        if (
            len(class_counts) >= 2
            and int(class_counts.min()) >= 2
            and test_rows >= len(class_counts)
            and len(y_source) - test_rows >= len(class_counts)
        ):
            stratify = y_source
        try:
            _, X_test, _, y_test = train_test_split(
                X_source,
                y_source,
                test_size=test_rows,
                random_state=seed,
                shuffle=True,
                stratify=stratify,
            )
        except ValueError:
            _, X_test, _, y_test = train_test_split(
                X_source,
                y_source,
                test_size=test_rows,
                random_state=seed,
                shuffle=True,
            )

        try:
            pipeline = Pipeline(
                [
                    (
                        "preprocessor",
                        _make_preprocessor(
                            numeric_features,
                            categorical_features,
                            sparse_output=True,
                        ),
                    ),
                    (
                        "model",
                        LogisticRegression(max_iter=1_000, random_state=seed),
                    ),
                ]
            )
            pipeline.fit(X_synthetic, y_synthetic)
            predictions = pipeline.predict(X_test)
            metrics = {
                "accuracy": _round(_clamp01(accuracy_score(y_test, predictions))),
                "balanced_accuracy": _round(
                    _clamp01(balanced_accuracy_score(y_test, predictions))
                ),
                "macro_f1": _round(
                    _clamp01(
                        f1_score(
                            y_test,
                            predictions,
                            average="macro",
                            zero_division=0,
                        )
                    )
                ),
                "class_count": int(pd.unique(y_source).size),
            }
        except Exception as exc:
            raise WorkerError(
                "tstr_failed",
                f"TSTR classification failed ({exc.__class__.__name__}).",
            ) from exc

        return (
            {
                "status": "completed",
                "reason": None,
                "target_column": target_column,
                "task_type": task_type,
                "train_rows": int(len(X_synthetic)),
                "test_rows": int(len(X_test)),
                "metrics": metrics,
            },
            capped,
        )

    # Regression
    source_numeric = pd.to_numeric(
        source_frame[target_column],
        errors="coerce",
    ).replace([np.inf, -np.inf], np.nan)
    synthetic_numeric = pd.to_numeric(
        synthetic_frame[target_column],
        errors="coerce",
    ).replace([np.inf, -np.inf], np.nan)
    source_mask = source_numeric.notna()
    synthetic_mask = synthetic_numeric.notna()
    y_source = source_numeric.loc[source_mask].astype(float).reset_index(drop=True)
    y_synthetic = (
        synthetic_numeric.loc[synthetic_mask].astype(float).reset_index(drop=True)
    )
    X_source = _prepare_feature_frame(
        source_frame.loc[source_mask].reset_index(drop=True),
        feature_specs,
    )
    X_synthetic = _prepare_feature_frame(
        synthetic_frame.loc[synthetic_mask].reset_index(drop=True),
        feature_specs,
    )
    if len(y_source) < 2 or len(y_synthetic) < 1:
        return (
            _tstr_unavailable(
                target_column=target_column,
                task_type=task_type,
                reason="insufficient_rows",
            ),
            False,
        )

    X_source, y_source, source_capped = _cap_features_and_target(
        X_source,
        y_source,
        max_rows,
        seed,
    )
    X_synthetic, y_synthetic, synthetic_capped = _cap_features_and_target(
        X_synthetic,
        y_synthetic,
        max_rows,
        seed,
    )
    capped = source_capped or synthetic_capped

    test_rows = max(1, int(round(len(X_source) * 0.25)))
    if test_rows >= len(X_source):
        test_rows = len(X_source) - 1
    if test_rows < 1:
        return (
            _tstr_unavailable(
                target_column=target_column,
                task_type=task_type,
                reason="insufficient_rows",
            ),
            capped,
        )
    try:
        _, X_test, _, y_test = train_test_split(
            X_source,
            y_source,
            test_size=test_rows,
            random_state=seed,
            shuffle=True,
        )
        pipeline = Pipeline(
            [
                (
                    "preprocessor",
                    _make_preprocessor(
                        numeric_features,
                        categorical_features,
                        sparse_output=True,
                    ),
                ),
                (
                    "model",
                    Ridge(alpha=1.0, random_state=seed),
                ),
            ]
        )
        pipeline.fit(X_synthetic, y_synthetic)
        predictions = pipeline.predict(X_test)
        mae = float(mean_absolute_error(y_test, predictions))
        rmse = float(math.sqrt(mean_squared_error(y_test, predictions)))
        r2_value = None
        if len(y_test) >= 2 and float(np.var(y_test.to_numpy(dtype=float))) > 0.0:
            candidate = float(r2_score(y_test, predictions))
            if math.isfinite(candidate):
                r2_value = candidate
        metrics = {
            "mae": _round(max(0.0, mae)),
            "rmse": _round(max(0.0, rmse)),
            "r2": _round(r2_value),
        }
    except Exception as exc:
        raise WorkerError(
            "tstr_failed",
            f"TSTR regression failed ({exc.__class__.__name__}).",
        ) from exc

    return (
        {
            "status": "completed",
            "reason": None,
            "target_column": target_column,
            "task_type": task_type,
            "train_rows": int(len(X_synthetic)),
            "test_rows": int(len(X_test)),
            "metrics": metrics,
        },
        capped,
    )


def _mia_unavailable(
    *,
    member_rows: int,
    non_member_rows: int,
    reason: str,
) -> dict[str, Any]:
    return {
        "status": "unavailable",
        "reason": reason,
        "method": None,
        "attack_auc": None,
        "attack_accuracy": None,
        "balanced_accuracy": None,
        "member_rows": int(member_rows),
        "non_member_rows": int(non_member_rows),
        "train_rows": 0,
        "test_rows": 0,
    }


def _run_mia(
    source_frame,
    synthetic_frame,
    schema_specs: list[tuple[str, str]],
    configuration: dict[str, Any],
    limits: dict[str, Any],
):
    import numpy as np
    import pandas as pd
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import (
        accuracy_score,
        balanced_accuracy_score,
        roc_auc_score,
    )
    from sklearn.pipeline import Pipeline

    seed = configuration["random_seed"]
    max_rows = limits["mia_max_rows"]
    source_sample, source_capped = _sample_frame(source_frame, max_rows, seed)
    synthetic_sample, synthetic_capped = _sample_frame(
        synthetic_frame,
        max_rows,
        seed,
    )
    capped = source_capped or synthetic_capped
    member_rows = int(len(source_sample))
    non_member_rows = int(len(synthetic_sample))
    if member_rows < 2 or non_member_rows < 2:
        return (
            _mia_unavailable(
                member_rows=member_rows,
                non_member_rows=non_member_rows,
                reason="insufficient_rows",
            ),
            capped,
        )

    X_source = _prepare_feature_frame(source_sample, schema_specs)
    X_synthetic = _prepare_feature_frame(synthetic_sample, schema_specs)
    numeric_features = [name for name, kind in schema_specs if kind == "numeric"]
    categorical_features = [
        name for name, kind in schema_specs if kind == "categorical"
    ]

    def _split_indices(size: int) -> tuple[np.ndarray, np.ndarray]:
        permutation = np.random.RandomState(seed).permutation(size)
        test_count = max(1, int(round(size * 0.25)))
        if test_count >= size:
            test_count = size - 1
        return permutation[test_count:], permutation[:test_count]

    source_train, source_test = _split_indices(member_rows)
    synthetic_train, synthetic_test = _split_indices(non_member_rows)

    train_features = pd.concat(
        [
            X_source.iloc[source_train].reset_index(drop=True),
            X_synthetic.iloc[synthetic_train].reset_index(drop=True),
        ]
    )
    train_labels = [1] * len(source_train) + [0] * len(synthetic_train)
    test_features = pd.concat(
        [
            X_source.iloc[source_test].reset_index(drop=True),
            X_synthetic.iloc[synthetic_test].reset_index(drop=True),
        ]
    )
    test_labels = [1] * len(source_test) + [0] * len(synthetic_test)

    try:
        pipeline = Pipeline(
            [
                (
                    "preprocessor",
                    _make_preprocessor(
                        numeric_features,
                        categorical_features,
                        sparse_output=True,
                    ),
                ),
                (
                    "model",
                    LogisticRegression(max_iter=1_000, random_state=seed),
                ),
            ]
        )
        pipeline.fit(train_features, train_labels)
        probabilities = pipeline.predict_proba(test_features)
        classes = list(pipeline.named_steps["model"].classes_)
        positive_index = classes.index(1)
        scores = probabilities[:, positive_index]
        predictions = pipeline.predict(test_features)
        attack_auc = float(roc_auc_score(test_labels, scores))
        attack_accuracy = float(accuracy_score(test_labels, predictions))
        balanced_accuracy = float(
            balanced_accuracy_score(test_labels, predictions)
        )
    except Exception as exc:
        raise WorkerError(
            "mia_failed",
            f"MIA evaluation failed ({exc.__class__.__name__}).",
        ) from exc

    return (
        {
            "status": "completed",
            "reason": None,
            "method": "distinguishability_logistic_regression",
            "attack_auc": _round(_clamp01(attack_auc)),
            "attack_accuracy": _round(_clamp01(attack_accuracy)),
            "balanced_accuracy": _round(_clamp01(balanced_accuracy)),
            "member_rows": member_rows,
            "non_member_rows": non_member_rows,
            "train_rows": int(len(train_labels)),
            "test_rows": int(len(test_labels)),
        },
        capped,
    )


def _dcr_unavailable(
    *,
    source_reference_rows: int,
    synthetic_query_rows: int,
    threshold: float,
    reason: str,
) -> dict[str, Any]:
    return {
        "status": "unavailable",
        "reason": reason,
        "method": None,
        "direction": None,
        "source_reference_rows": int(source_reference_rows),
        "synthetic_query_rows": int(synthetic_query_rows),
        "mean_distance": None,
        "median_distance": None,
        "min_distance": None,
        "p05_distance": None,
        "p95_distance": None,
        "exact_match_count": 0,
        "exact_match_rate": None,
        "near_duplicate_threshold": _round(threshold),
        "near_duplicate_count": 0,
        "near_duplicate_rate": None,
    }


def _run_dcr(
    source_frame,
    synthetic_frame,
    schema_specs: list[tuple[str, str]],
    configuration: dict[str, Any],
    limits: dict[str, Any],
):
    import numpy as np
    import pandas as pd
    from sklearn.metrics import pairwise_distances

    seed = configuration["random_seed"]
    max_rows = limits["dcr_max_rows"]
    threshold = float(limits["dcr_near_duplicate_threshold"])
    source_sample, source_capped = _sample_frame(source_frame, max_rows, seed)
    synthetic_sample, synthetic_capped = _sample_frame(
        synthetic_frame,
        max_rows,
        seed,
    )
    capped = source_capped or synthetic_capped
    source_rows = int(len(source_sample))
    synthetic_rows = int(len(synthetic_sample))
    if source_rows < 1 or synthetic_rows < 1:
        return (
            _dcr_unavailable(
                source_reference_rows=source_rows,
                synthetic_query_rows=synthetic_rows,
                threshold=threshold,
                reason="insufficient_rows",
            ),
            capped,
        )

    numeric_features = [name for name, kind in schema_specs if kind == "numeric"]
    categorical_features = [
        name for name, kind in schema_specs if kind == "categorical"
    ]
    X_source = _prepare_feature_frame(source_sample, schema_specs)
    X_synthetic = _prepare_feature_frame(synthetic_sample, schema_specs)

    def _row_keys(frame) -> list[tuple[Any, ...]]:
        # Canonical raw row keys complement the encoded distance matrix: BLAS
        # distance calculations can produce tiny non-zero values for identical
        # rows. Missing numeric values compare equal; missing categorical values
        # use the same "__missing__" token as the encoder.
        keys: list[tuple[Any, ...]] = []
        for row in frame.itertuples(index=False, name=None):
            parts: list[Any] = []
            for value, (_, kind) in zip(row, schema_specs):
                if kind == "numeric":
                    parts.append(None if pd.isna(value) else float(value))
                else:
                    parts.append(str(value))
            keys.append(tuple(parts))
        return keys

    try:
        preprocessor = _make_preprocessor(
            numeric_features,
            categorical_features,
            sparse_output=False,
        )
        combined = pd.concat([X_source, X_synthetic], ignore_index=True)
        preprocessor.fit(combined)
        source_matrix = preprocessor.transform(X_source)
        synthetic_matrix = preprocessor.transform(X_synthetic)
        if hasattr(source_matrix, "toarray"):
            source_matrix = source_matrix.toarray()
        if hasattr(synthetic_matrix, "toarray"):
            synthetic_matrix = synthetic_matrix.toarray()
        distances = pairwise_distances(
            synthetic_matrix,
            source_matrix,
            metric="euclidean",
        )
        nearest = np.min(distances, axis=1)
        source_keys = set(_row_keys(X_source))
        exact_mask = np.array(
            [key in source_keys for key in _row_keys(X_synthetic)],
            dtype=bool,
        )
        nearest[exact_mask] = 0.0
    except Exception as exc:
        raise WorkerError(
            "dcr_failed",
            f"DCR evaluation failed ({exc.__class__.__name__}).",
        ) from exc

    if len(nearest) == 0:  # pragma: no cover - defensive, rows are non-empty
        return (
            _dcr_unavailable(
                source_reference_rows=source_rows,
                synthetic_query_rows=synthetic_rows,
                threshold=threshold,
                reason="insufficient_rows",
            ),
            capped,
        )

    p05, median, p95 = np.percentile(nearest, [5, 50, 95])
    exact_count = int(np.sum(exact_mask))
    near_count = int(np.sum(nearest <= threshold))
    query_count = int(len(nearest))
    return (
        {
            "status": "completed",
            "reason": None,
            "method": "euclidean_scaled",
            "direction": "synthetic_to_source",
            "source_reference_rows": source_rows,
            "synthetic_query_rows": synthetic_rows,
            "mean_distance": _round(float(np.mean(nearest))),
            "median_distance": _round(float(median)),
            "min_distance": _round(float(np.min(nearest))),
            "p05_distance": _round(float(p05)),
            "p95_distance": _round(float(p95)),
            "exact_match_count": exact_count,
            "exact_match_rate": _round(_clamp01(exact_count / query_count)),
            "near_duplicate_threshold": _round(threshold),
            "near_duplicate_count": near_count,
            "near_duplicate_rate": _round(_clamp01(near_count / query_count)),
        },
        capped,
    )


def evaluate(payload: dict[str, Any]) -> dict[str, Any]:
    """Compute aggregate statistical utility, TSTR, MIA and DCR metrics."""
    validated = _validate_payload(payload)
    source_path = Path(validated["source_path"])
    synthetic_path = Path(validated["synthetic_path"])
    if source_path.resolve() == synthetic_path.resolve():
        raise WorkerError(
            "invalid_request",
            "Source and synthetic paths must refer to different files.",
        )
    if not source_path.is_file() or not synthetic_path.is_file():
        raise WorkerError(
            "input_unreadable",
            "An evaluation input CSV does not exist.",
        )

    limits = validated["limits"]
    schema_specs = validated["schema_specs"]
    configuration = validated["configuration"]
    columns = validated["columns"]

    source_frame, source_info = _read_frame(
        source_path,
        expected_columns=columns,
        limits=limits,
    )
    synthetic_frame, synthetic_info = _read_frame(
        synthetic_path,
        expected_columns=columns,
        limits=limits,
    )

    warnings: list[str] = []
    if source_info["truncated"]:
        warnings.append(_WARNING_SOURCE_TRUNCATED)
    if synthetic_info["truncated"]:
        warnings.append(_WARNING_SYNTHETIC_TRUNCATED)

    statistical_utility = _statistical_utility(
        source_frame,
        synthetic_frame,
        schema_specs,
    )
    tstr, tstr_capped = _run_tstr(
        source_frame,
        synthetic_frame,
        schema_specs,
        configuration,
        limits,
    )
    if tstr_capped:
        warnings.append(_WARNING_TSTR_CAPPED)
    mia, mia_capped = _run_mia(
        source_frame,
        synthetic_frame,
        schema_specs,
        configuration,
        limits,
    )
    if mia_capped:
        warnings.append(_WARNING_MIA_CAPPED)
    dcr, dcr_capped = _run_dcr(
        source_frame,
        synthetic_frame,
        schema_specs,
        configuration,
        limits,
    )
    if dcr_capped:
        warnings.append(_WARNING_DCR_CAPPED)

    return {
        "summary": {
            "columns": columns,
            "column_count": len(columns),
            "source_rows_read": source_info["rows_read"],
            "synthetic_rows_read": synthetic_info["rows_read"],
            "source_rows_used": source_info["rows_used"],
            "synthetic_rows_used": synthetic_info["rows_used"],
            "source_rows_truncated": source_info["truncated"],
            "synthetic_rows_truncated": synthetic_info["truncated"],
            "target_column": configuration["target_column"],
            "task_type": configuration["task_type"],
        },
        "statistical_utility": statistical_utility,
        "tstr": tstr,
        "mia": mia,
        "dcr": dcr,
        "engine": _version_summary(),
        "warnings": warnings,
    }

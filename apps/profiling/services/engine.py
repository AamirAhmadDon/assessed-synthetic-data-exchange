"""Statistical profiling engine for CSV datasets.

The engine is independent of HTTP concerns. It loads a bounded DataFrame,
computes dataset/column/quality statistics, runs the sensitive-data layer, and
stores a JSON-safe snapshot in ``ProfilingReport``.
"""

from __future__ import annotations

import logging
import time
from collections import Counter
from typing import Any

import numpy as np
import pandas as pd
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from pandas.api import types as pdtypes

from apps.datasets.models import Dataset
from apps.datasets.services.loader import DataFrameLoadError, load_csv_dataframe
from apps.datasets.services.schema import (
    TYPE_BOOLEAN,
    TYPE_CATEGORICAL,
    TYPE_DATETIME,
    TYPE_FLOAT,
    TYPE_INTEGER,
    TYPE_STRING,
    TYPE_UNKNOWN,
    infer_dataframe_schema,
    infer_series_type,
)
from apps.profiling.models import ProfilingReport
from apps.profiling.services.json_utils import to_json_safe
from apps.profiling.services.sensitive import (
    SensitiveAnalysisUnavailable,
    analyze_sensitive_data,
    empty_sensitive_method,
    sensitive_columns_by_name,
)

logger = logging.getLogger(__name__)

ENGINE_VERSION = "1.0.0"


class ProfilingError(Exception):
    """Safe, user-facing profiling failure."""


def _percentage(numerator: int | float, denominator: int | float) -> float | None:
    if not denominator:
        return None
    return round(float(numerator) * 100.0 / float(denominator), 4)


def _human_bytes(size: int) -> str:
    value = float(size)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            return f"{value:.1f} {unit}" if unit != "B" else f"{int(value)} B"
        value /= 1024
    return f"{int(size)} B"


def _safe_float(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if np.isfinite(number) else None


def _to_datetime(series: pd.Series) -> pd.Series:
    try:
        if pdtypes.is_datetime64_any_dtype(series.dtype):
            return pd.to_datetime(series, errors="coerce", utc=True)
        return pd.to_datetime(series, errors="coerce", utc=True, format="mixed")
    except (TypeError, ValueError):
        try:
            return pd.to_datetime(series, errors="coerce", utc=True)
        except (TypeError, ValueError):
            return pd.Series(pd.NaT, index=series.index)


def _boolean_series(series: pd.Series) -> pd.Series:
    if pdtypes.is_bool_dtype(series.dtype):
        return series
    mapping = {
        "true": True,
        "false": False,
        "yes": True,
        "no": False,
        "y": True,
        "n": False,
        "t": True,
        "f": False,
    }
    normalized = series.astype("string").str.strip().str.casefold()
    return normalized.map(mapping)


def _common_column_stats(
    series: pd.Series,
    *,
    column: str,
    position: int,
    data_type: str,
    total_records: int,
) -> dict[str, Any]:
    missing_count = int(series.isna().sum())
    non_null_count = total_records - missing_count
    unique_count = int(series.nunique(dropna=True))
    return {
        "column": column,
        "position": position,
        "data_type": data_type,
        "pandas_dtype": str(series.dtype),
        "non_null_count": non_null_count,
        "missing_count": missing_count,
        "missing_percentage": _percentage(missing_count, total_records),
        "unique_count": unique_count,
        "unique_percentage": _percentage(unique_count, total_records),
    }


def _numeric_stats(series: pd.Series) -> dict[str, Any]:
    numeric = pd.to_numeric(series, errors="coerce").astype("float64")
    non_finite_count = int(np.isinf(numeric).sum())
    finite = numeric.replace([np.inf, -np.inf], np.nan).dropna()
    stats: dict[str, Any] = {
        "non_finite_count": non_finite_count,
        "count": int(numeric.notna().sum()),
    }
    if finite.empty:
        stats.update(
            {
                "mean": None,
                "median": None,
                "std": None,
                "min": None,
                "max": None,
                "q1": None,
                "q3": None,
                "iqr": None,
                "zeros_count": 0,
                "negative_count": 0,
            }
        )
        return stats

    q1 = _safe_float(finite.quantile(0.25))
    q2 = _safe_float(finite.quantile(0.50))
    q3 = _safe_float(finite.quantile(0.75))
    stats.update(
        {
            "mean": _safe_float(finite.mean()),
            "median": q2,
            "std": _safe_float(finite.std(ddof=1)) if len(finite) > 1 else None,
            "min": _safe_float(finite.min()),
            "max": _safe_float(finite.max()),
            "q1": q1,
            "q3": q3,
            "iqr": _safe_float(q3 - q1) if q1 is not None and q3 is not None else None,
            "zeros_count": int((finite == 0).sum()),
            "negative_count": int((finite < 0).sum()),
        }
    )
    return stats


def _datetime_stats(series: pd.Series) -> dict[str, Any]:
    parsed = _to_datetime(series)
    valid = parsed.dropna()
    parse_failures = max(0, int(parsed.isna().sum()) - int(series.isna().sum()))
    stats: dict[str, Any] = {
        "parse_failures": parse_failures,
        "min": None,
        "max": None,
        "range_days": None,
        "timezone": "UTC",
    }
    if not valid.empty:
        minimum = valid.min()
        maximum = valid.max()
        stats["min"] = minimum.isoformat()
        stats["max"] = maximum.isoformat()
        stats["range_days"] = _safe_float((maximum - minimum).total_seconds() / 86400.0)
    return stats


def _boolean_stats(series: pd.Series) -> dict[str, Any]:
    converted = _boolean_series(series)
    valid = converted.dropna()
    true_count = int((valid == True).sum())  # noqa: E712 - nullable boolean clarity
    false_count = int((valid == False).sum())  # noqa: E712
    parse_failures = max(0, int(converted.isna().sum()) - int(series.isna().sum()))
    total_valid = true_count + false_count
    return {
        "true_count": true_count,
        "false_count": false_count,
        "true_percentage": _percentage(true_count, total_valid),
        "false_percentage": _percentage(false_count, total_valid),
        "parse_failures": parse_failures,
    }


def _short_value(value: Any, limit: int = 200) -> tuple[str, bool]:
    text = str(value)
    return text[:limit], len(text) > limit


def _categorical_stats(
    series: pd.Series,
    *,
    top_n: int,
    redact: bool,
    total_records: int,
) -> dict[str, Any]:
    non_null = series.dropna()
    non_null_count = int(non_null.shape[0])
    unique_count = int(series.nunique(dropna=True))
    stats: dict[str, Any] = {
        "top_values": [],
        "most_frequent": None,
        "values_redacted": False,
        "cardinality_ratio": (
            round(unique_count / non_null_count, 4) if non_null_count else None
        ),
    }
    if non_null_count == 0:
        return stats

    if redact:
        stats.update(
            {
                "top_values": [
                    {
                        "value": "[redacted]",
                        "count": non_null_count,
                        "percentage": _percentage(non_null_count, total_records),
                        "truncated": False,
                    }
                ],
                "most_frequent": {
                    "value": "[redacted]",
                    "count": non_null_count,
                    "percentage": _percentage(non_null_count, total_records),
                },
                "values_redacted": True,
            }
        )
        return stats

    counts = non_null.astype(str).value_counts(dropna=True).head(top_n)
    top_values = []
    for value, count in counts.items():
        text, truncated = _short_value(value)
        top_values.append(
            {
                "value": text,
                "count": int(count),
                "percentage": _percentage(int(count), total_records),
                "truncated": truncated,
            }
        )
    stats["top_values"] = top_values
    if top_values:
        stats["most_frequent"] = {
            "value": top_values[0]["value"],
            "count": top_values[0]["count"],
            "percentage": top_values[0]["percentage"],
        }
    return stats


def _column_statistics(
    df: pd.DataFrame,
    schema: list[dict],
    sensitive_by_column: dict[str, dict],
) -> list[dict[str, Any]]:
    schema_by_name = {str(item["name"]): item for item in schema}
    total_records = len(df)
    top_n = max(1, settings.ASDE_PROFILE_TOP_VALUES)
    statistics: list[dict[str, Any]] = []

    for position, column in enumerate(df.columns):
        column_name = str(column)
        series = df[column]
        item = schema_by_name.get(column_name, {})
        data_type = item.get("inferred_type") or infer_series_type(series)
        stats = _common_column_stats(
            series,
            column=column_name,
            position=position,
            data_type=data_type,
            total_records=total_records,
        )

        sensitive_item = sensitive_by_column.get(column_name)
        redact = bool(sensitive_item and sensitive_item.get("values_redacted_in_profile"))
        if sensitive_item:
            stats["sensitive"] = {
                "inferred_classifications": sensitive_item.get(
                    "inferred_classifications", []
                ),
                "detected_entity_types": sorted(
                    {
                        entity["entity_type"]
                        for entity in sensitive_item.get("detected_entities", [])
                    }
                ),
                "requires_manual_review": True,
                "values_redacted_in_profile": redact,
            }

        if data_type in {TYPE_INTEGER, TYPE_FLOAT}:
            if redact:
                # Direct numeric identifiers (customer numbers, account IDs)
                # should not leak their range or central tendency. Keep only
                # missingness/cardinality and mark the suppression explicitly.
                stats["values_redacted"] = True
            else:
                stats.update(_numeric_stats(series))
        elif data_type == TYPE_DATETIME:
            stats.update(_datetime_stats(series))
        elif data_type == TYPE_BOOLEAN:
            stats.update(_boolean_stats(series))
        elif data_type in {TYPE_CATEGORICAL, TYPE_STRING}:
            stats.update(
                _categorical_stats(
                    series,
                    top_n=top_n,
                    redact=redact,
                    total_records=total_records,
                )
            )
        # TYPE_UNKNOWN has common missing/unique statistics only.

        statistics.append(stats)
    return statistics


def _quality_report(
    df: pd.DataFrame,
    *,
    duplicate_count: int,
    non_finite_count: int,
    sensitive_analysis: dict[str, Any],
) -> dict[str, Any]:
    rows, columns = df.shape
    total_cells = int(rows * columns)
    missing_by_column = df.isna().sum()
    missing_cells = int(missing_by_column.sum())
    columns_with_missing = [
        {
            "column": str(column),
            "missing_count": int(count),
            "missing_percentage": _percentage(int(count), rows),
        }
        for column, count in missing_by_column.items()
        if int(count) > 0
    ]
    columns_with_missing.sort(key=lambda item: item["missing_count"], reverse=True)

    empty_columns = [
        str(column)
        for column in df.columns
        if int(df[column].isna().sum()) == rows
    ]
    constant_columns = [
        str(column)
        for column in df.columns
        if int(df[column].notna().sum()) > 1 and int(df[column].nunique(dropna=True)) <= 1
    ]
    completeness = _percentage(total_cells - missing_cells, total_cells)
    duplicate_percentage = _percentage(duplicate_count, rows)

    findings: list[dict[str, str]] = []
    if missing_cells:
        severity = "warning" if completeness is not None and completeness < 80 else "info"
        findings.append(
            {
                "code": "missing_values",
                "severity": severity,
                "message": f"{missing_cells} of {total_cells} cells are missing.",
            }
        )
    if duplicate_count:
        findings.append(
            {
                "code": "duplicate_records",
                "severity": "warning",
                "message": f"{duplicate_count} duplicate record(s) were detected.",
            }
        )
    if empty_columns:
        findings.append(
            {
                "code": "empty_columns",
                "severity": "warning",
                "message": f"{len(empty_columns)} column(s) contain only missing values.",
            }
        )
    if constant_columns:
        findings.append(
            {
                "code": "constant_columns",
                "severity": "info",
                "message": f"{len(constant_columns)} column(s) have a single non-null value.",
            }
        )
    if non_finite_count:
        findings.append(
            {
                "code": "non_finite_numeric_values",
                "severity": "warning",
                "message": f"{non_finite_count} non-finite numeric value(s) were found.",
            }
        )
    if sensitive_analysis.get("manual_review_columns"):
        findings.append(
            {
                "code": "sensitive_data_candidates",
                "severity": "warning",
                "message": (
                    "Potential identifiers or sensitive columns were flagged for "
                    "manual review. This is not an anonymisation guarantee."
                ),
            }
        )

    return {
        "total_cells": total_cells,
        "missing_cells": missing_cells,
        "missing_percentage": _percentage(missing_cells, total_cells),
        "completeness_percentage": completeness,
        "rows_with_missing": int(df.isna().any(axis=1).sum()),
        "columns_with_missing": columns_with_missing,
        "empty_columns": empty_columns,
        "constant_columns": constant_columns,
        "duplicate_record_count": duplicate_count,
        "duplicate_percentage": duplicate_percentage,
        "non_finite_numeric_values": non_finite_count,
        "findings": findings,
    }


def _count_non_finite(df: pd.DataFrame) -> int:
    total = 0
    for column in df.columns:
        if pdtypes.is_numeric_dtype(df[column].dtype):
            numeric = pd.to_numeric(df[column], errors="coerce").astype("float64")
            total += int(np.isinf(numeric).sum())
    return total


def _empty_sensitive_result(error: bool = False) -> dict[str, Any]:
    from apps.profiling.services.sensitive import DISCLAIMER

    return {
        "method": empty_sensitive_method(error=error),
        "columns": [],
        "manual_review_columns": [],
        "detected_entity_types": [],
        "disclaimer": DISCLAIMER,
        "limitations": ["Sensitive-data analysis was unavailable for this run."],
        "analysis_error": "Sensitive-data analysis was unavailable." if error else None,
    }


def _mark_failed(dataset: Dataset, message: str) -> None:
    try:
        dataset.profile_status = Dataset.ProfileStatus.FAILED
        dataset.profile_error = message
        dataset.save(update_fields=["profile_status", "profile_error", "updated_at"])
    except Exception:  # pragma: no cover - database failure during error handling
        logger.exception("Unable to persist profiling failure for dataset %s", dataset.id)


def create_profile_report(
    dataset: Dataset,
    *,
    pii_client=None,
) -> ProfilingReport:
    """Generate and persist a profiling report for a validated dataset."""
    if dataset.status != Dataset.Status.VALIDATED:
        raise ProfilingError("Dataset must be validated successfully before profiling.")

    dataset.profile_status = Dataset.ProfileStatus.PROFILING
    dataset.profile_error = ""
    dataset.save(update_fields=["profile_status", "profile_error", "updated_at"])

    started = time.perf_counter()
    try:
        with dataset.file.open("rb") as handle:
            df = load_csv_dataframe(
                handle,
                max_records=settings.ASDE_MAX_DATASET_RECORDS,
                max_columns=settings.ASDE_MAX_DATASET_COLUMNS,
                max_cells=settings.ASDE_MAX_DATASET_CELLS,
            )
        if df.empty or len(df.columns) == 0:
            raise ProfilingError("Dataset has no records to profile.")

        schema = infer_dataframe_schema(df)
        try:
            sensitive_analysis = analyze_sensitive_data(df, client=pii_client)
        except SensitiveAnalysisUnavailable as exc:
            raise ProfilingError(
                "Sensitive-data analysis is unavailable and regex fallback is disabled."
            ) from exc
        except Exception as exc:
            # Third-party analyzer messages can contain source text; log only
            # the exception class and keep profiling alive.
            logger.warning(
                "Sensitive-data analysis failed for dataset %s (%s).",
                dataset.id,
                exc.__class__.__name__,
            )
            sensitive_analysis = _empty_sensitive_result(error=True)

        duplicate_count = int(df.duplicated(keep="first").sum())
        non_finite_count = _count_non_finite(df)
        sensitive_by_column = sensitive_columns_by_name(sensitive_analysis)
        column_statistics = _column_statistics(df, schema, sensitive_by_column)
        quality = _quality_report(
            df,
            duplicate_count=duplicate_count,
            non_finite_count=non_finite_count,
            sensitive_analysis=sensitive_analysis,
        )
        type_counts = Counter(item["inferred_type"] for item in schema)
        total_records = len(df)
        total_columns = len(df.columns)
        missing_cells = int(df.isna().sum().sum())
        total_cells = total_records * total_columns
        memory_usage = int(df.memory_usage(deep=True).sum())
        summary = {
            "total_records": total_records,
            "total_columns": total_columns,
            "duplicate_record_count": duplicate_count,
            "duplicate_percentage": _percentage(duplicate_count, total_records),
            "total_missing_values": missing_cells,
            "missing_value_percentage": _percentage(missing_cells, total_cells),
            "rows_with_missing": int(df.isna().any(axis=1).sum()),
            "memory_usage_bytes": memory_usage,
            "memory_usage_human": _human_bytes(memory_usage),
            "file_size_bytes": dataset.file_size,
            "type_counts": dict(sorted(type_counts.items())),
            "numeric_columns": type_counts.get(TYPE_INTEGER, 0)
            + type_counts.get(TYPE_FLOAT, 0),
            "categorical_columns": type_counts.get(TYPE_CATEGORICAL, 0),
            "string_columns": type_counts.get(TYPE_STRING, 0),
            "datetime_columns": type_counts.get(TYPE_DATETIME, 0),
            "boolean_columns": type_counts.get(TYPE_BOOLEAN, 0),
            "unknown_columns": type_counts.get(TYPE_UNKNOWN, 0),
            "profiled_at": timezone.now().isoformat(),
            "engine_version": ENGINE_VERSION,
        }

        payload = {
            "summary": to_json_safe(summary),
            "column_statistics": to_json_safe(column_statistics),
            "quality_report": to_json_safe(quality),
            "sensitive_data": to_json_safe(sensitive_analysis),
            "schema": to_json_safe(schema),
        }
        duration_ms = max(0, int((time.perf_counter() - started) * 1000))

        with transaction.atomic():
            report = ProfilingReport.objects.create(
                dataset=dataset,
                summary=payload["summary"],
                column_statistics=payload["column_statistics"],
                quality_report=payload["quality_report"],
                sensitive_data=payload["sensitive_data"],
                engine_version=ENGINE_VERSION,
                duration_ms=duration_ms,
            )
            dataset.record_count = total_records
            dataset.column_count = total_columns
            dataset.schema = payload["schema"]
            dataset.profile_status = Dataset.ProfileStatus.COMPLETED
            dataset.profile_error = ""
            dataset.save(
                update_fields=[
                    "record_count",
                    "column_count",
                    "schema",
                    "profile_status",
                    "profile_error",
                    "updated_at",
                ]
            )
        return report
    except ProfilingError as exc:
        _mark_failed(dataset, str(exc))
        raise
    except DataFrameLoadError as exc:
        _mark_failed(dataset, exc.message)
        raise ProfilingError(exc.message) from exc
    except Exception as exc:
        logger.exception("Profiling failed for dataset %s", dataset.id)
        message = "Profiling failed. The dataset may contain unsupported values."
        _mark_failed(dataset, message)
        raise ProfilingError(message) from exc

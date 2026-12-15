"""Conservative column type inference for CSV datasets.

The inferred type is used for both the stored dataset schema and profiling.
It intentionally favours avoiding false positives over aggressive conversion.
"""

from __future__ import annotations

from typing import Any

import pandas as pd
from pandas.api import types as pdtypes

TYPE_INTEGER = "integer"
TYPE_FLOAT = "float"
TYPE_BOOLEAN = "boolean"
TYPE_DATETIME = "datetime"
TYPE_CATEGORICAL = "categorical"
TYPE_STRING = "string"
TYPE_UNKNOWN = "unknown"

_BOOLEAN_TOKENS = {"true", "false", "yes", "no", "y", "n", "t", "f"}
_DATE_HINT = r"[-/:]"


def _looks_like_datetime(values: pd.Series) -> bool:
    sample = values.dropna().astype(str).head(200)
    if sample.empty or not sample.str.contains(_DATE_HINT, regex=True).any():
        return False
    try:
        parsed = pd.to_datetime(sample, errors="coerce", utc=True, format="mixed")
    except (TypeError, ValueError):
        return False
    return bool(parsed.notna().mean() >= 0.95)


def infer_series_type(series: pd.Series) -> str:
    """Infer a stable, human-readable type for a pandas Series."""
    non_null = series.dropna()
    if non_null.empty:
        return TYPE_UNKNOWN

    dtype = series.dtype
    if pdtypes.is_bool_dtype(dtype):
        return TYPE_BOOLEAN
    if pdtypes.is_integer_dtype(dtype):
        return TYPE_INTEGER
    if pdtypes.is_float_dtype(dtype):
        return TYPE_FLOAT
    if pdtypes.is_datetime64_any_dtype(dtype):
        return TYPE_DATETIME

    if pdtypes.is_object_dtype(dtype) or pdtypes.is_string_dtype(dtype):
        values = series.dropna()
        normalized = {str(value).strip().casefold() for value in values.unique()}
        if normalized and normalized <= _BOOLEAN_TOKENS:
            return TYPE_BOOLEAN
        if _looks_like_datetime(values):
            return TYPE_DATETIME

        unique_count = int(values.nunique(dropna=True))
        value_count = int(values.shape[0])
        if unique_count <= 50 or (value_count and unique_count / value_count <= 0.2):
            return TYPE_CATEGORICAL
        return TYPE_STRING

    return TYPE_STRING


def infer_dataframe_schema(df: pd.DataFrame) -> list[dict[str, Any]]:
    """Return a JSON-safe ordered schema for a DataFrame."""
    schema: list[dict[str, Any]] = []
    for position, column in enumerate(df.columns):
        series = df[column]
        schema.append(
            {
                "name": str(column),
                "position": position,
                "inferred_type": infer_series_type(series),
                "nullable": bool(series.isna().any()),
            }
        )
    return schema

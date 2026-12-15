"""Convert profiling values to strict JSON-safe Python objects."""

from __future__ import annotations

import math
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Any

import numpy as np
import pandas as pd

_MAX_DEPTH = 30


def _finite_float(value: Any) -> float | None:
    number = float(value)
    return number if math.isfinite(number) else None


def to_json_safe(value: Any, _depth: int = 0) -> Any:
    """Recursively convert pandas/NumPy values for PostgreSQL JSONField.

    Non-finite floats (NaN, +inf, -inf), NaT and pandas NA become ``None``.
    Timestamps and dates become ISO-8601 strings.
    """
    if _depth > _MAX_DEPTH:
        return "[max-depth-exceeded]"

    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return _finite_float(value)

    if value is pd.NA or value is pd.NaT:
        return None
    if isinstance(value, np.bool_):
        return bool(value)
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.floating):
        return _finite_float(value)
    if isinstance(value, np.datetime64):
        timestamp = pd.Timestamp(value)
        return None if pd.isna(timestamp) else timestamp.isoformat()
    if isinstance(value, pd.Timestamp):
        return None if pd.isna(value) else value.isoformat()
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return _finite_float(value) if value.is_finite() else None
    if isinstance(value, (np.timedelta64, pd.Timedelta, timedelta)):
        try:
            return pd.Timedelta(value).total_seconds()
        except (TypeError, ValueError):
            return str(value)

    if isinstance(value, dict):
        return {
            str(key): to_json_safe(item, _depth + 1) for key, item in value.items()
        }
    if isinstance(value, (list, tuple, set, np.ndarray, pd.Series, pd.Index)):
        if isinstance(value, np.ndarray) and value.ndim == 0:
            return to_json_safe(value.item(), _depth + 1)
        return [to_json_safe(item, _depth + 1) for item in value]

    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass

    if hasattr(value, "item"):
        try:
            return to_json_safe(value.item(), _depth + 1)
        except (TypeError, ValueError):
            pass
    return str(value)

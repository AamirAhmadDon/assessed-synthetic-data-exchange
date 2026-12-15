"""Safe CSV loading helpers with explicit size/row/column limits."""

from __future__ import annotations

from typing import BinaryIO

import pandas as pd


class DataFrameLoadError(Exception):
    """Raised when a CSV cannot be loaded within configured limits."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(message)


def load_csv_dataframe(
    file_obj: BinaryIO,
    *,
    max_records: int,
    max_columns: int,
    max_cells: int | None = None,
    encoding: str = "utf-8-sig",
) -> pd.DataFrame:
    """Load at most ``max_records + 1`` rows into memory.

    Validation happens before profiling, so this is a defence-in-depth limit
    rather than the primary malformed-CSV check.
    """
    file_obj.seek(0)
    try:
        df = pd.read_csv(
            file_obj,
            encoding=encoding,
            low_memory=False,
            nrows=max_records + 1,
        )
    except (UnicodeDecodeError, pd.errors.ParserError, ValueError) as exc:
        raise DataFrameLoadError(
            "csv_read_failed",
            "The CSV file could not be parsed for profiling.",
        ) from exc

    if len(df) > max_records:
        raise DataFrameLoadError(
            "too_many_records",
            f"Dataset exceeds the configured limit of {max_records} records.",
        )
    if len(df.columns) > max_columns:
        raise DataFrameLoadError(
            "too_many_columns",
            f"Dataset exceeds the configured limit of {max_columns} columns.",
        )
    if max_cells is not None and len(df) * len(df.columns) > max_cells:
        raise DataFrameLoadError(
            "too_many_cells",
            f"Dataset exceeds the configured limit of {max_cells} cells.",
        )
    return df


def load_csv_sample(
    file_obj: BinaryIO,
    *,
    rows: int,
    encoding: str = "utf-8-sig",
) -> pd.DataFrame:
    """Load a bounded sample for schema inference."""
    file_obj.seek(0)
    return pd.read_csv(
        file_obj,
        encoding=encoding,
        low_memory=False,
        nrows=rows,
    )

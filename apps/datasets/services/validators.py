"""CSV structural validation.

Validation is streaming and read-only: the original uploaded file is never
modified. The service returns a structured result or raises
``DatasetValidationError`` with machine-readable issues.
"""

from __future__ import annotations

import codecs
import csv
import io
import logging
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

import pandas as pd

from apps.datasets.services.loader import load_csv_sample
from apps.datasets.services.schema import infer_dataframe_schema

logger = logging.getLogger(__name__)

MAX_ISSUES = 50
MAX_HEADER_LENGTH = 255


@dataclass(frozen=True, slots=True)
class ValidationIssue:
    """A single, structured reason why a CSV was rejected."""

    code: str
    message: str
    row_number: int | None = None
    column: str | None = None

    def as_dict(self) -> dict:
        data: dict = {"code": self.code, "message": self.message}
        if self.row_number is not None:
            data["row_number"] = self.row_number
        if self.column is not None:
            data["column"] = self.column
        return data


class DatasetValidationError(Exception):
    """Raised when a CSV fails structural or schema validation."""

    def __init__(self, issues: list[ValidationIssue]) -> None:
        if not issues:
            issues = [ValidationIssue("dataset_invalid", "Dataset validation failed.")]
        self.issues = issues
        super().__init__("; ".join(issue.message for issue in issues))

    @property
    def issue_dicts(self) -> list[dict]:
        return [issue.as_dict() for issue in self.issues]


@dataclass(frozen=True, slots=True)
class CSVValidationResult:
    """Metadata produced by a successful validation pass."""

    record_count: int
    column_count: int
    schema: list[dict]
    encoding: str
    has_utf8_bom: bool
    delimiter: str
    file_size: int
    blank_line_count: int


def _human_size(size: int) -> str:
    if size >= 1024 * 1024:
        return f"{size / (1024 * 1024):.0f} MB"
    if size >= 1024:
        return f"{size / 1024:.0f} KB"
    return f"{size} bytes"


def _measure_size(file_factory: Callable[[], BinaryIO]) -> int:
    with file_factory() as handle:
        handle.seek(0, io.SEEK_END)
        return int(handle.tell())


def _has_utf8_bom(file_factory: Callable[[], BinaryIO]) -> bool:
    with file_factory() as handle:
        return handle.read(3) == codecs.BOM_UTF8


def _failure(code: str, message: str, **kwargs) -> DatasetValidationError:
    return DatasetValidationError([ValidationIssue(code, message, **kwargs)])


def validate_csv_file(
    file_factory: Callable[[], BinaryIO],
    *,
    original_filename: str,
    size: int | None,
    max_size: int,
    max_records: int,
    max_columns: int,
    max_cells: int,
    sample_rows: int,
    max_issues: int = MAX_ISSUES,
) -> CSVValidationResult:
    """Validate a CSV and return ingestion metadata.

    ``file_factory`` must return a fresh read-only binary handle each time it is
    called, which keeps validation compatible with local and remote storage.
    """
    if Path(original_filename).suffix.lower() != ".csv":
        raise _failure(
            "unsupported_format",
            "Only .csv files are supported.",
        )

    try:
        file_size = size if size is not None else _measure_size(file_factory)
        has_bom = _has_utf8_bom(file_factory)
    except OSError as exc:
        logger.warning("Unable to read dataset for validation: %s", exc)
        raise _failure("unreadable_file", "The uploaded file could not be read.") from exc

    if file_size <= 0:
        raise _failure("empty_file", "The uploaded file is empty.")
    if file_size > max_size:
        raise _failure(
            "file_too_large",
            f"File size {_human_size(file_size)} exceeds the maximum of {_human_size(max_size)}.",
        )

    header: list[str] = []
    issues: list[ValidationIssue] = []
    record_count = 0
    non_empty_records = 0
    blank_line_count = 0
    max_line_seen = 0

    try:
        with file_factory() as raw:
            text = io.TextIOWrapper(raw, encoding="utf-8-sig", newline="")
            try:
                reader = csv.reader(text, delimiter=",", strict=True)
                try:
                    header = next(reader)
                except StopIteration as exc:
                    raise _failure("empty_file", "The uploaded file contains no header row.") from exc
                except csv.Error as exc:
                    raise _failure(
                        "malformed_csv",
                        "The CSV header is malformed.",
                    ) from exc

                if not header or all(not str(name).strip() for name in header):
                    raise _failure(
                        "empty_header",
                        "The CSV must contain a non-empty header row.",
                    )

                max_line_seen = reader.line_num
                header_issues = _validate_header(
                    header,
                    max_columns=max_columns,
                    max_issues=max_issues,
                )
                if header_issues:
                    raise DatasetValidationError(header_issues)

                try:
                    for row in reader:
                        max_line_seen = reader.line_num
                        if not row:
                            blank_line_count += 1
                            continue
                        if len(row) != len(header):
                            issues.append(
                                ValidationIssue(
                                    "inconsistent_column_count",
                                    (
                                        f"Row has {len(row)} field(s), but the header has "
                                        f"{len(header)}."
                                    ),
                                    row_number=reader.line_num,
                                )
                            )
                            break
                        if any("\x00" in str(cell) for cell in row):
                            issues.append(
                                ValidationIssue(
                                    "nul_byte",
                                    "The CSV contains a NUL byte and is not a valid text file.",
                                    row_number=reader.line_num,
                                )
                            )
                            break
                        record_count += 1
                        if any(str(cell).strip() for cell in row):
                            non_empty_records += 1
                        if record_count > max_records:
                            issues.append(
                                ValidationIssue(
                                    "too_many_records",
                                    f"Dataset exceeds the configured limit of {max_records} records.",
                                    row_number=reader.line_num,
                                )
                            )
                            break
                        if len(issues) >= max_issues:
                            break
                except csv.Error as exc:
                    issues.append(
                        ValidationIssue(
                            "malformed_csv",
                            "The CSV contains malformed quoting or delimiters.",
                            row_number=reader.line_num or max_line_seen,
                        )
                    )
            except UnicodeDecodeError as exc:
                raise _failure(
                    "invalid_encoding",
                    "The file must be UTF-8 encoded (an optional UTF-8 BOM is allowed).",
                ) from exc
            finally:
                text.close()
    except UnicodeDecodeError as exc:
        raise _failure(
            "invalid_encoding",
            "The file must be UTF-8 encoded (an optional UTF-8 BOM is allowed).",
        ) from exc
    except OSError as exc:
        logger.warning("Unable to stream dataset for validation: %s", exc)
        raise _failure("unreadable_file", "The uploaded file could not be read.") from exc

    if issues:
        raise DatasetValidationError(issues)
    if record_count == 0 or non_empty_records == 0:
        raise _failure(
            "no_records",
            "The dataset must contain at least one non-empty data record.",
            row_number=max_line_seen or 1,
        )
    if record_count * len(header) > max_cells:
        raise _failure(
            "too_many_cells",
            f"Dataset exceeds the configured limit of {max_cells} cells.",
        )

    try:
        with file_factory() as raw:
            sample = load_csv_sample(raw, rows=sample_rows)
    except (OSError, UnicodeDecodeError, pd.errors.ParserError, ValueError) as exc:
        logger.exception("Schema inference failed for %s", original_filename)
        raise _failure(
            "schema_inference_failed",
            "The dataset schema could not be inferred.",
        ) from exc

    if len(sample.columns) != len(header):
        raise _failure(
            "schema_mismatch",
            "The parsed schema does not match the CSV header.",
        )

    schema = infer_dataframe_schema(sample)
    return CSVValidationResult(
        record_count=record_count,
        column_count=len(header),
        schema=schema,
        encoding="utf-8",
        has_utf8_bom=has_bom,
        delimiter=",",
        file_size=file_size,
        blank_line_count=blank_line_count,
    )


def _validate_header(
    header: list[str],
    *,
    max_columns: int,
    max_issues: int,
) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    if len(header) > max_columns:
        issues.append(
            ValidationIssue(
                "too_many_columns",
                f"Dataset exceeds the configured limit of {max_columns} columns.",
                row_number=1,
            )
        )
        return issues

    seen: dict[str, tuple[int, str]] = {}
    for index, raw_name in enumerate(header, start=1):
        name = str(raw_name)
        if "\x00" in name:
            issues.append(
                ValidationIssue(
                    "nul_byte",
                    "The CSV header contains a NUL byte.",
                    row_number=1,
                    column=name,
                )
            )
            continue
        if not name.strip():
            issues.append(
                ValidationIssue(
                    "empty_column_name",
                    f"Column at position {index} has an empty name.",
                    row_number=1,
                )
            )
            continue
        if len(name) > MAX_HEADER_LENGTH:
            issues.append(
                ValidationIssue(
                    "column_name_too_long",
                    f"Column at position {index} exceeds {MAX_HEADER_LENGTH} characters.",
                    row_number=1,
                    column=name[:MAX_HEADER_LENGTH],
                )
            )
            continue
        normalized = name.strip().casefold()
        if normalized in seen:
            previous_index, previous_name = seen[normalized]
            issues.append(
                ValidationIssue(
                    "duplicate_column_name",
                    (
                        f"Duplicate column name {name!r}; it matches column "
                        f"{previous_index} ({previous_name!r})."
                    ),
                    row_number=1,
                    column=name,
                )
            )
        else:
            seen[normalized] = (index, name)
        if len(issues) >= max_issues:
            break
    return issues

"""SDV-backed synthetic tabular generation command.

The module imports only the standard library eagerly. Pandas and SDV are loaded
inside :func:`generate` so that unrelated worker commands (for example
``capabilities``) do not pay the import cost.

The worker receives server-controlled filesystem paths, never dataset values on
the command line. Its response contains aggregate generation metadata only:
column names, SDV sdtypes, counts and versions. SDV's full metadata is
deliberately not returned because it can include real category values.
"""

from __future__ import annotations

import csv
import importlib.metadata as package_metadata
import platform
import random
from pathlib import Path
from typing import Any

from workers.ml.protocol import WorkerError

_SUPPORTED_MODELS = {"gaussian_copula", "ctgan"}
_CTGAN_OPTIONS = {"epochs", "batch_size"}
_MAX_WARNINGS = 100


def _require_mapping(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise WorkerError("invalid_request", "Generation payload must be a JSON object.")
    return payload


def _require_string(payload: dict[str, Any], key: str) -> str:
    value = payload.get(key)
    if not isinstance(value, str) or not value.strip():
        raise WorkerError("invalid_request", f"'{key}' must be a non-empty string.")
    return value.strip()


def _require_int(
    payload: dict[str, Any],
    key: str,
    *,
    minimum: int,
    maximum: int | None = None,
) -> int:
    value = payload.get(key)
    if isinstance(value, bool) or not isinstance(value, int):
        raise WorkerError("invalid_request", f"'{key}' must be an integer.")
    if value < minimum:
        raise WorkerError("invalid_request", f"'{key}' must be at least {minimum}.")
    if maximum is not None and value > maximum:
        raise WorkerError("invalid_request", f"'{key}' exceeds the configured limit.")
    return value


def _package_version(name: str) -> str | None:
    try:
        return package_metadata.version(name)
    except package_metadata.PackageNotFoundError:
        return None


def _version_summary() -> dict[str, str | None]:
    return {
        "sdv_version": _package_version("sdv"),
        "ctgan_version": _package_version("ctgan"),
        "pandas_version": _package_version("pandas"),
        "python_version": platform.python_version(),
    }


def _safe_warning(prefix: str, column: str | None = None) -> str:
    if column is None:
        return prefix
    cleaned = str(column).replace("\r", " ").replace("\n", " ")[:200]
    return f"{prefix}:{cleaned}"


def _high_cardinality_warnings(frame) -> list[str]:
    warnings: list[str] = []
    for column in frame.columns:
        series = frame[column]
        non_null = int(series.notna().sum())
        if non_null == 0:
            warnings.append(_safe_warning("all_null_column", str(column)))
            continue
        unique = int(series.nunique(dropna=True))
        if unique <= 1:
            warnings.append(_safe_warning("constant_column", str(column)))
        if unique > 20 and unique / non_null > 0.5:
            warnings.append(_safe_warning("high_cardinality_text", str(column)))
    return warnings


def _extract_sdtypes(metadata, columns: list[str]) -> dict[str, str]:
    """Return only column sdtypes, never the full SDV metadata document."""
    table = metadata.tables.get("data", {})
    column_metadata = table.get("columns", {}) if isinstance(table, dict) else {}
    sdtypes: dict[str, str] = {}
    for column in columns:
        entry = column_metadata.get(column)
        sdtype = entry.get("sdtype") if isinstance(entry, dict) else None
        sdtypes[column] = str(sdtype) if isinstance(sdtype, str) else "unknown"
    return sdtypes


def _read_input(input_path: Path, *, max_input_bytes: int, max_columns: int):
    import pandas as pd

    try:
        size = input_path.stat().st_size
    except OSError as exc:
        raise WorkerError("input_unreadable", "The input CSV could not be read.") from exc
    if size <= 0:
        raise WorkerError("invalid_input", "The input CSV is empty.")
    if size > max_input_bytes:
        raise WorkerError("input_too_large", "The input CSV exceeds the configured limit.")

    try:
        frame = pd.read_csv(input_path, encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError, pd.errors.ParserError, pd.errors.EmptyDataError, ValueError) as exc:
        raise WorkerError("invalid_input", "The input CSV could not be parsed.") from exc

    if frame.shape[1] <= 0:
        raise WorkerError("invalid_input", "The input CSV has no columns.")
    if frame.shape[1] > max_columns:
        raise WorkerError("input_too_large", "The input CSV exceeds the column limit.")
    if len(frame) <= 0:
        raise WorkerError("invalid_input", "The input CSV has no data rows.")
    return frame


def _validate_config(
    model_type: str,
    config: Any,
    *,
    max_epochs: int,
    min_batch_size: int,
    max_batch_size: int,
) -> dict[str, int]:
    if config is None:
        config = {}
    if not isinstance(config, dict):
        raise WorkerError("invalid_config", "'config' must be a JSON object.")

    if model_type == "gaussian_copula":
        if config:
            raise WorkerError(
                "invalid_config",
                "Gaussian Copula does not accept model configuration.",
            )
        return {}

    unknown = sorted(set(config) - _CTGAN_OPTIONS)
    if unknown:
        raise WorkerError("invalid_config", "Unknown CTGAN configuration option(s).")
    epochs = config.get("epochs", 100)
    batch_size = config.get("batch_size", 500)
    if isinstance(epochs, bool) or not isinstance(epochs, int):
        raise WorkerError("invalid_config", "'epochs' must be an integer.")
    if not 1 <= epochs <= max_epochs:
        raise WorkerError("invalid_config", "'epochs' exceeds the configured limit.")
    if (
        isinstance(batch_size, bool)
        or not isinstance(batch_size, int)
        or batch_size < min_batch_size
        or batch_size > max_batch_size
        or batch_size % 10 != 0
    ):
        raise WorkerError(
            "invalid_config",
            "'batch_size' is outside the configured range or is not a multiple of 10.",
        )
    return {"epochs": epochs, "batch_size": batch_size}


def _write_output(frame, output_path: Path) -> None:
    try:
        frame.to_csv(
            output_path,
            index=False,
            encoding="utf-8",
            lineterminator="\n",
        )
    except OSError as exc:
        raise WorkerError("output_unwritable", "The generated CSV could not be written.") from exc


def _verify_output(
    output_path: Path,
    *,
    columns: list[str],
    row_count: int,
    max_output_bytes: int,
) -> None:
    try:
        size = output_path.stat().st_size
    except OSError as exc:
        raise WorkerError("output_missing", "The generated CSV was not written.") from exc
    if size <= 0:
        raise WorkerError("output_empty", "The generated CSV is empty.")
    if size > max_output_bytes:
        raise WorkerError("output_too_large", "The generated CSV exceeds the output limit.")

    try:
        with output_path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.reader(handle, delimiter=",", strict=True)
            header = next(reader, None)
            if header != columns:
                raise WorkerError(
                    "output_invalid",
                    "The generated CSV does not preserve the source columns.",
                )
            seen = 0
            for row in reader:
                if not row:
                    continue
                if len(row) != len(columns):
                    raise WorkerError(
                        "output_invalid",
                        "The generated CSV contains an inconsistent row.",
                    )
                if any("\x00" in cell for cell in row):
                    raise WorkerError(
                        "output_invalid",
                        "The generated CSV contains a NUL byte.",
                    )
                seen += 1
                if seen > row_count:
                    raise WorkerError(
                        "output_invalid",
                        "The generated CSV contains too many rows.",
                    )
    except UnicodeDecodeError as exc:
        raise WorkerError("output_invalid", "The generated CSV is not valid UTF-8.") from exc
    except csv.Error as exc:
        raise WorkerError("output_invalid", "The generated CSV is malformed.") from exc
    except OSError as exc:
        raise WorkerError("output_unreadable", "The generated CSV could not be read.") from exc

    if seen != row_count:
        raise WorkerError(
            "output_invalid",
            "The generated CSV does not contain the requested number of rows.",
        )


def generate(payload: dict[str, Any]) -> dict[str, Any]:
    """Train an SDV synthesizer and write a generated CSV to ``output_path``."""
    payload = _require_mapping(payload)

    input_path = Path(_require_string(payload, "input_path"))
    output_path = Path(_require_string(payload, "output_path"))
    if input_path.resolve() == output_path.resolve():
        raise WorkerError("invalid_request", "Input and output paths must differ.")
    if not input_path.is_file():
        raise WorkerError("input_unreadable", "The input CSV does not exist.")
    if not output_path.parent.is_dir():
        raise WorkerError("invalid_request", "The output directory does not exist.")
    if output_path.exists():
        raise WorkerError("invalid_request", "The output file already exists.")

    model_type = _require_string(payload, "model_type")
    if model_type not in _SUPPORTED_MODELS:
        raise WorkerError("unsupported_model", "The selected synthesis model is unsupported.")

    row_count = _require_int(payload, "row_count", minimum=1)
    random_seed = _require_int(payload, "random_seed", minimum=0, maximum=2**32 - 1)
    training_row_limit = _require_int(payload, "training_row_limit", minimum=1)
    max_output_rows = _require_int(payload, "max_output_rows", minimum=1)
    max_output_bytes = _require_int(payload, "max_output_bytes", minimum=1)
    max_input_bytes = _require_int(payload, "max_input_bytes", minimum=1)
    max_columns = _require_int(payload, "max_columns", minimum=1)
    max_epochs = _require_int(payload, "ctgan_max_epochs", minimum=1)
    min_batch_size = _require_int(payload, "ctgan_min_batch_size", minimum=1)
    max_batch_size = _require_int(payload, "ctgan_max_batch_size", minimum=1)
    if min_batch_size > max_batch_size:
        raise WorkerError("invalid_request", "The CTGAN batch-size limits are invalid.")
    if row_count > max_output_rows:
        raise WorkerError("invalid_request", "The requested row count exceeds the limit.")
    if training_row_limit > max_output_rows:
        raise WorkerError(
            "invalid_request",
            "The training row limit must not exceed the output row limit.",
        )
    config = _validate_config(
        model_type,
        payload.get("config", {}),
        max_epochs=max_epochs,
        min_batch_size=min_batch_size,
        max_batch_size=max_batch_size,
    )

    import numpy as np

    random.seed(random_seed)
    np.random.seed(random_seed)
    try:
        import torch

        torch.manual_seed(random_seed)
    except ImportError:  # pragma: no cover - CTGAN installs PyTorch in practice
        pass

    frame = _read_input(
        input_path,
        max_input_bytes=max_input_bytes,
        max_columns=max_columns,
    )
    source_columns = [str(column) for column in frame.columns]
    if len(set(source_columns)) != len(source_columns):
        raise WorkerError("invalid_input", "The input CSV has duplicate column names.")
    source_row_count = int(len(frame))

    all_null_columns = [
        column for column in frame.columns if int(frame[column].notna().sum()) == 0
    ]
    trainable_columns = [
        column for column in frame.columns if column not in all_null_columns
    ]
    if not trainable_columns:
        raise WorkerError(
            "invalid_input",
            "The input CSV contains no column with usable values.",
        )

    warnings = _high_cardinality_warnings(frame)
    training_frame = frame
    if source_row_count > training_row_limit:
        training_frame = frame.sample(
            n=training_row_limit,
            random_state=random_seed,
        ).reset_index(drop=True)
        warnings.append("training_rows_capped")

    if model_type == "ctgan" and len(training_frame) < 2:
        raise WorkerError(
            "insufficient_rows",
            "CTGAN requires at least two training rows.",
        )

    training_frame = training_frame[trainable_columns]
    training_row_count = int(len(training_frame))

    try:
        from sdv.metadata import Metadata
        from sdv.single_table import (
            CTGANSynthesizer,
            GaussianCopulaSynthesizer,
        )

        metadata = Metadata.detect_from_dataframes(
            {"data": training_frame},
            infer_keys=None,
        )
        if model_type == "gaussian_copula":
            synthesizer = GaussianCopulaSynthesizer(metadata)
        else:
            synthesizer = CTGANSynthesizer(metadata, **config)
        synthesizer.fit({"data": training_frame})
        sampled = synthesizer.sample(row_count)["data"]
    except Exception as exc:
        # Exception messages from pandas/SDV can contain source values, so only
        # the exception class is safe to describe.
        raise WorkerError(
            "generation_failed",
            f"The synthetic model could not be trained ({exc.__class__.__name__}).",
        ) from exc

    try:
        sampled = sampled[trainable_columns]
    except (KeyError, IndexError) as exc:
        raise WorkerError(
            "output_invalid",
            "The synthetic model did not produce the source columns.",
        ) from exc
    for column in all_null_columns:
        sampled[column] = None
    sampled = sampled[source_columns]
    if len(sampled) != row_count:
        raise WorkerError(
            "output_invalid",
            "The synthetic model did not produce the requested number of rows.",
        )

    sdtypes = _extract_sdtypes(metadata, trainable_columns)
    for column in all_null_columns:
        sdtypes[column] = "unknown"
    ordered_sdtypes = {column: sdtypes.get(column, "unknown") for column in source_columns}

    try:
        _write_output(sampled, output_path)
        _verify_output(
            output_path,
            columns=source_columns,
            row_count=row_count,
            max_output_bytes=max_output_bytes,
        )
    except Exception:
        try:
            output_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise

    return {
        "model_type": model_type,
        "random_seed": random_seed,
        "row_count": row_count,
        "column_count": len(source_columns),
        "columns": source_columns,
        "column_sdtypes": ordered_sdtypes,
        "source_row_count": source_row_count,
        "training_row_count": training_row_count,
        "warnings": warnings[:_MAX_WARNINGS],
        "engine": _version_summary(),
    }

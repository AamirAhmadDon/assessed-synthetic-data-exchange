"""Synthetic dataset generation orchestration.

The service owns the boundary between Django and the isolated worker:

1. verify the source dataset state and checksum;
2. copy the source into a private temporary workspace;
3. invoke the worker once with paths and limits only;
4. validate the worker's aggregate result and generated CSV;
5. persist the generated file with cleanup if persistence fails;
6. remove the temporary workspace on every outcome.

Dataset values never appear in the worker command line, logs or API errors.
"""

from __future__ import annotations

import csv
import hashlib
import logging
import secrets
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any

from django.conf import settings
from django.core.files import File

from apps.ml_worker.client import MLWorkerClient, MLWorkerResponse
from apps.ml_worker.exceptions import (
    MLWorkerCommandError,
    MLWorkerFailed,
    MLWorkerProtocolError,
    MLWorkerTimeout,
    MLWorkerUnavailable,
)
from apps.synthesis.exceptions import (
    SynthesisConflictError,
    SynthesisError,
    SynthesisFailedError,
    SynthesisRequestError,
    SynthesisTimeoutError,
    SynthesisUnavailableError,
)
from apps.synthesis.models import (
    SyntheticDataset,
    synthetic_dataset_upload_path,
)

logger = logging.getLogger(__name__)

_SUPPORTED_MODELS = {
    SyntheticDataset.ModelType.GAUSSIAN_COPULA,
    SyntheticDataset.ModelType.CTGAN,
}
_WARNING_PREFIXES = (
    "training_rows_capped",
    "high_cardinality_text",
    "all_null_column",
    "constant_column",
)
_SAFE_ENGINE_KEYS = (
    "sdv_version",
    "ctgan_version",
    "pandas_version",
    "python_version",
)
_MAX_WARNING_LENGTH = 260


def normalize_generation_config(
    model_type: str,
    config: dict[str, Any] | None,
) -> dict[str, int]:
    """Validate and expand an explicit model configuration.

    The API serializer performs the same validation for user-facing field
    errors, but the service repeats it so direct callers cannot bypass limits.
    """
    if model_type == SyntheticDataset.ModelType.GAUSSIAN_COPULA:
        if config:
            raise SynthesisRequestError(
                "Gaussian Copula does not accept model configuration."
            )
        return {}

    if model_type != SyntheticDataset.ModelType.CTGAN:
        raise SynthesisRequestError("The selected synthesis model is unsupported.")

    config = config or {}
    if not isinstance(config, dict):
        raise SynthesisRequestError("The model configuration must be a JSON object.")
    unknown = sorted(set(config) - {"epochs", "batch_size"})
    if unknown:
        raise SynthesisRequestError("The model configuration contains unknown options.")

    epochs = config.get("epochs", settings.ASDE_SYNTHESIS_CTGAN_DEFAULT_EPOCHS)
    batch_size = config.get(
        "batch_size",
        settings.ASDE_SYNTHESIS_CTGAN_DEFAULT_BATCH_SIZE,
    )
    if isinstance(epochs, bool) or not isinstance(epochs, int):
        raise SynthesisRequestError("'epochs' must be an integer.")
    if not 1 <= epochs <= settings.ASDE_SYNTHESIS_CTGAN_MAX_EPOCHS:
        raise SynthesisRequestError("'epochs' is outside the configured range.")
    if isinstance(batch_size, bool) or not isinstance(batch_size, int):
        raise SynthesisRequestError("'batch_size' must be an integer.")
    if not (
        settings.ASDE_SYNTHESIS_CTGAN_MIN_BATCH_SIZE
        <= batch_size
        <= settings.ASDE_SYNTHESIS_CTGAN_MAX_BATCH_SIZE
    ):
        raise SynthesisRequestError("'batch_size' is outside the configured range.")
    if batch_size % 10 != 0:
        raise SynthesisRequestError("'batch_size' must be a multiple of 10.")
    return {"epochs": epochs, "batch_size": batch_size}


def _source_columns(dataset) -> list[str]:
    columns: list[str] = []
    for entry in dataset.schema or []:
        if not isinstance(entry, dict):
            raise SynthesisConflictError("The source dataset schema is malformed.")
        name = entry.get("name")
        if not isinstance(name, str) or not name:
            raise SynthesisConflictError("The source dataset schema is incomplete.")
        columns.append(name)
    if not columns or len(set(columns)) != len(columns):
        raise SynthesisConflictError("The source dataset schema is incomplete.")
    if dataset.column_count is not None and len(columns) != dataset.column_count:
        raise SynthesisConflictError("The source dataset schema does not match its metadata.")
    return columns


def _hash_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _copy_source_to_workspace(dataset, destination: Path, *, max_bytes: int) -> tuple[str, int]:
    """Copy the stored source into a private file and return its digest/size."""
    digest = hashlib.sha256()
    total = 0
    try:
        with dataset.file.open("rb") as source, destination.open("wb") as target:
            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                total += len(chunk)
                if total > max_bytes:
                    raise SynthesisConflictError(
                        "The source dataset exceeds the configured synthesis input limit."
                    )
                digest.update(chunk)
                target.write(chunk)
    except SynthesisError:
        raise
    except (OSError, ValueError) as exc:
        logger.warning(
            "Source file unavailable for synthesis (dataset=%s, error=%s).",
            dataset.id,
            exc.__class__.__name__,
        )
        raise SynthesisConflictError(
            "The source dataset file could not be read."
        ) from exc

    if total <= 0:
        raise SynthesisConflictError("The source dataset file is empty.")
    return digest.hexdigest(), total


def _run_worker(
    client: MLWorkerClient,
    payload: dict[str, Any],
    *,
    dataset_id,
) -> MLWorkerResponse:
    try:
        return client.run(
            "generate",
            payload,
            timeout=settings.ASDE_SYNTHESIS_TIMEOUT_SECONDS,
        )
    except MLWorkerUnavailable as exc:
        logger.warning("Synthesis worker unavailable (dataset=%s).", dataset_id)
        raise SynthesisUnavailableError(
            "The synthetic generation service is unavailable."
        ) from exc
    except MLWorkerTimeout as exc:
        logger.warning("Synthesis worker timed out (dataset=%s).", dataset_id)
        raise SynthesisTimeoutError("Synthetic generation timed out.") from exc
    except MLWorkerCommandError as exc:
        logger.warning(
            "Synthesis worker rejected a command (dataset=%s, worker_code=%s).",
            dataset_id,
            exc.worker_code,
        )
        raise SynthesisFailedError(
            "The generation worker could not process the dataset."
        ) from exc
    except (MLWorkerFailed, MLWorkerProtocolError) as exc:
        logger.error(
            "Synthesis worker failed (dataset=%s, error=%s).",
            dataset_id,
            exc.__class__.__name__,
        )
        raise SynthesisFailedError(
            "The generation worker failed to produce synthetic data."
        ) from exc


def _require_result_int(result: dict[str, Any], key: str) -> int:
    value = result.get(key)
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise SynthesisFailedError("The generation worker returned invalid metadata.")
    return value


def _safe_warning(value: Any) -> str:
    if not isinstance(value, str) or len(value) > _MAX_WARNING_LENGTH:
        raise SynthesisFailedError("The generation worker returned invalid metadata.")
    if "\r" in value or "\n" in value or "\x00" in value:
        raise SynthesisFailedError("The generation worker returned invalid metadata.")
    if not any(
        value == prefix or value.startswith(f"{prefix}:")
        for prefix in _WARNING_PREFIXES
    ):
        raise SynthesisFailedError("The generation worker returned invalid metadata.")
    return value


def _validate_worker_result(
    response: MLWorkerResponse,
    *,
    model_type: str,
    random_seed: int,
    row_count: int,
    columns: list[str],
    training_row_limit: int,
) -> dict[str, Any]:
    result = response.result
    if result.get("model_type") != model_type:
        raise SynthesisFailedError("The generation worker returned invalid metadata.")
    if _require_result_int(result, "random_seed") != random_seed:
        raise SynthesisFailedError("The generation worker returned invalid metadata.")
    if _require_result_int(result, "row_count") != row_count:
        raise SynthesisFailedError("The generation worker returned invalid metadata.")
    if _require_result_int(result, "column_count") != len(columns):
        raise SynthesisFailedError("The generation worker returned invalid metadata.")
    if result.get("columns") != columns:
        raise SynthesisFailedError("The generated dataset does not match the source schema.")

    source_row_count = _require_result_int(result, "source_row_count")
    training_row_count = _require_result_int(result, "training_row_count")
    if source_row_count <= 0 or training_row_count <= 0:
        raise SynthesisFailedError("The generation worker returned invalid metadata.")
    if training_row_count > source_row_count:
        raise SynthesisFailedError("The generation worker returned invalid metadata.")
    if training_row_count > training_row_limit:
        raise SynthesisFailedError("The generation worker exceeded the training row limit.")

    raw_sdtypes = result.get("column_sdtypes")
    if not isinstance(raw_sdtypes, dict) or set(raw_sdtypes) != set(columns):
        raise SynthesisFailedError("The generation worker returned invalid metadata.")
    sdtypes: dict[str, str] = {}
    for column, sdtype in raw_sdtypes.items():
        if (
            not isinstance(sdtype, str)
            or not sdtype
            or len(sdtype) > 50
            or not all(character.isalnum() or character == "_" for character in sdtype)
        ):
            raise SynthesisFailedError("The generation worker returned invalid metadata.")
        sdtypes[column] = sdtype

    raw_warnings = result.get("warnings", [])
    if not isinstance(raw_warnings, list) or len(raw_warnings) > 100:
        raise SynthesisFailedError("The generation worker returned invalid metadata.")
    warnings = [_safe_warning(value) for value in raw_warnings]

    safe_engine: dict[str, str] = {}
    raw_engine = result.get("engine")
    if isinstance(raw_engine, dict):
        for key in _SAFE_ENGINE_KEYS:
            value = raw_engine.get(key)
            if isinstance(value, str) and value and len(value) <= 64:
                safe_engine[key] = value

    worker_meta: dict[str, Any] = {}
    if isinstance(response.meta, dict):
        worker_version = response.meta.get("worker_version")
        protocol_version = response.meta.get("protocol_version")
        duration_ms = response.meta.get("duration_ms")
        if isinstance(worker_version, str) and len(worker_version) <= 50:
            worker_meta["version"] = worker_version
        if isinstance(protocol_version, int) and not isinstance(protocol_version, bool):
            worker_meta["protocol_version"] = protocol_version
        if isinstance(duration_ms, (int, float)) and not isinstance(duration_ms, bool):
            worker_meta["duration_ms"] = max(0, int(round(duration_ms)))

    return {
        "column_sdtypes": sdtypes,
        "source_row_count": source_row_count,
        "training_row_count": training_row_count,
        "warnings": warnings,
        "engine": safe_engine,
        "worker": worker_meta,
    }


def _validate_generated_csv(
    path: Path,
    *,
    columns: list[str],
    row_count: int,
    max_bytes: int,
) -> tuple[int, str]:
    try:
        size = path.stat().st_size
    except OSError as exc:
        raise SynthesisFailedError("The generated dataset file is missing.") from exc
    if size <= 0:
        raise SynthesisFailedError("The generated dataset file is empty.")
    if size > max_bytes:
        raise SynthesisFailedError("The generated dataset exceeds the output size limit.")

    seen = 0
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.reader(handle, delimiter=",", strict=True)
            header = next(reader, None)
            if header != columns:
                raise SynthesisFailedError(
                    "The generated dataset does not preserve the source columns."
                )
            for row in reader:
                if len(row) != len(columns):
                    raise SynthesisFailedError(
                        "The generated dataset contains an inconsistent row."
                    )
                if any("\x00" in cell for cell in row):
                    raise SynthesisFailedError(
                        "The generated dataset contains a NUL byte."
                    )
                seen += 1
                if seen > row_count:
                    raise SynthesisFailedError(
                        "The generated dataset contains too many rows."
                    )
    except SynthesisError:
        raise
    except (OSError, UnicodeDecodeError, csv.Error) as exc:
        raise SynthesisFailedError("The generated dataset is not a valid CSV file.") from exc

    if seen != row_count:
        raise SynthesisFailedError(
            "The generated dataset does not contain the requested number of rows."
        )
    return size, _hash_file(path)


def _cleanup_generated_file(
    *,
    storage,
    names: set[str],
    synthetic_id: uuid.UUID,
) -> None:
    """Idempotently remove candidate generated files after a failed save.

    If the database row was actually committed, the file belongs to it and must
    not be deleted. The lookup is best-effort: when the database is unavailable,
    deleting an uncommitted generated artifact is safer than retaining it.
    """
    row_exists = False
    try:
        row_exists = SyntheticDataset.objects.filter(pk=synthetic_id).exists()
    except Exception:
        row_exists = False
    if row_exists:
        return
    for name in sorted(names):
        if not name:
            continue
        try:
            storage.delete(name)
        except Exception:
            logger.error(
                "Could not clean up generated synthesis file (synthetic=%s).",
                synthetic_id,
            )


def _persist_generated_dataset(
    *,
    dataset,
    output_path: Path,
    output_size: int,
    output_checksum: str,
    name: str,
    model_type: str,
    random_seed: int,
    row_count: int,
    column_count: int,
    duration_ms: int,
    generation_config: dict[str, Any],
    generation_metadata: dict[str, Any],
) -> SyntheticDataset:
    synthetic = SyntheticDataset(
        source_dataset=dataset,
        name=name,
        model_type=model_type,
        random_seed=random_seed,
        generation_config=generation_config,
        generation_metadata=generation_metadata,
        schema=dataset.schema,
        row_count=row_count,
        column_count=column_count,
        file_size=output_size,
        checksum_sha256=output_checksum,
        duration_ms=duration_ms,
    )
    storage = synthetic.file.storage
    relative_name = synthetic_dataset_upload_path(synthetic, "generated.csv")
    candidate_names = {relative_name}
    try:
        with output_path.open("rb") as handle:
            stored_name = storage.save(relative_name, File(handle))
        candidate_names.add(stored_name)
        synthetic.file.name = stored_name
        synthetic.save()
    except Exception as exc:
        logger.error(
            "Could not persist synthetic dataset (source=%s, synthetic=%s, error=%s).",
            dataset.id,
            synthetic.id,
            exc.__class__.__name__,
        )
        _cleanup_generated_file(
            storage=storage,
            names=candidate_names,
            synthetic_id=synthetic.id,
        )
        raise SynthesisFailedError(
            "The generated dataset could not be stored."
        ) from exc
    return synthetic


def generate_synthetic_dataset(
    *,
    dataset,
    model_type: str,
    row_count: int,
    random_seed: int | None = None,
    name: str = "",
    config: dict[str, Any] | None = None,
    client: MLWorkerClient | None = None,
) -> SyntheticDataset:
    """Generate and persist one synthetic dataset from a validated source."""
    try:
        return _generate_synthetic_dataset(
            dataset=dataset,
            model_type=str(model_type),
            row_count=row_count,
            random_seed=random_seed,
            name=name,
            config=config,
            client=client,
        )
    except SynthesisError:
        raise
    except Exception as exc:
        # Never surface a raw SDV/pandas/storage exception or its message.
        logger.error(
            "Unexpected synthesis failure (dataset=%s, error=%s).",
            dataset.id,
            exc.__class__.__name__,
        )
        raise SynthesisFailedError() from exc


def _generate_synthetic_dataset(
    *,
    dataset,
    model_type: str,
    row_count: int,
    random_seed: int | None,
    name: str,
    config: dict[str, Any] | None,
    client: MLWorkerClient | None,
) -> SyntheticDataset:
    if dataset.status != dataset.Status.VALIDATED:
        raise SynthesisConflictError(
            "The source dataset must be validated before synthetic generation."
        )
    if model_type not in _SUPPORTED_MODELS:
        raise SynthesisRequestError("The selected synthesis model is unsupported.")
    if isinstance(row_count, bool) or not isinstance(row_count, int):
        raise SynthesisRequestError("The requested row count must be an integer.")
    if not 1 <= row_count <= settings.ASDE_SYNTHESIS_MAX_ROWS:
        raise SynthesisRequestError("The requested row count is outside the configured range.")
    if random_seed is None:
        random_seed = secrets.randbelow(2**32)
    if (
        isinstance(random_seed, bool)
        or not isinstance(random_seed, int)
        or not 0 <= random_seed <= 2**32 - 1
    ):
        raise SynthesisRequestError("The random seed is outside the supported range.")

    resolved_config = normalize_generation_config(model_type, config)
    columns = _source_columns(dataset)
    display_name = (name or "").strip()[:200] or f"{dataset.name} synthetic"[:200]

    if (
        model_type == SyntheticDataset.ModelType.CTGAN
        and dataset.record_count is not None
        and dataset.record_count < settings.ASDE_SYNTHESIS_MIN_CTGAN_ROWS
    ):
        raise SynthesisConflictError(
            "CTGAN requires at least two source records."
        )

    started = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="asde-synthesis-") as temp_dir:
        workspace = Path(temp_dir)
        input_path = workspace / "source.csv"
        output_path = workspace / "generated.csv"

        source_checksum, source_size = _copy_source_to_workspace(
            dataset,
            input_path,
            max_bytes=settings.ASDE_SYNTHESIS_MAX_INPUT_BYTES,
        )
        configured_checksum = (dataset.checksum_sha256 or "").strip().lower()
        if configured_checksum and configured_checksum != source_checksum:
            raise SynthesisConflictError(
                "The source dataset failed its integrity check."
            )

        payload = {
            "input_path": str(input_path),
            "output_path": str(output_path),
            "model_type": model_type,
            "row_count": row_count,
            "random_seed": random_seed,
            "training_row_limit": settings.ASDE_SYNTHESIS_MAX_TRAINING_ROWS,
            "max_output_rows": settings.ASDE_SYNTHESIS_MAX_ROWS,
            "max_output_bytes": settings.ASDE_SYNTHESIS_MAX_OUTPUT_BYTES,
            "max_input_bytes": settings.ASDE_SYNTHESIS_MAX_INPUT_BYTES,
            "max_columns": settings.ASDE_MAX_DATASET_COLUMNS,
            "ctgan_max_epochs": settings.ASDE_SYNTHESIS_CTGAN_MAX_EPOCHS,
            "ctgan_min_batch_size": settings.ASDE_SYNTHESIS_CTGAN_MIN_BATCH_SIZE,
            "ctgan_max_batch_size": settings.ASDE_SYNTHESIS_CTGAN_MAX_BATCH_SIZE,
            "config": resolved_config,
        }
        worker = client or MLWorkerClient()
        response = _run_worker(worker, payload, dataset_id=dataset.id)

        # The worker only ever saw a private copy. Verify that copy is still
        # byte-identical before accepting its output.
        if _hash_file(input_path) != source_checksum:
            raise SynthesisFailedError(
                "The private source copy changed during generation."
            )

        result_metadata = _validate_worker_result(
            response,
            model_type=model_type,
            random_seed=random_seed,
            row_count=row_count,
            columns=columns,
            training_row_limit=settings.ASDE_SYNTHESIS_MAX_TRAINING_ROWS,
        )
        output_size, output_checksum = _validate_generated_csv(
            output_path,
            columns=columns,
            row_count=row_count,
            max_bytes=settings.ASDE_SYNTHESIS_MAX_OUTPUT_BYTES,
        )
        if source_size > settings.ASDE_SYNTHESIS_MAX_INPUT_BYTES:
            raise SynthesisConflictError(
                "The source dataset exceeds the configured synthesis input limit."
            )

        duration_ms = max(0, int(round((time.perf_counter() - started) * 1000)))
        generation_config = {
            "model_type": model_type,
            "row_count": row_count,
            "random_seed": random_seed,
            "model": resolved_config,
            "training_row_limit": settings.ASDE_SYNTHESIS_MAX_TRAINING_ROWS,
            "max_output_rows": settings.ASDE_SYNTHESIS_MAX_ROWS,
            "max_output_bytes": settings.ASDE_SYNTHESIS_MAX_OUTPUT_BYTES,
        }
        generation_metadata = {
            **result_metadata,
            "source_checksum_sha256": source_checksum,
            "source_checksum_configured": bool(configured_checksum),
            "source_checksum_verified": (
                configured_checksum == source_checksum
                if configured_checksum
                else True
            ),
            "source_size_bytes": source_size,
            "output_size_bytes": output_size,
        }

        synthetic = _persist_generated_dataset(
            dataset=dataset,
            output_path=output_path,
            output_size=output_size,
            output_checksum=output_checksum,
            name=display_name,
            model_type=model_type,
            random_seed=random_seed,
            row_count=row_count,
            column_count=len(columns),
            duration_ms=duration_ms,
            generation_config=generation_config,
            generation_metadata=generation_metadata,
        )

    logger.info(
        "Synthetic dataset generated (source=%s, synthetic=%s, model=%s, rows=%s, duration_ms=%s).",
        dataset.id,
        synthetic.id,
        model_type,
        row_count,
        duration_ms,
    )
    return synthetic

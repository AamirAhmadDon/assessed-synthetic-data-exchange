"""Dataset ingestion orchestration.

This module owns file storage, checksum calculation and validation state
transitions. It does not know about HTTP serializers or profiling statistics.
"""

from __future__ import annotations

import hashlib
import logging
from pathlib import Path

from django.conf import settings

from apps.datasets.models import Dataset
from apps.datasets.services.validators import (
    CSVValidationResult,
    DatasetValidationError,
    ValidationIssue,
    validate_csv_file,
)

logger = logging.getLogger(__name__)


def safe_original_filename(filename: str | None) -> str:
    """Return a basename suitable for metadata display."""
    if not filename:
        return "dataset.csv"
    basename = Path(str(filename).replace("\\", "/")).name
    return (basename or "dataset.csv")[:255]


def default_dataset_name(original_filename: str) -> str:
    stem = Path(original_filename).stem.strip()
    return (stem or "Untitled dataset")[:200]


def calculate_checksum(file_field) -> str:
    """Calculate a SHA-256 checksum without modifying the stored file."""
    digest = hashlib.sha256()
    with file_field.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def create_dataset_from_upload(
    *,
    owner,
    uploaded_file,
    name: str | None = None,
    description: str = "",
) -> Dataset:
    """Store and validate an uploaded CSV, rejecting unusable files.

    The original bytes are stored unmodified. Invalid uploads are deleted and
    are not left in the user's dataset list.
    """
    original_filename = safe_original_filename(getattr(uploaded_file, "name", None))
    dataset = Dataset.objects.create(
        owner=owner,
        name=(name or default_dataset_name(original_filename)).strip()[:200]
        or default_dataset_name(original_filename),
        description=(description or "").strip(),
        original_filename=original_filename,
        file=uploaded_file,
        file_format=Dataset.FileFormat.CSV,
        file_size=getattr(uploaded_file, "size", 0) or 0,
    )

    try:
        dataset.file_size = dataset.file.size
        dataset.checksum_sha256 = calculate_checksum(dataset.file)
        dataset.save(update_fields=["file_size", "checksum_sha256", "updated_at"])
        validate_dataset(dataset)
    except DatasetValidationError:
        _delete_dataset_and_file(dataset)
        raise
    except Exception:
        _delete_dataset_and_file(dataset)
        raise
    return dataset


def validate_dataset(dataset: Dataset) -> CSVValidationResult:
    """Run structural validation and persist the resulting metadata.

    Validation failures are persisted on the dataset and re-raised so the API
    can return a structured 400 response.
    """
    dataset.status = Dataset.Status.VALIDATING
    dataset.validation_errors = []
    dataset.save(update_fields=["status", "validation_errors", "updated_at"])

    try:
        # Never trust a previously stored size when re-validating: the backing
        # object may have been replaced out-of-band. This keeps the byte limit
        # meaningful for every validation run.
        dataset.file_size = dataset.file.size
        dataset.save(update_fields=["file_size", "updated_at"])
        result = validate_csv_file(
            lambda: dataset.file.open("rb"),
            original_filename=dataset.original_filename,
            size=dataset.file_size,
            max_size=settings.ASDE_MAX_UPLOAD_SIZE_BYTES,
            max_records=settings.ASDE_MAX_DATASET_RECORDS,
            max_columns=settings.ASDE_MAX_DATASET_COLUMNS,
            max_cells=settings.ASDE_MAX_DATASET_CELLS,
            sample_rows=settings.ASDE_SCHEMA_SAMPLE_ROWS,
        )
    except DatasetValidationError as exc:
        dataset.status = Dataset.Status.FAILED
        dataset.validation_errors = exc.issue_dicts
        dataset.record_count = None
        dataset.column_count = None
        dataset.schema = []
        dataset.save(
            update_fields=[
                "status",
                "validation_errors",
                "record_count",
                "column_count",
                "schema",
                "updated_at",
            ]
        )
        raise
    except Exception as exc:
        logger.exception("Unexpected validation failure for dataset %s", dataset.id)
        dataset.status = Dataset.Status.FAILED
        dataset.validation_errors = [
            ValidationIssue(
                "validation_failed",
                "Dataset validation failed unexpectedly.",
            ).as_dict()
        ]
        dataset.save(update_fields=["status", "validation_errors", "updated_at"])
        raise DatasetValidationError(
            [ValidationIssue("validation_failed", "Dataset validation failed unexpectedly.")]
        ) from exc

    dataset.status = Dataset.Status.VALIDATED
    dataset.validation_errors = []
    dataset.record_count = result.record_count
    dataset.column_count = result.column_count
    dataset.schema = result.schema
    dataset.file_size = result.file_size
    dataset.save(
        update_fields=[
            "status",
            "validation_errors",
            "record_count",
            "column_count",
            "schema",
            "file_size",
            "updated_at",
        ]
    )
    return result


def _delete_dataset_and_file(dataset: Dataset) -> None:
    """Best-effort cleanup for a rejected upload."""
    storage = dataset.file.storage
    file_name = dataset.file.name
    dataset.delete()
    if file_name:
        try:
            storage.delete(file_name)
        except OSError:
            logger.exception("Unable to remove rejected dataset file %s", file_name)

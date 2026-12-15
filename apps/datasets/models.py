"""Dataset metadata model.

CSV contents live in Django file storage; PostgreSQL stores metadata, inferred
schema and processing state only.
"""

from __future__ import annotations

import uuid
from pathlib import Path

from django.conf import settings
from django.db import models
from django.utils import timezone


def dataset_upload_path(instance: "Dataset", filename: str) -> str:
    """Build a non-guessable storage path while preserving the .csv suffix."""
    suffix = Path(filename).suffix.lower() or ".csv"
    return f"datasets/{timezone.now():%Y/%m}/{uuid.uuid4().hex}{suffix}"


class Dataset(models.Model):
    """An uploaded tabular dataset owned by a user."""

    class Status(models.TextChoices):
        UPLOADED = "uploaded", "Uploaded"
        VALIDATING = "validating", "Validating"
        VALIDATED = "validated", "Validated"
        FAILED = "failed", "Failed"

    class ProfileStatus(models.TextChoices):
        NOT_PROFILED = "not_profiled", "Not profiled"
        PROFILING = "profiling", "Profiling"
        COMPLETED = "completed", "Completed"
        FAILED = "failed", "Failed"

    class FileFormat(models.TextChoices):
        CSV = "csv", "CSV"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="datasets",
    )
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    original_filename = models.CharField(max_length=255)
    file = models.FileField(upload_to=dataset_upload_path, max_length=500)
    file_format = models.CharField(
        max_length=10,
        choices=FileFormat.choices,
        default=FileFormat.CSV,
    )
    file_size = models.PositiveBigIntegerField(default=0)
    checksum_sha256 = models.CharField(max_length=64, blank=True)
    record_count = models.PositiveIntegerField(null=True, blank=True)
    column_count = models.PositiveIntegerField(null=True, blank=True)
    schema = models.JSONField(default=list, blank=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.UPLOADED,
        db_index=True,
    )
    validation_errors = models.JSONField(default=list, blank=True)
    profile_status = models.CharField(
        max_length=20,
        choices=ProfileStatus.choices,
        default=ProfileStatus.NOT_PROFILED,
        db_index=True,
    )
    profile_error = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["owner", "-created_at"], name="ds_owner_created_idx"),
            models.Index(fields=["status"], name="ds_status_idx"),
            models.Index(fields=["profile_status"], name="ds_profile_status_idx"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(file_size__gte=0),
                name="dataset_file_size_non_negative",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.id})"

    @property
    def is_validated(self) -> bool:
        return self.status == self.Status.VALIDATED

"""Generated synthetic dataset metadata.

Synthetic outputs are deliberately stored separately from uploaded datasets.
They retain provenance to the source dataset, the generation configuration and
the seed used, but never inherit the source's upload validation state.
"""

from __future__ import annotations

import uuid
from pathlib import Path

from django.db import models
from django.utils import timezone


def synthetic_dataset_upload_path(instance: "SyntheticDataset", filename: str) -> str:
    """Build a non-guessable private storage path for generated CSV bytes."""
    suffix = Path(filename).suffix.lower() or ".csv"
    return f"synthetic/{timezone.now():%Y/%m}/{uuid.uuid4().hex}{suffix}"


class SyntheticDataset(models.Model):
    """A generated dataset derived from one validated source dataset."""

    class ModelType(models.TextChoices):
        GAUSSIAN_COPULA = "gaussian_copula", "Gaussian Copula"
        CTGAN = "ctgan", "CTGAN"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    source_dataset = models.ForeignKey(
        "datasets.Dataset",
        on_delete=models.CASCADE,
        related_name="synthetic_datasets",
    )
    name = models.CharField(max_length=200)
    model_type = models.CharField(max_length=30, choices=ModelType.choices)
    random_seed = models.PositiveBigIntegerField()
    generation_config = models.JSONField(default=dict, blank=True)
    generation_metadata = models.JSONField(default=dict, blank=True)
    schema = models.JSONField(default=list, blank=True)
    row_count = models.PositiveIntegerField()
    column_count = models.PositiveIntegerField()
    file = models.FileField(
        upload_to=synthetic_dataset_upload_path,
        max_length=500,
    )
    file_size = models.PositiveBigIntegerField(default=0)
    checksum_sha256 = models.CharField(max_length=64, blank=True)
    duration_ms = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["source_dataset", "-created_at"],
                name="syn_source_created_idx",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(file_size__gte=0),
                name="synthetic_file_size_non_negative",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.model_type}, {self.id})"

    @property
    def model_type_display(self) -> str:
        return self.get_model_type_display()

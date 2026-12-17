"""Persisted privacy and utility evaluation records.

An evaluation job stores provenance to a source dataset and one synthetic
dataset, the effective configuration, aggregate metrics, safe worker metadata,
lifecycle timestamps and failure metadata. Raw source or synthetic rows are
never stored in the database.
"""

from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models


class EvaluationJob(models.Model):
    """One privacy/utility evaluation of a synthetic dataset against its source."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        RUNNING = "running", "Running"
        COMPLETED = "completed", "Completed"
        FAILED = "failed", "Failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="evaluation_jobs",
    )
    source_dataset = models.ForeignKey(
        "datasets.Dataset",
        on_delete=models.CASCADE,
        related_name="evaluation_jobs",
    )
    synthetic_dataset = models.ForeignKey(
        "synthesis.SyntheticDataset",
        on_delete=models.CASCADE,
        related_name="evaluation_jobs",
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )
    configuration = models.JSONField(default=dict, blank=True)
    metrics = models.JSONField(default=dict, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    failure_code = models.CharField(max_length=100, blank=True)
    failure_message = models.TextField(blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    duration_ms = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["owner", "-created_at"],
                name="eval_owner_created_idx",
            ),
            models.Index(
                fields=["synthetic_dataset", "-created_at"],
                name="eval_synthetic_created_idx",
            ),
            models.Index(
                fields=["source_dataset", "-created_at"],
                name="eval_source_created_idx",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(duration_ms__gte=0),
                name="evaluation_duration_non_negative",
            ),
        ]

    def __str__(self) -> str:
        return f"Evaluation {self.id} ({self.status})"

    @property
    def status_display(self) -> str:
        return self.get_status_display()

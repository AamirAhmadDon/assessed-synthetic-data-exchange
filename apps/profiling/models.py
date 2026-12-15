"""Profiling report model."""

from __future__ import annotations

import uuid

from django.db import models


class ProfilingReport(models.Model):
    """An immutable snapshot of a dataset profiling run.

    Multiple reports per dataset are retained so that re-profiling preserves
    history. The API always returns the most recent report.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    dataset = models.ForeignKey(
        "datasets.Dataset",
        on_delete=models.CASCADE,
        related_name="profiling_reports",
    )
    summary = models.JSONField(default=dict)
    column_statistics = models.JSONField(default=list)
    quality_report = models.JSONField(default=dict)
    sensitive_data = models.JSONField(default=dict)
    engine_version = models.CharField(max_length=50, default="1.0.0")
    duration_ms = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["dataset", "-created_at"],
                name="profile_dataset_created_idx",
            ),
        ]

    def __str__(self) -> str:
        return f"Profile {self.id} for {self.dataset_id}"

"""Persisted exchange-request records.

An exchange request records that one authenticated user asked for access to
another user's synthetic dataset and the resulting owner/administrator decision.
Sprint 3A stores only request metadata; it does not grant download access by
itself. Raw dataset contents, files and generation payloads are never stored
here.
"""

from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models


class ExchangeRequest(models.Model):
    """One request for access to a synthetic dataset."""

    MAX_JUSTIFICATION_LENGTH = 2000

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        CANCELLED = "cancelled", "Cancelled"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    requester = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="exchange_requests",
    )
    synthetic_dataset = models.ForeignKey(
        "synthesis.SyntheticDataset",
        on_delete=models.CASCADE,
        related_name="exchange_requests",
    )
    # Snapshot of the synthetic dataset's owner at request creation. This keeps
    # owner-scoped authorization and historical queries reliable and explicit.
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="owned_exchange_requests",
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )
    justification = models.TextField(
        blank=True,
        max_length=MAX_JUSTIFICATION_LENGTH,
    )
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="exchange_decisions",
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["requester", "-created_at"],
                name="exreq_requester_created_idx",
            ),
            models.Index(
                fields=["owner", "-created_at"],
                name="exreq_owner_created_idx",
            ),
            models.Index(
                fields=["synthetic_dataset", "-created_at"],
                name="exreq_synthetic_created_idx",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(
                    status__in=["pending", "approved", "rejected", "cancelled"]
                ),
                name="exchange_valid_status",
            ),
            models.CheckConstraint(
                condition=~models.Q(requester=models.F("owner")),
                name="exchange_requester_not_owner",
            ),
            models.CheckConstraint(
                condition=(
                    (
                        models.Q(status="pending")
                        & models.Q(decided_at__isnull=True)
                        & models.Q(decided_by__isnull=True)
                    )
                    | (
                        ~models.Q(status="pending")
                        & models.Q(decided_at__isnull=False)
                    )
                ),
                name="exchange_decision_consistent",
            ),
            models.UniqueConstraint(
                fields=["requester", "synthetic_dataset"],
                condition=models.Q(status="pending"),
                name="exchange_unique_pending",
            ),
        ]

    def __str__(self) -> str:
        return f"ExchangeRequest {self.id} ({self.status})"

    @property
    def status_display(self) -> str:
        return self.get_status_display()

    @property
    def is_pending(self) -> bool:
        return self.status == self.Status.PENDING

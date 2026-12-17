"""Persisted exchange-request records.

An exchange request records that one authenticated user asked for access to
another user's synthetic dataset and the resulting owner/administrator decision.
Approval authorizes secure delivery and report retrieval for the requester.
Raw dataset contents, files and generation payloads are never stored here.
Audit events retain an append-only history of lifecycle, delivery and report
activity without exposing private artifacts or credentials.
"""

from __future__ import annotations

import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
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


class ExchangeAuditEvent(models.Model):
    """Append-only audit record for controlled exchange activity.

    Events are created only by the exchange service layer. They retain useful
    historical traceability when an exchange request, synthetic dataset or actor
    is deleted: foreign keys use ``SET_NULL`` rather than cascading, so the
    event, its type, timestamp and safe metadata survive. No raw dataset rows,
    file contents, storage paths, credentials or session identifiers belong in
    ``metadata``.
    """

    class EventType(models.TextChoices):
        REQUEST_CREATED = "request_created", "Request created"
        REQUEST_APPROVED = "request_approved", "Request approved"
        REQUEST_REJECTED = "request_rejected", "Request rejected"
        REQUEST_CANCELLED = "request_cancelled", "Request cancelled"
        DATASET_DOWNLOADED = "dataset_downloaded", "Dataset downloaded"
        EVALUATION_REPORT_ACCESSED = (
            "evaluation_report_accessed",
            "Evaluation report accessed",
        )

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="exchange_audit_events",
    )
    exchange_request = models.ForeignKey(
        ExchangeRequest,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="audit_events",
    )
    synthetic_dataset = models.ForeignKey(
        "synthesis.SyntheticDataset",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="exchange_audit_events",
    )
    event_type = models.CharField(
        max_length=40,
        choices=EventType.choices,
        db_index=True,
    )
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["exchange_request", "-created_at"],
                name="exaudit_request_created_idx",
            ),
            models.Index(
                fields=["synthetic_dataset", "-created_at"],
                name="exaudit_synthetic_created_idx",
            ),
            models.Index(
                fields=["actor", "-created_at"],
                name="exaudit_actor_created_idx",
            ),
            models.Index(
                fields=["event_type", "-created_at"],
                name="exaudit_event_created_idx",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(
                    event_type__in=[
                        "request_created",
                        "request_approved",
                        "request_rejected",
                        "request_cancelled",
                        "dataset_downloaded",
                        "evaluation_report_accessed",
                    ]
                ),
                name="exchange_audit_valid_event",
            ),
        ]

    def __str__(self) -> str:
        return f"ExchangeAuditEvent {self.id} ({self.event_type})"

    @property
    def event_type_display(self) -> str:
        return self.get_event_type_display()

    def save(self, *args, **kwargs):
        """Allow insertion only; application code must not rewrite history."""
        if not self._state.adding:
            raise ValidationError("Exchange audit events are append-only.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        """Reject instance deletion; retained history is intentional."""
        raise ValidationError("Exchange audit events are append-only.")

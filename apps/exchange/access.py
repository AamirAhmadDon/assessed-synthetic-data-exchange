"""Ownership-aware query helpers for exchange requests.

Requesters see requests they submitted, dataset owners see requests concerning
their synthetic datasets, and explicit administrators see all requests.
Unrelated users receive 404 for both missing and forbidden rows.
"""

from __future__ import annotations

from django.db.models import Q, QuerySet
from django.shortcuts import get_object_or_404

from apps.accounts.permissions import is_admin_user
from apps.exchange.models import ExchangeAuditEvent, ExchangeRequest


def accessible_exchange_requests(user) -> QuerySet[ExchangeRequest]:
    """Return exchange requests visible to a user."""
    queryset = ExchangeRequest.objects.select_related(
        "requester",
        "owner",
        "synthetic_dataset",
        "synthetic_dataset__source_dataset",
        "synthetic_dataset__source_dataset__owner",
        "decided_by",
    )
    if is_admin_user(user):
        return queryset
    return queryset.filter(Q(requester=user) | Q(owner=user))


def get_accessible_exchange_request_or_404(user, request_id):
    """Fetch an exchange request or return 404 for missing/forbidden rows."""
    return get_object_or_404(accessible_exchange_requests(user), pk=request_id)


def filter_exchange_requests(
    queryset: QuerySet[ExchangeRequest],
    *,
    status: str | None = None,
    synthetic_dataset=None,
    role: str | None = None,
    user=None,
    created_after=None,
    created_before=None,
) -> QuerySet[ExchangeRequest]:
    """Apply validated list filters to an accessible exchange-request queryset."""
    if status:
        queryset = queryset.filter(status=status)
    if synthetic_dataset:
        queryset = queryset.filter(synthetic_dataset_id=synthetic_dataset)
    if role == "requester":
        queryset = queryset.filter(requester=user)
    elif role == "owner":
        queryset = queryset.filter(owner=user)
    if created_after is not None:
        queryset = queryset.filter(created_at__gte=created_after)
    if created_before is not None:
        queryset = queryset.filter(created_at__lte=created_before)
    return queryset


def accessible_audit_events(user) -> QuerySet[ExchangeAuditEvent]:
    """Return audit events visible to a user.

    Non-administrators see events whose exchange request belongs to them as
    requester or dataset owner. Events whose exchange request was deleted are
    retained for administrators only. Explicit administrators see all events.
    """
    queryset = ExchangeAuditEvent.objects.select_related(
        "actor",
        "exchange_request",
        "exchange_request__requester",
        "exchange_request__owner",
        "synthetic_dataset",
    )
    if is_admin_user(user):
        return queryset
    return queryset.filter(
        Q(exchange_request__requester=user) | Q(exchange_request__owner=user)
    )


def filter_audit_events(
    queryset: QuerySet[ExchangeAuditEvent],
    *,
    event_type: str | None = None,
    exchange_request=None,
    synthetic_dataset=None,
    actor=None,
    created_after=None,
    created_before=None,
) -> QuerySet[ExchangeAuditEvent]:
    """Apply validated filters to an already visibility-scoped queryset."""
    if event_type:
        queryset = queryset.filter(event_type=event_type)
    if exchange_request:
        queryset = queryset.filter(exchange_request_id=exchange_request)
    if synthetic_dataset:
        queryset = queryset.filter(synthetic_dataset_id=synthetic_dataset)
    if actor is not None:
        queryset = queryset.filter(actor_id=actor)
    if created_after is not None:
        queryset = queryset.filter(created_at__gte=created_after)
    if created_before is not None:
        queryset = queryset.filter(created_at__lte=created_before)
    return queryset

"""Ownership-aware query helpers for exchange requests.

Requesters see requests they submitted, dataset owners see requests concerning
their synthetic datasets, and explicit administrators see all requests.
Unrelated users receive 404 for both missing and forbidden rows.
"""

from __future__ import annotations

from django.db.models import Q, QuerySet
from django.shortcuts import get_object_or_404

from apps.accounts.permissions import is_admin_user
from apps.exchange.models import ExchangeRequest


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
    return queryset

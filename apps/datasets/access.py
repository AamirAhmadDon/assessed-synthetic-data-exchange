"""Ownership-aware dataset query helpers."""

from __future__ import annotations

from django.shortcuts import get_object_or_404
from django.db.models import QuerySet

from apps.accounts.permissions import is_admin_user
from apps.datasets.models import Dataset


def accessible_datasets(user) -> QuerySet[Dataset]:
    """Return datasets visible to a user.

    Owners see only their own datasets. Explicit administrators can see all
    datasets, which supports operational review without weakening the default
    ownership rule.
    """
    queryset = Dataset.objects.select_related("owner")
    if is_admin_user(user):
        return queryset
    return queryset.filter(owner=user)


def get_accessible_dataset_or_404(user, dataset_id):
    """Fetch a dataset or return 404 for both missing and forbidden rows."""
    return get_object_or_404(accessible_datasets(user), pk=dataset_id)

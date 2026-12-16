"""Ownership-aware helpers for generated datasets.

Access inherits from the source dataset. This avoids duplicating ownership data
and ensures an administrator who can review a source can also review outputs
derived from it.
"""

from __future__ import annotations

from django.db.models import QuerySet
from django.shortcuts import get_object_or_404

from apps.accounts.permissions import is_admin_user
from apps.synthesis.models import SyntheticDataset


def accessible_synthetic_datasets(user) -> QuerySet[SyntheticDataset]:
    """Return generated datasets visible to a user."""
    queryset = SyntheticDataset.objects.select_related(
        "source_dataset",
        "source_dataset__owner",
    )
    if is_admin_user(user):
        return queryset
    return queryset.filter(source_dataset__owner=user)


def get_accessible_synthetic_dataset_or_404(user, synthetic_id):
    """Fetch a generated dataset or return 404 for missing/forbidden rows."""
    return get_object_or_404(accessible_synthetic_datasets(user), pk=synthetic_id)

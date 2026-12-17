"""Ownership-aware helpers for evaluation jobs.

Evaluation ownership is inherited from the source dataset owner and recorded on
the job for efficient owner-scoped listing. Explicit administrators retain
review access to all jobs.
"""

from __future__ import annotations

from django.db.models import QuerySet
from django.shortcuts import get_object_or_404

from apps.accounts.permissions import is_admin_user
from apps.evaluation.models import EvaluationJob


def accessible_evaluations(user) -> QuerySet[EvaluationJob]:
    """Return evaluation jobs visible to a user."""
    queryset = EvaluationJob.objects.select_related(
        "owner",
        "source_dataset",
        "synthetic_dataset",
        "synthetic_dataset__source_dataset",
    )
    if is_admin_user(user):
        return queryset
    return queryset.filter(owner=user)


def get_accessible_evaluation_or_404(user, evaluation_id):
    """Fetch an evaluation job or return 404 for missing/forbidden rows."""
    return get_object_or_404(accessible_evaluations(user), pk=evaluation_id)

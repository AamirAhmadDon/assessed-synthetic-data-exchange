"""Evaluation URL routes, included under /api/v1/."""

from django.urls import path

from apps.evaluation.views import (
    EvaluationDetailView,
    EvaluationListView,
    EvaluationResultsView,
    SyntheticEvaluationListCreateView,
)

urlpatterns = [
    path(
        "synthetic/<uuid:synthetic_id>/evaluations/",
        SyntheticEvaluationListCreateView.as_view(),
        name="synthetic-evaluation-list",
    ),
    path(
        "evaluations/",
        EvaluationListView.as_view(),
        name="evaluation-list",
    ),
    path(
        "evaluations/<uuid:pk>/",
        EvaluationDetailView.as_view(),
        name="evaluation-detail",
    ),
    path(
        "evaluations/<uuid:pk>/results/",
        EvaluationResultsView.as_view(),
        name="evaluation-results",
    ),
]

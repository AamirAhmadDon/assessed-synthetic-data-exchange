"""Synthetic dataset URL routes, included under /api/v1/."""

from django.urls import path

from apps.synthesis.views import (
    DatasetSyntheticListCreateView,
    SyntheticDatasetDetailView,
    SyntheticDatasetDownloadView,
)

urlpatterns = [
    path(
        "datasets/<uuid:dataset_id>/synthetic/",
        DatasetSyntheticListCreateView.as_view(),
        name="dataset-synthetic-list",
    ),
    path(
        "synthetic/<uuid:pk>/",
        SyntheticDatasetDetailView.as_view(),
        name="synthetic-dataset-detail",
    ),
    path(
        "synthetic/<uuid:pk>/download/",
        SyntheticDatasetDownloadView.as_view(),
        name="synthetic-dataset-download",
    ),
]

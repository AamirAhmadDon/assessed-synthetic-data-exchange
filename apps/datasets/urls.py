"""Dataset URL routes."""

from django.urls import path

from apps.datasets.views import (
    DatasetDetailView,
    DatasetListCreateView,
    DatasetValidateView,
)

urlpatterns = [
    path("", DatasetListCreateView.as_view(), name="dataset-list"),
    path("<uuid:pk>/", DatasetDetailView.as_view(), name="dataset-detail"),
    path("<uuid:pk>/validate/", DatasetValidateView.as_view(), name="dataset-validate"),
]

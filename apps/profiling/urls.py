"""Profiling URL routes, included under /api/v1/."""

from django.urls import path

from apps.profiling.views import DatasetProfileView

urlpatterns = [
    path(
        "datasets/<uuid:dataset_id>/profile/",
        DatasetProfileView.as_view(),
        name="dataset-profile",
    ),
]

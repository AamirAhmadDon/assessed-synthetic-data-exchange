"""Profiling API views."""

from __future__ import annotations

import uuid

from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.datasets.access import accessible_datasets
from apps.datasets.exceptions import DatasetValidationFailed
from apps.datasets.models import Dataset
from apps.datasets.permissions import IsDatasetOwnerOrAdmin
from apps.datasets.services.ingestion import validate_dataset
from apps.datasets.services.validators import DatasetValidationError
from apps.profiling.exceptions import ProfilingFailed
from apps.profiling.serializers import ProfilingReportSerializer
from apps.profiling.services.engine import ProfilingError, create_profile_report


class DatasetProfileView(APIView):
    """Create or retrieve the latest profiling report for a dataset."""

    permission_classes = [IsAuthenticated, IsDatasetOwnerOrAdmin]

    def _get_dataset(self, request: Request, dataset_id: uuid.UUID) -> Dataset:
        dataset = get_object_or_404(accessible_datasets(request.user), pk=dataset_id)
        self.check_object_permissions(request, dataset)
        return dataset

    @extend_schema(
        tags=["profiling"],
        summary="Generate a profiling report",
        description=(
            "Validates the dataset first if necessary, then computes dataset, "
            "column and quality statistics plus sensitive-data candidates. "
            "Each successful call stores a new immutable report; GET returns the latest."
        ),
        request=None,
        responses={
            201: ProfilingReportSerializer,
            400: OpenApiResponse(description="Dataset validation failed."),
            404: OpenApiResponse(description="Not found."),
            500: OpenApiResponse(description="Profiling failed."),
        },
    )
    def post(self, request: Request, dataset_id: uuid.UUID) -> Response:
        dataset = self._get_dataset(request, dataset_id)
        if dataset.status != Dataset.Status.VALIDATED:
            try:
                validate_dataset(dataset)
            except DatasetValidationError as exc:
                raise DatasetValidationFailed(exc.issue_dicts) from exc

        try:
            report = create_profile_report(dataset)
        except ProfilingError as exc:
            raise ProfilingFailed(str(exc)) from exc
        return Response(
            ProfilingReportSerializer(report).data,
            status=status.HTTP_201_CREATED,
        )

    @extend_schema(
        tags=["profiling"],
        summary="Retrieve the latest profiling report",
        responses={
            200: ProfilingReportSerializer,
            404: OpenApiResponse(description="No report exists for this dataset."),
        },
    )
    def get(self, request: Request, dataset_id: uuid.UUID) -> Response:
        dataset = self._get_dataset(request, dataset_id)
        report = dataset.profiling_reports.order_by("-created_at").first()
        if report is None:
            return Response(
                {"detail": "No profiling report is available for this dataset."},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(ProfilingReportSerializer(report).data)

"""Dataset API views.

Views are intentionally thin: validation and file handling live in
``apps.datasets.services``.
"""

from __future__ import annotations

import logging
import uuid

from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.datasets.access import accessible_datasets
from apps.datasets.exceptions import DatasetValidationFailed
from apps.datasets.models import Dataset
from apps.datasets.permissions import IsDatasetOwnerOrAdmin
from apps.datasets.serializers import (
    DatasetSerializer,
    DatasetUploadSerializer,
    DatasetValidationErrorSerializer,
)
from apps.datasets.services.ingestion import validate_dataset
from apps.datasets.services.validators import DatasetValidationError
from apps.profiling.services.engine import ProfilingError, create_profile_report

logger = logging.getLogger(__name__)


@extend_schema_view(
    get=extend_schema(
        tags=["datasets"],
        summary="List datasets",
        responses={200: DatasetSerializer(many=True)},
    ),
    post=extend_schema(
        tags=["datasets"],
        summary="Upload and validate a CSV dataset",
        description=(
            "Accepts multipart/form-data. The file is stored unchanged, structurally "
            "validated, and (on success) profiled synchronously. Invalid uploads are "
            "rejected and removed."
        ),
        request=DatasetUploadSerializer,
        responses={
            201: DatasetSerializer,
            400: DatasetValidationErrorSerializer,
        },
    ),
)
class DatasetListCreateView(generics.ListCreateAPIView):
    """List the current user's datasets or upload a new one."""

    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return accessible_datasets(self.request.user)

    def get_serializer_class(self):
        if self.request.method == "POST":
            return DatasetUploadSerializer
        return DatasetSerializer

    def create(self, request: Request, *args, **kwargs) -> Response:
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        dataset = serializer.save()

        try:
            create_profile_report(dataset)
        except ProfilingError as exc:
            # Upload and validation succeeded; expose a retryable profiling
            # failure rather than discarding a valid dataset.
            logger.warning("Automatic profiling failed for dataset %s: %s", dataset.id, exc)
            dataset.refresh_from_db()

        output = DatasetSerializer(dataset, context=self.get_serializer_context())
        return Response(
            output.data,
            status=status.HTTP_201_CREATED,
            headers=self.get_success_headers(output.data),
        )


@extend_schema_view(
    get=extend_schema(
        tags=["datasets"],
        summary="Retrieve dataset metadata",
        responses={200: DatasetSerializer, 404: OpenApiResponse(description="Not found.")},
    ),
    delete=extend_schema(
        tags=["datasets"],
        summary="Delete a dataset and its profiling reports",
        responses={204: OpenApiResponse(description="Deleted.")},
    ),
)
class DatasetDetailView(generics.RetrieveDestroyAPIView):
    """Retrieve or delete one dataset owned by the current user."""

    permission_classes = [IsAuthenticated, IsDatasetOwnerOrAdmin]
    serializer_class = DatasetSerializer

    def get_queryset(self):
        return accessible_datasets(self.request.user)


class DatasetValidateView(APIView):
    """Re-run structural validation for a stored dataset."""

    permission_classes = [IsAuthenticated, IsDatasetOwnerOrAdmin]

    @extend_schema(
        tags=["datasets"],
        summary="Validate a stored dataset",
        request=None,
        responses={
            200: DatasetSerializer,
            400: DatasetValidationErrorSerializer,
            404: OpenApiResponse(description="Not found."),
        },
    )
    def post(self, request: Request, pk: uuid.UUID) -> Response:
        dataset = get_object_or_404(accessible_datasets(request.user), pk=pk)
        self.check_object_permissions(request, dataset)
        try:
            validate_dataset(dataset)
        except DatasetValidationError as exc:
            raise DatasetValidationFailed(exc.issue_dicts) from exc
        return Response(DatasetSerializer(dataset).data)

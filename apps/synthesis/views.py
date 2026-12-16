"""Synthetic dataset API views."""

from __future__ import annotations

import uuid

from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404
from django.utils.text import slugify
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.datasets.access import accessible_datasets
from apps.datasets.models import Dataset
from apps.datasets.permissions import IsDatasetOwnerOrAdmin
from apps.synthesis.access import (
    accessible_synthetic_datasets,
    get_accessible_synthetic_dataset_or_404,
)
from apps.synthesis.exceptions import SynthesisError, as_api_error
from apps.synthesis.models import SyntheticDataset
from apps.synthesis.permissions import IsSyntheticDatasetOwnerOrAdmin
from apps.synthesis.serializers import (
    SynthesisErrorSerializer,
    SyntheticDatasetSerializer,
    SyntheticGenerationRequestSerializer,
)
from apps.synthesis.services.generation import generate_synthetic_dataset


def _get_source_dataset(request: Request, dataset_id: uuid.UUID) -> Dataset:
    dataset = get_object_or_404(accessible_datasets(request.user), pk=dataset_id)
    return dataset


class DatasetSyntheticListCreateView(APIView):
    """List or create generated datasets for one source dataset."""

    permission_classes = [IsAuthenticated, IsDatasetOwnerOrAdmin]

    def _dataset(self, request: Request, dataset_id: uuid.UUID) -> Dataset:
        dataset = _get_source_dataset(request, dataset_id)
        self.check_object_permissions(request, dataset)
        return dataset

    @extend_schema(
        tags=["synthesis"],
        summary="List synthetic datasets for a source dataset",
        responses={
            200: SyntheticDatasetSerializer(many=True),
            404: OpenApiResponse(description="Source dataset not found."),
        },
    )
    def get(self, request: Request, dataset_id: uuid.UUID) -> Response:
        dataset = self._dataset(request, dataset_id)
        queryset = accessible_synthetic_datasets(request.user).filter(
            source_dataset=dataset
        )
        return Response(
            SyntheticDatasetSerializer(
                queryset,
                many=True,
                context={"request": request},
            ).data
        )

    @extend_schema(
        tags=["synthesis"],
        summary="Generate a synthetic dataset",
        description=(
            "Copies the validated source dataset into a private temporary "
            "workspace and runs the selected SDV synthesizer in the isolated "
            "Python 3.12 worker. The generated CSV is validated for exact "
            "columns and row count before being stored privately."
        ),
        request=SyntheticGenerationRequestSerializer,
        responses={
            201: SyntheticDatasetSerializer,
            400: SynthesisErrorSerializer,
            404: OpenApiResponse(description="Source dataset not found."),
            409: SynthesisErrorSerializer,
            500: SynthesisErrorSerializer,
            503: SynthesisErrorSerializer,
            504: SynthesisErrorSerializer,
        },
    )
    def post(self, request: Request, dataset_id: uuid.UUID) -> Response:
        dataset = self._dataset(request, dataset_id)
        serializer = SyntheticGenerationRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            synthetic = generate_synthetic_dataset(
                dataset=dataset,
                model_type=serializer.validated_data["model_type"],
                row_count=serializer.validated_data["row_count"],
                random_seed=serializer.validated_data.get("random_seed"),
                name=serializer.validated_data.get("name", ""),
                config=serializer.validated_data.get("config") or {},
            )
        except SynthesisError as exc:
            raise as_api_error(exc) from exc

        return Response(
            SyntheticDatasetSerializer(
                synthetic,
                context={"request": request},
            ).data,
            status=status.HTTP_201_CREATED,
        )


@extend_schema_view(
    get=extend_schema(
        tags=["synthesis"],
        summary="Retrieve synthetic dataset metadata",
        responses={
            200: SyntheticDatasetSerializer,
            404: OpenApiResponse(description="Not found."),
        },
    ),
    delete=extend_schema(
        tags=["synthesis"],
        summary="Delete a synthetic dataset",
        description=(
            "Deletes the database row and schedules removal of the private "
            "generated CSV after the transaction commits."
        ),
        responses={204: OpenApiResponse(description="Deleted.")},
    ),
)
class SyntheticDatasetDetailView(generics.RetrieveDestroyAPIView):
    """Retrieve or delete one generated dataset."""

    permission_classes = [IsAuthenticated, IsSyntheticDatasetOwnerOrAdmin]
    serializer_class = SyntheticDatasetSerializer

    def get_queryset(self):
        return accessible_synthetic_datasets(self.request.user)


class SyntheticDatasetDownloadView(APIView):
    """Download one generated CSV through an authenticated endpoint."""

    permission_classes = [IsAuthenticated, IsSyntheticDatasetOwnerOrAdmin]

    @extend_schema(
        tags=["synthesis"],
        summary="Download a synthetic dataset CSV",
        responses={
            (200, "text/csv"): OpenApiTypes.BINARY,
            404: OpenApiResponse(description="Not found or file unavailable."),
        },
    )
    def get(self, request: Request, pk: uuid.UUID) -> FileResponse:
        synthetic = get_accessible_synthetic_dataset_or_404(request.user, pk)
        self.check_object_permissions(request, synthetic)
        try:
            handle = synthetic.file.open("rb")
        except (FileNotFoundError, OSError, ValueError) as exc:
            raise Http404("The generated dataset file is unavailable.") from exc

        base = slugify(synthetic.name) or "synthetic-dataset"
        filename = f"{base[:80]}-{synthetic.id.hex[:8]}.csv"
        return FileResponse(
            handle,
            as_attachment=True,
            filename=filename,
            content_type="text/csv",
        )

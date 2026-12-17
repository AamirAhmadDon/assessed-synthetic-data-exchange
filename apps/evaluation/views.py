"""Privacy and utility evaluation API views."""

from __future__ import annotations

import uuid

from drf_spectacular.utils import OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.evaluation.access import (
    accessible_evaluations,
    get_accessible_evaluation_or_404,
)
from apps.evaluation.exceptions import EvaluationError, as_api_error
from apps.evaluation.models import EvaluationJob
from apps.evaluation.permissions import IsEvaluationOwnerOrAdmin
from apps.evaluation.serializers import (
    EvaluationErrorSerializer,
    EvaluationJobSerializer,
    EvaluationRequestSerializer,
    EvaluationResultSerializer,
)
from apps.evaluation.services.evaluation import create_evaluation_job
from apps.synthesis.access import get_accessible_synthetic_dataset_or_404
from apps.synthesis.permissions import IsSyntheticDatasetOwnerOrAdmin


class SyntheticEvaluationListCreateView(APIView):
    """List evaluations for one synthetic dataset or create a new evaluation."""

    permission_classes = [IsAuthenticated, IsSyntheticDatasetOwnerOrAdmin]

    def _synthetic(self, request: Request, synthetic_id: uuid.UUID):
        synthetic = get_accessible_synthetic_dataset_or_404(request.user, synthetic_id)
        self.check_object_permissions(request, synthetic)
        return synthetic

    @extend_schema(
        tags=["evaluation"],
        summary="List evaluations for a synthetic dataset",
        responses={
            200: EvaluationJobSerializer(many=True),
            404: OpenApiResponse(description="Synthetic dataset not found."),
        },
    )
    def get(self, request: Request, synthetic_id: uuid.UUID) -> Response:
        synthetic = self._synthetic(request, synthetic_id)
        queryset = accessible_evaluations(request.user).filter(
            synthetic_dataset=synthetic
        )
        return Response(
            EvaluationJobSerializer(
                queryset,
                many=True,
                context={"request": request},
            ).data
        )

    @extend_schema(
        tags=["evaluation"],
        summary="Evaluate a synthetic dataset",
        description=(
            "Runs bounded statistical utility, TSTR, membership-inference "
            "distinguishability baseline and distance-to-closest-record "
            "evaluation in the isolated Python 3.12 worker. Only aggregate "
            "metrics are persisted and returned."
        ),
        request=EvaluationRequestSerializer,
        responses={
            201: EvaluationJobSerializer,
            400: EvaluationErrorSerializer,
            404: OpenApiResponse(description="Synthetic dataset not found."),
            409: EvaluationErrorSerializer,
            500: EvaluationErrorSerializer,
            503: EvaluationErrorSerializer,
            504: EvaluationErrorSerializer,
        },
    )
    def post(self, request: Request, synthetic_id: uuid.UUID) -> Response:
        synthetic = self._synthetic(request, synthetic_id)
        serializer = EvaluationRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            evaluation = create_evaluation_job(
                synthetic_dataset=synthetic,
                target_column=serializer.validated_data.get("target_column"),
                task_type=serializer.validated_data.get("task_type"),
                random_seed=serializer.validated_data.get("random_seed"),
            )
        except EvaluationError as exc:
            raise as_api_error(exc) from exc

        return Response(
            EvaluationJobSerializer(
                evaluation,
                context={"request": request},
            ).data,
            status=status.HTTP_201_CREATED,
        )


@extend_schema(
    tags=["evaluation"],
    summary="List evaluation jobs for the current user",
    responses={200: EvaluationJobSerializer(many=True)},
)
class EvaluationListView(generics.ListAPIView):
    """List evaluation jobs visible to the current user (admins see all)."""

    permission_classes = [IsAuthenticated]
    serializer_class = EvaluationJobSerializer

    def get_queryset(self):
        return accessible_evaluations(self.request.user)


@extend_schema_view(
    get=extend_schema(
        tags=["evaluation"],
        summary="Retrieve evaluation status",
        responses={
            200: EvaluationJobSerializer,
            404: OpenApiResponse(description="Not found."),
        },
    ),
)
class EvaluationDetailView(generics.RetrieveAPIView):
    """Retrieve one evaluation job's status and metadata."""

    permission_classes = [IsAuthenticated, IsEvaluationOwnerOrAdmin]
    serializer_class = EvaluationJobSerializer

    def get_queryset(self):
        return accessible_evaluations(self.request.user)


class EvaluationResultsView(APIView):
    """Return aggregate metrics for a completed evaluation job."""

    permission_classes = [IsAuthenticated, IsEvaluationOwnerOrAdmin]

    @extend_schema(
        tags=["evaluation"],
        summary="Retrieve evaluation results",
        responses={
            200: EvaluationResultSerializer,
            404: OpenApiResponse(description="Not found."),
            409: EvaluationErrorSerializer,
        },
    )
    def get(self, request: Request, pk: uuid.UUID) -> Response:
        evaluation = get_accessible_evaluation_or_404(request.user, pk)
        self.check_object_permissions(request, evaluation)
        if evaluation.status != EvaluationJob.Status.COMPLETED:
            return Response(
                {
                    "code": "evaluation_not_completed",
                    "message": (
                        "Evaluation results are not available until the "
                        "evaluation completes."
                    ),
                },
                status=status.HTTP_409_CONFLICT,
            )
        return Response(
            EvaluationResultSerializer(
                evaluation,
                context={"request": request},
            ).data
        )

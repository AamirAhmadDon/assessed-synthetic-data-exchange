"""Exchange request, delivery, report and audit API views."""

from __future__ import annotations

import uuid

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.exchange.access import (
    accessible_audit_events,
    accessible_exchange_requests,
    filter_audit_events,
    filter_exchange_requests,
    get_accessible_exchange_request_or_404,
)
from apps.exchange.exceptions import ExchangeError, as_api_error
from apps.exchange.permissions import (
    IsExchangeOwnerOrAdmin,
    IsExchangeParticipantOrAdmin,
    IsExchangeRequester,
)
from apps.exchange.serializers import (
    ExchangeAuditEventFilterSerializer,
    ExchangeAuditEventSerializer,
    ExchangeErrorSerializer,
    ExchangeEvaluationReportFilterSerializer,
    ExchangeEvaluationReportSerializer,
    ExchangeHistoryFilterSerializer,
    ExchangeReportErrorSerializer,
    ExchangeRequestCreateSerializer,
    ExchangeRequestFilterSerializer,
    ExchangeRequestSerializer,
)
from apps.exchange.services.downloads import prepare_exchange_download
from apps.exchange.services.reports import get_exchange_evaluation_report
from apps.exchange.services.requests import (
    approve_exchange_request,
    cancel_exchange_request,
    create_exchange_request,
    reject_exchange_request,
)


@extend_schema_view(
    get=extend_schema(
        tags=["exchange"],
        summary="List exchange requests visible to the current user",
        description=(
            "Requesters see requests they submitted, dataset owners see requests "
            "for their synthetic datasets, and explicit administrators see all "
            "requests. Results are paginated and ordered newest first."
        ),
        parameters=[ExchangeRequestFilterSerializer],
        responses={
            200: ExchangeRequestSerializer(many=True),
            400: ExchangeErrorSerializer,
        },
    ),
    post=extend_schema(
        tags=["exchange"],
        summary="Create an exchange request",
        description=(
            "Create a pending request for access to another user's synthetic "
            "dataset. Requester, dataset owner, status and decision metadata are "
            "server-controlled and cannot be supplied by the client."
        ),
        request=ExchangeRequestCreateSerializer,
        responses={
            201: ExchangeRequestSerializer,
            400: ExchangeErrorSerializer,
            404: ExchangeErrorSerializer,
            409: ExchangeErrorSerializer,
        },
    ),
)
class ExchangeRequestListCreateView(generics.ListCreateAPIView):
    """List visible exchange requests or create a new pending request."""

    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        queryset = accessible_exchange_requests(self.request.user)
        if self.request.method != "GET":
            return queryset
        filters = ExchangeRequestFilterSerializer(data=self.request.query_params)
        filters.is_valid(raise_exception=True)
        return filter_exchange_requests(
            queryset,
            status=filters.validated_data.get("status"),
            synthetic_dataset=filters.validated_data.get("synthetic_dataset"),
            role=filters.validated_data.get("role"),
            user=self.request.user,
        )

    def get_serializer_class(self):
        if self.request.method == "POST":
            return ExchangeRequestCreateSerializer
        return ExchangeRequestSerializer

    def create(self, request: Request, *args, **kwargs) -> Response:
        serializer = ExchangeRequestCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            exchange_request = create_exchange_request(
                requester=request.user,
                synthetic_dataset_id=serializer.validated_data["synthetic_dataset"],
                justification=serializer.validated_data.get("justification", ""),
            )
        except ExchangeError as exc:
            raise as_api_error(exc) from exc

        output = ExchangeRequestSerializer(
            exchange_request,
            context=self.get_serializer_context(),
        )
        return Response(
            output.data,
            status=status.HTTP_201_CREATED,
            headers=self.get_success_headers(output.data),
        )


@extend_schema_view(
    get=extend_schema(
        tags=["exchange"],
        summary="Retrieve an exchange request",
        responses={
            200: ExchangeRequestSerializer,
            404: OpenApiResponse(description="Not found."),
        },
    ),
)
class ExchangeRequestDetailView(generics.RetrieveAPIView):
    """Retrieve one exchange request visible to the current user."""

    permission_classes = [IsAuthenticated, IsExchangeParticipantOrAdmin]
    serializer_class = ExchangeRequestSerializer

    def get_queryset(self):
        return accessible_exchange_requests(self.request.user)


class ExchangeRequestApproveView(APIView):
    """Approve one pending exchange request."""

    permission_classes = [IsAuthenticated, IsExchangeOwnerOrAdmin]

    @extend_schema(
        tags=["exchange"],
        summary="Approve a pending exchange request",
        description=(
            "Approve a pending request as the dataset owner or an explicit "
            "administrator. The transition is atomic and locked; already-decided "
            "requests return 409. Approval authorizes the requester to use the "
            "secure exchange download and evaluation report endpoints."
        ),
        request=None,
        responses={
            200: ExchangeRequestSerializer,
            403: OpenApiResponse(description="Permission denied."),
            404: OpenApiResponse(description="Not found."),
            409: ExchangeErrorSerializer,
        },
    )
    def post(self, request: Request, pk: uuid.UUID) -> Response:
        exchange_request = get_accessible_exchange_request_or_404(request.user, pk)
        self.check_object_permissions(request, exchange_request)
        try:
            exchange_request = approve_exchange_request(
                request_id=pk,
                actor=request.user,
            )
        except ExchangeError as exc:
            raise as_api_error(exc) from exc
        return Response(
            ExchangeRequestSerializer(
                exchange_request,
                context={"request": request},
            ).data
        )


class ExchangeRequestRejectView(APIView):
    """Reject one pending exchange request."""

    permission_classes = [IsAuthenticated, IsExchangeOwnerOrAdmin]

    @extend_schema(
        tags=["exchange"],
        summary="Reject a pending exchange request",
        description=(
            "Reject a pending request as the dataset owner or an explicit "
            "administrator. The transition is atomic and locked; already-decided "
            "requests return 409."
        ),
        request=None,
        responses={
            200: ExchangeRequestSerializer,
            403: OpenApiResponse(description="Permission denied."),
            404: OpenApiResponse(description="Not found."),
            409: ExchangeErrorSerializer,
        },
    )
    def post(self, request: Request, pk: uuid.UUID) -> Response:
        exchange_request = get_accessible_exchange_request_or_404(request.user, pk)
        self.check_object_permissions(request, exchange_request)
        try:
            exchange_request = reject_exchange_request(
                request_id=pk,
                actor=request.user,
            )
        except ExchangeError as exc:
            raise as_api_error(exc) from exc
        return Response(
            ExchangeRequestSerializer(
                exchange_request,
                context={"request": request},
            ).data
        )


class ExchangeRequestCancelView(APIView):
    """Cancel one pending exchange request as its requester."""

    permission_classes = [IsAuthenticated, IsExchangeRequester]

    @extend_schema(
        tags=["exchange"],
        summary="Cancel a pending exchange request",
        description=(
            "Cancel a pending request as its original requester. Only the "
            "requester can cancel, and completed decisions cannot be changed."
        ),
        request=None,
        responses={
            200: ExchangeRequestSerializer,
            403: OpenApiResponse(description="Permission denied."),
            404: OpenApiResponse(description="Not found."),
            409: ExchangeErrorSerializer,
        },
    )
    def post(self, request: Request, pk: uuid.UUID) -> Response:
        exchange_request = get_accessible_exchange_request_or_404(request.user, pk)
        self.check_object_permissions(request, exchange_request)
        try:
            exchange_request = cancel_exchange_request(
                request_id=pk,
                actor=request.user,
            )
        except ExchangeError as exc:
            raise as_api_error(exc) from exc
        return Response(
            ExchangeRequestSerializer(
                exchange_request,
                context={"request": request},
            ).data
        )


class ExchangeRequestDownloadView(APIView):
    """Stream the private synthetic artifact for an approved exchange request."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["exchange"],
        summary="Download an approved synthetic dataset",
        description=(
            "Streams the requester's approved synthetic CSV from private "
            "storage after verifying its stored SHA-256 checksum and size. "
            "Only the original requester may use this endpoint. Dataset owners "
            "and administrators retain access through the existing synthetic-"
            "dataset download endpoint. Successful delivery initiation records "
            "a dataset_downloaded audit event; failed attempts are not audited. "
            "An HTTP server cannot confirm that the client fully received the "
            "file after streaming begins."
        ),
        responses={
            (200, "text/csv"): OpenApiTypes.BINARY,
            401: OpenApiResponse(description="Authentication required."),
            404: OpenApiResponse(description="Not found or not owned by requester."),
            409: ExchangeErrorSerializer,
        },
    )
    def get(self, request: Request, pk: uuid.UUID):
        try:
            _, response = prepare_exchange_download(
                actor=request.user,
                request_id=pk,
            )
        except ExchangeError as exc:
            raise as_api_error(exc) from exc
        return response


class ExchangeRequestEvaluationReportView(APIView):
    """Retrieve a persisted completed evaluation report for an exchange."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["exchange"],
        summary="Retrieve the evaluation report for an exchange request",
        description=(
            "Returns persisted aggregate evaluation metrics for the exchange's "
            "synthetic dataset without invoking the ML worker. Requesters need "
            "an approved exchange request; the dataset owner and explicit "
            "administrators retain their existing evaluation access. Supply "
            "the optional evaluation query parameter to select a specific "
            "completed evaluation; otherwise the most recently completed one "
            "is selected and the strategy is reported. Successful retrieval "
            "records an evaluation_report_accessed audit event."
        ),
        parameters=[ExchangeEvaluationReportFilterSerializer],
        responses={
            200: ExchangeEvaluationReportSerializer,
            401: OpenApiResponse(description="Authentication required."),
            404: OpenApiResponse(description="Request or report not found."),
            409: ExchangeReportErrorSerializer,
        },
    )
    def get(self, request: Request, pk: uuid.UUID) -> Response:
        filters = ExchangeEvaluationReportFilterSerializer(
            data=request.query_params
        )
        filters.is_valid(raise_exception=True)
        try:
            exchange, evaluation, selection, completed_count = (
                get_exchange_evaluation_report(
                    actor=request.user,
                    request_id=pk,
                    evaluation_id=filters.validated_data.get("evaluation"),
                )
            )
        except ExchangeError as exc:
            raise as_api_error(exc) from exc
        return Response(
            ExchangeEvaluationReportSerializer(
                evaluation,
                context={
                    "request": request,
                    "exchange_request": exchange,
                    "selection": selection,
                    "available_completed_evaluations": completed_count,
                },
            ).data
        )


@extend_schema_view(
    get=extend_schema(
        tags=["exchange"],
        summary="List exchange history visible to the current user",
        description=(
            "Paginated exchange-request history newest first. Requesters see "
            "their own submitted requests, dataset owners see requests for "
            "their datasets and explicit administrators see all. Supports "
            "status, synthetic_dataset, role, created_after and created_before "
            "filters."
        ),
        parameters=[ExchangeHistoryFilterSerializer],
        responses={
            200: ExchangeRequestSerializer(many=True),
            400: ExchangeErrorSerializer,
        },
    )
)
class ExchangeHistoryListView(generics.ListAPIView):
    """Read-only paginated exchange history for the authenticated user."""

    permission_classes = [IsAuthenticated]
    serializer_class = ExchangeRequestSerializer

    def get_queryset(self):
        queryset = accessible_exchange_requests(self.request.user)
        filters = ExchangeHistoryFilterSerializer(data=self.request.query_params)
        filters.is_valid(raise_exception=True)
        return filter_exchange_requests(
            queryset,
            status=filters.validated_data.get("status"),
            synthetic_dataset=filters.validated_data.get("synthetic_dataset"),
            role=filters.validated_data.get("role"),
            user=self.request.user,
            created_after=filters.validated_data.get("created_after"),
            created_before=filters.validated_data.get("created_before"),
        )


@extend_schema_view(
    get=extend_schema(
        tags=["exchange"],
        summary="List exchange audit events visible to the current user",
        description=(
            "Read-only paginated audit history newest first. Requesters see "
            "events for their own requests, dataset owners see events for "
            "requests concerning their datasets and explicit administrators "
            "see all events, including retained events whose exchange request "
            "was later deleted. Filters are applied only after visibility is "
            "scoped. No write operations are exposed."
        ),
        parameters=[ExchangeAuditEventFilterSerializer],
        responses={
            200: ExchangeAuditEventSerializer(many=True),
            400: ExchangeErrorSerializer,
        },
    )
)
class ExchangeAuditEventListView(generics.ListAPIView):
    """Read-only paginated audit events visible to the current user."""

    permission_classes = [IsAuthenticated]
    serializer_class = ExchangeAuditEventSerializer

    def get_queryset(self):
        queryset = accessible_audit_events(self.request.user)
        filters = ExchangeAuditEventFilterSerializer(data=self.request.query_params)
        filters.is_valid(raise_exception=True)
        return filter_audit_events(
            queryset,
            event_type=filters.validated_data.get("event_type"),
            exchange_request=filters.validated_data.get("exchange_request"),
            synthetic_dataset=filters.validated_data.get("synthetic_dataset"),
            actor=filters.validated_data.get("actor"),
            created_after=filters.validated_data.get("created_after"),
            created_before=filters.validated_data.get("created_before"),
        )

"""Exchange request API views."""

from __future__ import annotations

import uuid

from drf_spectacular.utils import OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.exchange.access import (
    accessible_exchange_requests,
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
    ExchangeErrorSerializer,
    ExchangeRequestCreateSerializer,
    ExchangeRequestFilterSerializer,
    ExchangeRequestSerializer,
)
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
            "requests return 409. Approval records an exchange authorization only "
            "and does not expose download delivery in Sprint 3A."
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

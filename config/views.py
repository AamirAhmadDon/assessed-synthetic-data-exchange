"""Small project-level API views: API root and health check."""

from __future__ import annotations

import logging

from django.db import connection
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.reverse import reverse

logger = logging.getLogger(__name__)


@extend_schema(
    tags=["meta"],
    summary="API entry points",
    responses={
        200: inline_serializer(
            name="ApiRoot",
            fields={
                "name": serializers.CharField(),
                "version": serializers.CharField(),
                "documentation": serializers.URLField(),
                "schema": serializers.URLField(),
                "accounts": serializers.DictField(child=serializers.URLField()),
                "datasets": serializers.URLField(),
                "evaluations": serializers.URLField(),
                "exchange_requests": serializers.URLField(),
                "exchange_history": serializers.URLField(),
                "exchange_audit_events": serializers.URLField(),
            },
        )
    },
)
@api_view(["GET"])
@permission_classes([AllowAny])
def api_root(request: Request) -> Response:
    """Return the entry points of the public API."""
    return Response(
        {
            "name": "ASDE API",
            "version": "1.0.0",
            "documentation": reverse("swagger-ui", request=request),
            "schema": reverse("schema", request=request),
            "accounts": {
                "register": reverse("accounts-register", request=request),
                "login": reverse("accounts-login", request=request),
                "me": reverse("accounts-me", request=request),
            },
            "datasets": reverse("dataset-list", request=request),
            "evaluations": reverse("evaluation-list", request=request),
            "exchange_requests": reverse("exchange-request-list", request=request),
            "exchange_history": reverse("exchange-history", request=request),
            "exchange_audit_events": reverse(
                "exchange-audit-event-list", request=request
            ),
        }
    )


@extend_schema(
    tags=["meta"],
    summary="Health check",
    responses={
        200: inline_serializer(
            name="Health",
            fields={
                "status": serializers.CharField(),
                "database": serializers.CharField(),
            },
        ),
        503: inline_serializer(
            name="HealthUnavailable",
            fields={
                "status": serializers.CharField(),
                "database": serializers.CharField(),
            },
        ),
    },
)
@api_view(["GET"])
@permission_classes([AllowAny])
def health_check(request: Request) -> Response:
    """Report API and database availability without exposing details."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except Exception:  # pragma: no cover - depends on external service state
        logger.exception("Database health check failed.")
        return Response(
            {"status": "unavailable", "database": "unavailable"},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    return Response({"status": "ok", "database": "ok"})

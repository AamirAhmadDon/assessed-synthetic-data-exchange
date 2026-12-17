"""Object permissions for exchange requests."""

from __future__ import annotations

from rest_framework.permissions import BasePermission
from rest_framework.request import Request
from rest_framework.views import APIView

from apps.accounts.permissions import is_admin_user


class IsExchangeParticipantOrAdmin(BasePermission):
    """Allow access to the requester, dataset owner or an explicit administrator."""

    message = "You do not have permission to access this exchange request."

    def has_object_permission(
        self, request: Request, view: APIView, obj
    ) -> bool:
        return (
            obj.requester_id == request.user.id
            or obj.owner_id == request.user.id
            or is_admin_user(request.user)
        )


class IsExchangeOwnerOrAdmin(BasePermission):
    """Allow approval/rejection to the dataset owner or explicit administrator."""

    message = (
        "Only the dataset owner or an administrator can decide this exchange "
        "request."
    )

    def has_object_permission(
        self, request: Request, view: APIView, obj
    ) -> bool:
        return obj.owner_id == request.user.id or is_admin_user(request.user)


class IsExchangeRequester(BasePermission):
    """Allow cancellation only to the original requester."""

    message = "Only the requester can cancel this exchange request."

    def has_object_permission(
        self, request: Request, view: APIView, obj
    ) -> bool:
        return obj.requester_id == request.user.id

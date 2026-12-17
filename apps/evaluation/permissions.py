"""Object permissions for privacy and utility evaluation jobs."""

from __future__ import annotations

from rest_framework.permissions import BasePermission
from rest_framework.request import Request
from rest_framework.views import APIView

from apps.accounts.permissions import is_admin_user


class IsEvaluationOwnerOrAdmin(BasePermission):
    """Allow access to the job owner or an explicit administrator."""

    message = "You do not have permission to access this evaluation."

    def has_object_permission(
        self, request: Request, view: APIView, obj
    ) -> bool:
        return obj.owner_id == request.user.id or is_admin_user(request.user)

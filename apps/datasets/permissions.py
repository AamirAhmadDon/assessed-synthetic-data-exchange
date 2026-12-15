"""Dataset-specific object permissions."""

from __future__ import annotations

from rest_framework.permissions import BasePermission
from rest_framework.request import Request
from rest_framework.views import APIView

from apps.accounts.permissions import is_admin_user


class IsDatasetOwnerOrAdmin(BasePermission):
    """Allow access to the owner or an explicit administrator."""

    message = "You do not have permission to access this dataset."

    def has_object_permission(self, request: Request, view: APIView, obj) -> bool:
        return obj.owner_id == request.user.id or is_admin_user(request.user)

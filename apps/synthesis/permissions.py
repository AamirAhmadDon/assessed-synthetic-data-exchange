"""Object permissions for generated datasets."""

from __future__ import annotations

from rest_framework.permissions import BasePermission
from rest_framework.request import Request
from rest_framework.views import APIView

from apps.accounts.permissions import is_admin_user


class IsSyntheticDatasetOwnerOrAdmin(BasePermission):
    """Allow access to the source owner or an explicit administrator."""

    message = "You do not have permission to access this synthetic dataset."

    def has_object_permission(
        self, request: Request, view: APIView, obj
    ) -> bool:
        source = getattr(obj, "source_dataset", None)
        if source is None:
            return False
        return source.owner_id == request.user.id or is_admin_user(request.user)

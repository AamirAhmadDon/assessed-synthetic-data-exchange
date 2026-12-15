"""Role-based permission helpers shared by the API applications."""

from __future__ import annotations

from rest_framework.permissions import BasePermission
from rest_framework.request import Request
from rest_framework.views import APIView

from apps.accounts.models import UserProfile


def is_admin_user(user) -> bool:
    """Return whether a user has an explicit administrative role.

    ``is_staff`` is the Django admin flag; the ASDE ``admin`` profile role is
    also accepted so that application-level administrators do not have to be
    Django staff unless they need the Django admin site.
    """
    if not getattr(user, "is_authenticated", False):
        return False
    if getattr(user, "is_staff", False):
        return True
    profile = getattr(user, "profile", None)
    return bool(profile and profile.role == UserProfile.Role.ADMIN)


class IsAdminRole(BasePermission):
    """Allow access only to explicit ASDE administrators."""

    message = "Administrator privileges are required."

    def has_permission(self, request: Request, view: APIView) -> bool:
        return is_admin_user(request.user)

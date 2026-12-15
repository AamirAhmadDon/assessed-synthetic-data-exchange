"""Account models for ASDE.

ASDE uses Django's built-in ``User`` model. A small one-to-one profile adds the
role and organisation information required for basic role management without
replacing a well-tested authentication model.
"""

from __future__ import annotations

from django.conf import settings
from django.db import models


class UserProfile(models.Model):
    """Additional, non-credential information about an ASDE user."""

    class Role(models.TextChoices):
        MEMBER = "member", "Member"
        RESEARCHER = "researcher", "Researcher"
        ADMIN = "admin", "Administrator"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="profile",
    )
    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.MEMBER,
        db_index=True,
    )
    organization = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["user__username"]
        verbose_name = "user profile"
        verbose_name_plural = "user profiles"

    def __str__(self) -> str:
        return f"{self.user.username} ({self.get_role_display()})"

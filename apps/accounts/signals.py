"""Signals that keep the user profile in sync with Django's user model."""

from __future__ import annotations

from django.conf import settings
from django.db.models.signals import post_save
from django.dispatch import receiver

from apps.accounts.models import UserProfile


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def create_user_profile(
    sender: type,
    instance,
    created: bool,
    raw: bool = False,
    **kwargs,
) -> None:
    """Create a profile for every new user, including admin-created users."""
    if raw:
        return
    if created:
        UserProfile.objects.get_or_create(user=instance)

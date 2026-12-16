"""Synthesis application configuration."""

from __future__ import annotations

from django.apps import AppConfig


class SynthesisConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.synthesis"
    label = "synthesis"
    verbose_name = "Synthetic data"

    def ready(self) -> None:
        from apps.synthesis import signals  # noqa: F401

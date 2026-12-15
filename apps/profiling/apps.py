"""Profiling application configuration."""

from django.apps import AppConfig


class ProfilingConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.profiling"
    label = "profiling"
    verbose_name = "Profiling"

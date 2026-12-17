"""Django admin registration for privacy and utility evaluation jobs."""

from django.contrib import admin

from apps.evaluation.models import EvaluationJob


@admin.register(EvaluationJob)
class EvaluationJobAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "owner",
        "source_dataset",
        "synthetic_dataset",
        "status",
        "duration_ms",
        "created_at",
    )
    list_filter = ("status", "created_at")
    search_fields = (
        "id",
        "owner__username",
        "source_dataset__name",
        "synthetic_dataset__name",
    )
    readonly_fields = (
        "id",
        "owner",
        "source_dataset",
        "synthetic_dataset",
        "status",
        "configuration",
        "metrics",
        "metadata",
        "failure_code",
        "failure_message",
        "started_at",
        "completed_at",
        "duration_ms",
        "created_at",
        "updated_at",
    )

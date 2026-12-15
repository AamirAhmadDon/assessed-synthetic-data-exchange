"""Django admin registration for profiling reports."""

from django.contrib import admin

from apps.profiling.models import ProfilingReport


@admin.register(ProfilingReport)
class ProfilingReportAdmin(admin.ModelAdmin):
    list_display = ("id", "dataset", "engine_version", "duration_ms", "created_at")
    list_filter = ("engine_version",)
    search_fields = ("dataset__name", "dataset__owner__username")
    readonly_fields = (
        "id",
        "dataset",
        "summary",
        "column_statistics",
        "quality_report",
        "sensitive_data",
        "engine_version",
        "duration_ms",
        "created_at",
    )

"""Django admin registration for datasets."""

from django.contrib import admin

from apps.datasets.models import Dataset


@admin.register(Dataset)
class DatasetAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "owner",
        "status",
        "profile_status",
        "record_count",
        "column_count",
        "created_at",
    )
    list_filter = ("status", "profile_status", "file_format")
    search_fields = ("name", "original_filename", "owner__username", "owner__email")
    readonly_fields = (
        "id",
        "checksum_sha256",
        "created_at",
        "updated_at",
        "schema",
        "validation_errors",
    )
    exclude = ("file",)

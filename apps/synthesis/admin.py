"""Django admin registration for generated datasets."""

from django.contrib import admin

from apps.synthesis.models import SyntheticDataset


@admin.register(SyntheticDataset)
class SyntheticDatasetAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "source_dataset",
        "model_type",
        "row_count",
        "column_count",
        "random_seed",
        "duration_ms",
        "created_at",
    )
    list_filter = ("model_type", "created_at")
    search_fields = (
        "name",
        "source_dataset__name",
        "source_dataset__owner__username",
    )
    readonly_fields = (
        "id",
        "source_dataset",
        "generation_config",
        "generation_metadata",
        "schema",
        "random_seed",
        "row_count",
        "column_count",
        "file_size",
        "checksum_sha256",
        "duration_ms",
        "created_at",
    )
    exclude = ("file",)

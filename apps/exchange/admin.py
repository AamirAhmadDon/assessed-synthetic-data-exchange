"""Django admin registration for exchange requests."""

from django.contrib import admin

from apps.exchange.models import ExchangeRequest


@admin.register(ExchangeRequest)
class ExchangeRequestAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "requester",
        "owner",
        "synthetic_dataset",
        "status",
        "decided_by",
        "decided_at",
        "created_at",
    )
    list_filter = ("status", "created_at")
    search_fields = (
        "id",
        "requester__username",
        "owner__username",
        "synthetic_dataset__name",
    )
    readonly_fields = (
        "id",
        "requester",
        "synthetic_dataset",
        "owner",
        "status",
        "justification",
        "decided_by",
        "decided_at",
        "created_at",
        "updated_at",
    )

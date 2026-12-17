"""Django admin registration for exchange requests and audit events."""

from django.contrib import admin

from apps.exchange.models import ExchangeAuditEvent, ExchangeRequest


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


@admin.register(ExchangeAuditEvent)
class ExchangeAuditEventAdmin(admin.ModelAdmin):
    """Read-only admin view of append-only exchange audit history."""

    list_display = (
        "id",
        "event_type",
        "actor",
        "exchange_request",
        "synthetic_dataset",
        "created_at",
    )
    list_filter = ("event_type", "created_at")
    search_fields = (
        "id",
        "actor__username",
        "exchange_request__id",
        "synthetic_dataset__name",
    )
    readonly_fields = (
        "id",
        "actor",
        "exchange_request",
        "synthetic_dataset",
        "event_type",
        "metadata",
        "created_at",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

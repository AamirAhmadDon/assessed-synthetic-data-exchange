"""Django admin registration for accounts."""

from django.contrib import admin

from apps.accounts.models import UserProfile


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "role", "organization", "created_at")
    list_filter = ("role",)
    search_fields = ("user__username", "user__email", "organization")
    list_editable = ("role",)
    readonly_fields = ("created_at", "updated_at")

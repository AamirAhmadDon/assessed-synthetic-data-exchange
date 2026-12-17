"""Serializers for exchange request creation, filtering and responses."""

from __future__ import annotations

from rest_framework import serializers

from apps.exchange.models import ExchangeRequest


class StrictCharField(serializers.CharField):
    """CharField that rejects non-string JSON values instead of coercing them."""

    def to_internal_value(self, data):
        if not isinstance(data, str):
            self.fail("invalid")
        return super().to_internal_value(data)


class StrictUUIDField(serializers.UUIDField):
    """UUIDField that rejects non-string JSON values such as raw integers."""

    def to_internal_value(self, data):
        if not isinstance(data, str):
            self.fail("invalid", value=data)
        return super().to_internal_value(data)


class ExchangeRequestCreateSerializer(serializers.Serializer):
    """Validated input for creating one exchange request."""

    synthetic_dataset = StrictUUIDField(
        help_text="UUID of another user's synthetic dataset."
    )
    justification = StrictCharField(
        required=False,
        allow_blank=True,
        max_length=ExchangeRequest.MAX_JUSTIFICATION_LENGTH,
        help_text="Optional justification for requesting access.",
    )

    def validate_justification(self, value: str) -> str:
        cleaned = value.strip()
        if "\x00" in cleaned:
            raise serializers.ValidationError(
                "justification contains invalid characters."
            )
        return cleaned


class ExchangeRequestFilterSerializer(serializers.Serializer):
    """Validated query filters for the visible exchange-request list."""

    status = serializers.ChoiceField(
        choices=ExchangeRequest.Status.choices,
        required=False,
    )
    synthetic_dataset = StrictUUIDField(required=False)
    role = serializers.ChoiceField(
        choices=("requester", "owner"),
        required=False,
    )


class ExchangeRequestSerializer(serializers.ModelSerializer):
    """Safe read-only representation of an exchange request.

    No private dataset file, storage path or raw dataset content is exposed.
    Decision metadata is read-only and can only be changed through lifecycle
    endpoints.
    """

    requester = serializers.PrimaryKeyRelatedField(read_only=True)
    requester_username = serializers.CharField(
        source="requester.username",
        read_only=True,
    )
    synthetic_dataset = serializers.PrimaryKeyRelatedField(read_only=True)
    synthetic_dataset_name = serializers.CharField(
        source="synthetic_dataset.name",
        read_only=True,
    )
    source_dataset = serializers.PrimaryKeyRelatedField(
        source="synthetic_dataset.source_dataset",
        read_only=True,
    )
    owner = serializers.PrimaryKeyRelatedField(read_only=True)
    owner_username = serializers.CharField(source="owner.username", read_only=True)
    status_display = serializers.CharField(
        source="get_status_display",
        read_only=True,
    )
    decided_by = serializers.PrimaryKeyRelatedField(read_only=True)
    decided_by_username = serializers.SerializerMethodField()

    class Meta:
        model = ExchangeRequest
        fields = [
            "id",
            "requester",
            "requester_username",
            "synthetic_dataset",
            "synthetic_dataset_name",
            "source_dataset",
            "owner",
            "owner_username",
            "status",
            "status_display",
            "justification",
            "decided_by",
            "decided_by_username",
            "decided_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_decided_by_username(self, obj: ExchangeRequest) -> str | None:
        if obj.decided_by_id is None or obj.decided_by is None:
            return None
        return obj.decided_by.username


class ExchangeErrorSerializer(serializers.Serializer):
    """Safe 4xx exchange error body."""

    code = serializers.CharField()
    message = serializers.CharField()

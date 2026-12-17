"""Serializers for exchange request creation, filtering and responses."""

from __future__ import annotations

from rest_framework import serializers

from apps.evaluation.serializers import EvaluationResultSerializer
from apps.exchange.models import ExchangeAuditEvent, ExchangeRequest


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


class ExchangeHistoryFilterSerializer(serializers.Serializer):
    """Validated query filters for exchange history."""

    status = serializers.ChoiceField(
        choices=ExchangeRequest.Status.choices,
        required=False,
    )
    synthetic_dataset = StrictUUIDField(required=False)
    role = serializers.ChoiceField(
        choices=("requester", "owner"),
        required=False,
    )
    created_after = serializers.DateTimeField(required=False)
    created_before = serializers.DateTimeField(required=False)

    def validate(self, attrs):
        after = attrs.get("created_after")
        before = attrs.get("created_before")
        if after is not None and before is not None and after > before:
            raise serializers.ValidationError(
                "created_after must not be later than created_before."
            )
        return attrs


class ExchangeAuditEventFilterSerializer(serializers.Serializer):
    """Validated query filters for exchange audit events."""

    event_type = serializers.ChoiceField(
        choices=ExchangeAuditEvent.EventType.choices,
        required=False,
    )
    exchange_request = StrictUUIDField(required=False)
    synthetic_dataset = StrictUUIDField(required=False)
    actor = serializers.IntegerField(required=False, min_value=1)
    created_after = serializers.DateTimeField(required=False)
    created_before = serializers.DateTimeField(required=False)

    def validate(self, attrs):
        after = attrs.get("created_after")
        before = attrs.get("created_before")
        if after is not None and before is not None and after > before:
            raise serializers.ValidationError(
                "created_after must not be later than created_before."
            )
        return attrs


class ExchangeEvaluationReportFilterSerializer(serializers.Serializer):
    """Optional explicit selection of one evaluation for an exchange."""

    evaluation = StrictUUIDField(
        required=False,
        help_text=(
            "Optional evaluation UUID. When omitted, the most recently "
            "completed evaluation for the synthetic dataset is returned."
        ),
    )


class ExchangeAuditEventSerializer(serializers.ModelSerializer):
    """Safe read-only representation of an exchange audit event.

    Only the event type, safe actor/provenance identifiers, validated metadata
    and timestamp are exposed. No storage path, file content or raw dataset
    row is stored or serialized.
    """

    actor = serializers.PrimaryKeyRelatedField(read_only=True)
    actor_username = serializers.SerializerMethodField()
    exchange_request = serializers.PrimaryKeyRelatedField(read_only=True)
    synthetic_dataset = serializers.PrimaryKeyRelatedField(read_only=True)
    event_type_display = serializers.CharField(
        source="get_event_type_display",
        read_only=True,
    )

    class Meta:
        model = ExchangeAuditEvent
        fields = [
            "id",
            "event_type",
            "event_type_display",
            "actor",
            "actor_username",
            "exchange_request",
            "synthetic_dataset",
            "metadata",
            "created_at",
        ]
        read_only_fields = fields

    def get_actor_username(self, obj: ExchangeAuditEvent) -> str | None:
        if obj.actor_id is None or obj.actor is None:
            return None
        return obj.actor.username


class ExchangeEvaluationReportSerializer(EvaluationResultSerializer):
    """Completed evaluation report attached to an authorized exchange request."""

    exchange_request = serializers.SerializerMethodField()
    selection = serializers.SerializerMethodField()
    available_completed_evaluations = serializers.SerializerMethodField()
    duration_ms = serializers.IntegerField(read_only=True)
    status_display = serializers.CharField(
        source="get_status_display",
        read_only=True,
    )

    class Meta(EvaluationResultSerializer.Meta):
        fields = [
            *EvaluationResultSerializer.Meta.fields,
            "status_display",
            "duration_ms",
            "exchange_request",
            "selection",
            "available_completed_evaluations",
        ]
        read_only_fields = fields

    def get_exchange_request(self, obj) -> str:
        return str(self.context["exchange_request"].id)

    def get_selection(self, obj) -> str:
        return self.context["selection"]

    def get_available_completed_evaluations(self, obj) -> int:
        return self.context["available_completed_evaluations"]


class ExchangeErrorSerializer(serializers.Serializer):
    """Safe 4xx exchange error body."""

    code = serializers.CharField()
    message = serializers.CharField()


class ExchangeReportErrorSerializer(ExchangeErrorSerializer):
    """Safe report error body, optionally carrying an evaluation status."""

    evaluation_status = serializers.CharField(required=False, allow_null=True)

"""Serializers for privacy and utility evaluation requests and results."""

from __future__ import annotations

from rest_framework import serializers
from rest_framework.reverse import reverse

from apps.evaluation.models import EvaluationJob


class EvaluationRequestSerializer(serializers.Serializer):
    """Validated request parameters for creating an evaluation job."""

    target_column = serializers.CharField(
        required=False,
        allow_null=True,
        allow_blank=True,
        max_length=500,
    )
    task_type = serializers.ChoiceField(
        choices=("classification", "regression"),
        required=False,
        allow_null=True,
    )
    random_seed = serializers.IntegerField(
        required=False,
        allow_null=True,
        min_value=0,
        max_value=2**32 - 1,
    )

    def validate_target_column(self, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip()


class EvaluationJobSerializer(serializers.ModelSerializer):
    """Safe evaluation status and provenance metadata.

    Metrics are served through the dedicated results endpoint. Internal paths,
    worker stderr and raw dataset values are never stored or serialized here.
    """

    owner_username = serializers.CharField(source="owner.username", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    source_dataset = serializers.PrimaryKeyRelatedField(read_only=True)
    synthetic_dataset = serializers.PrimaryKeyRelatedField(read_only=True)
    results_url = serializers.SerializerMethodField()

    class Meta:
        model = EvaluationJob
        fields = [
            "id",
            "owner_username",
            "source_dataset",
            "synthetic_dataset",
            "status",
            "status_display",
            "configuration",
            "metadata",
            "failure_code",
            "failure_message",
            "started_at",
            "completed_at",
            "duration_ms",
            "results_url",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_results_url(self, obj: EvaluationJob) -> str:
        url = reverse("evaluation-results", args=[obj.id])
        request = self.context.get("request")
        return request.build_absolute_uri(url) if request is not None else url


class EvaluationResultSerializer(serializers.ModelSerializer):
    """Aggregate metrics for one completed evaluation."""

    source_dataset = serializers.PrimaryKeyRelatedField(read_only=True)
    synthetic_dataset = serializers.PrimaryKeyRelatedField(read_only=True)
    metrics = serializers.JSONField(read_only=True)

    class Meta:
        model = EvaluationJob
        fields = [
            "id",
            "source_dataset",
            "synthetic_dataset",
            "status",
            "configuration",
            "metrics",
            "metadata",
            "completed_at",
        ]
        read_only_fields = fields


class EvaluationErrorSerializer(serializers.Serializer):
    """Safe 4xx/5xx evaluation error body."""

    code = serializers.CharField()
    message = serializers.CharField()

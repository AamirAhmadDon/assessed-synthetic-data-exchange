"""Serializers for synthetic generation requests and stored outputs."""

from __future__ import annotations

from django.conf import settings
from rest_framework import serializers
from rest_framework.reverse import reverse

from apps.synthesis.models import SyntheticDataset


class SyntheticDatasetSerializer(serializers.ModelSerializer):
    """Safe metadata for a generated dataset.

    The stored file and filesystem path are never serialized. Consumers use the
    authenticated download endpoint instead.
    """

    source_dataset = serializers.PrimaryKeyRelatedField(read_only=True)
    model_type_display = serializers.CharField(
        source="get_model_type_display",
        read_only=True,
    )
    download_url = serializers.SerializerMethodField()

    class Meta:
        model = SyntheticDataset
        fields = [
            "id",
            "source_dataset",
            "name",
            "model_type",
            "model_type_display",
            "random_seed",
            "generation_config",
            "generation_metadata",
            "schema",
            "row_count",
            "column_count",
            "file_size",
            "checksum_sha256",
            "duration_ms",
            "download_url",
            "created_at",
        ]
        read_only_fields = fields

    def get_download_url(self, obj: SyntheticDataset) -> str:
        url = reverse("synthetic-dataset-download", args=[obj.id])
        request = self.context.get("request")
        return request.build_absolute_uri(url) if request is not None else url


class SyntheticGenerationRequestSerializer(serializers.Serializer):
    """Validated model-selection and generation parameters."""

    model_type = serializers.ChoiceField(choices=SyntheticDataset.ModelType.choices)
    row_count = serializers.IntegerField(min_value=1)
    random_seed = serializers.IntegerField(
        required=False,
        allow_null=True,
        min_value=0,
        max_value=2**32 - 1,
    )
    name = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=200,
    )
    config = serializers.DictField(required=False)

    def validate_row_count(self, value: int) -> int:
        if value > settings.ASDE_SYNTHESIS_MAX_ROWS:
            raise serializers.ValidationError(
                "Requested row count exceeds the configured synthesis limit."
            )
        return value

    def validate_config(self, value: dict) -> dict:
        if not isinstance(value, dict):
            raise serializers.ValidationError("config must be a JSON object.")
        return value

    def validate(self, attrs: dict) -> dict:
        model_type = attrs["model_type"]
        config = attrs.get("config") or {}
        if model_type == SyntheticDataset.ModelType.GAUSSIAN_COPULA:
            if config:
                raise serializers.ValidationError(
                    {"config": ["Gaussian Copula does not accept model config values."]}
                )
            attrs["config"] = {}
            return attrs

        allowed = {"epochs", "batch_size"}
        unknown = sorted(set(config) - allowed)
        if unknown:
            raise serializers.ValidationError(
                {"config": [f"Unknown CTGAN option(s): {', '.join(unknown)}."]}
            )

        epochs = config.get("epochs", settings.ASDE_SYNTHESIS_CTGAN_DEFAULT_EPOCHS)
        batch_size = config.get(
            "batch_size",
            settings.ASDE_SYNTHESIS_CTGAN_DEFAULT_BATCH_SIZE,
        )
        if isinstance(epochs, bool) or not isinstance(epochs, int):
            raise serializers.ValidationError(
                {"config": {"epochs": ["epochs must be an integer."]}}
            )
        if not 1 <= epochs <= settings.ASDE_SYNTHESIS_CTGAN_MAX_EPOCHS:
            raise serializers.ValidationError(
                {
                    "config": {
                        "epochs": [
                            "epochs must be between 1 and "
                            f"{settings.ASDE_SYNTHESIS_CTGAN_MAX_EPOCHS}."
                        ]
                    }
                }
            )
        if isinstance(batch_size, bool) or not isinstance(batch_size, int):
            raise serializers.ValidationError(
                {"config": {"batch_size": ["batch_size must be an integer."]}}
            )
        if not (
            settings.ASDE_SYNTHESIS_CTGAN_MIN_BATCH_SIZE
            <= batch_size
            <= settings.ASDE_SYNTHESIS_CTGAN_MAX_BATCH_SIZE
        ):
            raise serializers.ValidationError(
                {
                    "config": {
                        "batch_size": [
                            "batch_size must be between "
                            f"{settings.ASDE_SYNTHESIS_CTGAN_MIN_BATCH_SIZE} and "
                            f"{settings.ASDE_SYNTHESIS_CTGAN_MAX_BATCH_SIZE}."
                        ]
                    }
                }
            )
        if batch_size % 10 != 0:
            raise serializers.ValidationError(
                {
                    "config": {
                        "batch_size": [
                            "batch_size must be a multiple of 10 for CTGAN."
                        ]
                    }
                }
            )

        attrs["config"] = {"epochs": epochs, "batch_size": batch_size}
        return attrs

    def validate_name(self, value: str) -> str:
        return value.strip()


class SynthesisErrorSerializer(serializers.Serializer):
    """Safe 4xx/5xx synthesis error body."""

    code = serializers.CharField()
    message = serializers.CharField()

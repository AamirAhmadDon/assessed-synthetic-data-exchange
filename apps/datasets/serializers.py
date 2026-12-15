"""Serializers for dataset upload and metadata responses."""

from __future__ import annotations

from pathlib import Path

from django.conf import settings
from rest_framework import serializers

from apps.datasets.exceptions import DatasetValidationFailed
from apps.datasets.models import Dataset
from apps.datasets.services.ingestion import create_dataset_from_upload
from apps.datasets.services.validators import DatasetValidationError


class DatasetSerializer(serializers.ModelSerializer):
    """Safe dataset metadata. The stored file and filesystem path are never exposed."""

    owner_username = serializers.CharField(source="owner.username", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    profile_status_display = serializers.CharField(
        source="get_profile_status_display",
        read_only=True,
    )

    class Meta:
        model = Dataset
        fields = [
            "id",
            "owner_username",
            "name",
            "description",
            "original_filename",
            "file_format",
            "file_size",
            "record_count",
            "column_count",
            "schema",
            "status",
            "status_display",
            "validation_errors",
            "profile_status",
            "profile_status_display",
            "profile_error",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class DatasetUploadSerializer(serializers.Serializer):
    """Multipart CSV upload request."""

    file = serializers.FileField(
        allow_empty_file=True,
        help_text="A UTF-8 (optionally BOM-prefixed) .csv file.",
    )
    name = serializers.CharField(
        max_length=200,
        required=False,
        allow_blank=True,
        help_text="Optional display name; defaults to the filename stem.",
    )
    description = serializers.CharField(
        max_length=5000,
        required=False,
        allow_blank=True,
    )

    def validate_file(self, value):
        filename = getattr(value, "name", "") or ""
        if Path(filename).suffix.lower() != ".csv":
            raise serializers.ValidationError("Only .csv files are supported.")

        max_size = settings.ASDE_MAX_UPLOAD_SIZE_BYTES
        size = getattr(value, "size", 0) or 0
        if size > max_size:
            if max_size >= 1024 * 1024:
                limit = f"{max_size / (1024 * 1024):.0f} MB"
            else:
                limit = f"{max_size / 1024:.0f} KB"
            raise serializers.ValidationError(f"File exceeds the maximum allowed size of {limit}.")
        return value

    def validate_name(self, value: str) -> str:
        return value.strip()

    def create(self, validated_data: dict) -> Dataset:
        request = self.context["request"]
        try:
            return create_dataset_from_upload(
                owner=request.user,
                uploaded_file=validated_data["file"],
                name=validated_data.get("name"),
                description=validated_data.get("description", ""),
            )
        except DatasetValidationError as exc:
            raise DatasetValidationFailed(exc.issue_dicts) from exc


class ValidationIssueSerializer(serializers.Serializer):
    """Structured ingestion issue used in OpenAPI documentation."""

    code = serializers.CharField()
    message = serializers.CharField()
    row_number = serializers.IntegerField(required=False)
    column = serializers.CharField(required=False)


class DatasetValidationErrorSerializer(serializers.Serializer):
    """Structured 400 response for rejected datasets."""

    code = serializers.CharField()
    message = serializers.CharField()
    errors = ValidationIssueSerializer(many=True)

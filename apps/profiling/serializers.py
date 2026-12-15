"""Serializers for profiling reports."""

from __future__ import annotations

from rest_framework import serializers

from apps.profiling.models import ProfilingReport


class ProfilingReportSerializer(serializers.ModelSerializer):
    """A stored profiling snapshot.

    ``column_statistics`` contains aggregate statistics and capped categorical
    frequencies. Values for directly identifying columns are redacted by the
    profiling engine.
    """

    class Meta:
        model = ProfilingReport
        fields = [
            "id",
            "dataset",
            "summary",
            "column_statistics",
            "quality_report",
            "sensitive_data",
            "engine_version",
            "duration_ms",
            "created_at",
        ]
        read_only_fields = fields

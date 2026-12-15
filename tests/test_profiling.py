"""Profiling engine and JSON serialization tests."""

from __future__ import annotations

import json
from decimal import Decimal

import numpy as np
import pandas as pd
import pytest

from apps.datasets.models import Dataset
from apps.profiling.models import ProfilingReport
from apps.profiling.services.engine import ProfilingError, create_profile_report
from apps.profiling.services.json_utils import to_json_safe

from tests.conftest import PROFILE_CSV

pytestmark = pytest.mark.django_db


def column(report, name):
    return next(item for item in report.column_statistics if item["column"] == name)


def test_numerical_categorical_missing_and_duplicate_statistics(create_dataset, user):
    dataset = create_dataset(user, content=PROFILE_CSV)
    report = create_profile_report(dataset)

    assert report.summary["total_records"] == 4
    assert report.summary["total_columns"] == 7
    assert report.summary["duplicate_record_count"] == 1
    assert report.summary["total_missing_values"] == 1
    assert report.summary["missing_value_percentage"] == pytest.approx(3.5714)
    assert report.quality_report["duplicate_record_count"] == 1
    assert report.quality_report["completeness_percentage"] == pytest.approx(96.4286)

    age = column(report, "age")
    assert age["data_type"] == "float"
    assert age["missing_count"] == 1
    assert age["missing_percentage"] == pytest.approx(25.0)
    assert age["mean"] == pytest.approx(33.6667, abs=0.001)
    assert age["median"] == pytest.approx(30.0)
    assert age["min"] == pytest.approx(30.0)
    assert age["max"] == pytest.approx(41.0)
    assert age["q1"] is not None
    assert age["q3"] is not None

    city = column(report, "city")
    assert city["data_type"] == "categorical"
    assert city["unique_count"] == 2
    assert city["top_values"][0]["value"] == "Paris"
    assert city["top_values"][0]["count"] == 3

    active = column(report, "active")
    assert active["data_type"] == "boolean"
    assert active["true_count"] == 3
    assert active["false_count"] == 1

    signup = column(report, "signup_date")
    assert signup["data_type"] == "datetime"
    assert signup["min"].startswith("2022-06-15")
    assert signup["max"].startswith("2023-01-01")


def test_sensitive_columns_are_flagged_and_direct_values_redacted(create_dataset, user):
    dataset = create_dataset(user, content=PROFILE_CSV)
    report = create_profile_report(dataset)

    email = column(report, "email")
    assert email["sensitive"]["inferred_classifications"] == ["direct_identifier"]
    assert email["sensitive"]["values_redacted_in_profile"] is True
    assert email["top_values"][0]["value"] == "[redacted]"

    customer_id = column(report, "customer_id")
    assert customer_id["sensitive"]["inferred_classifications"] == ["direct_identifier"]
    assert customer_id["values_redacted"] is True
    assert "mean" not in customer_id
    assert "min" not in customer_id
    assert "max" not in customer_id

    sensitive_names = {item["column"] for item in report.sensitive_data["columns"]}
    assert {"email", "age", "income", "city"}.issubset(sensitive_names)
    assert "detected_entities" in report.sensitive_data["columns"][0]
    assert "inferred_classifications" in report.sensitive_data["columns"][0]
    assert "not a guarantee" in report.sensitive_data["disclaimer"].lower() or (
        "does not guarantee" in report.sensitive_data["disclaimer"].lower()
    )

    serialized = json.dumps(report.column_statistics) + json.dumps(report.sensitive_data)
    assert "alice@example.com" not in serialized
    assert "bob@example.com" not in serialized


def test_report_is_json_serializable_and_round_trips(create_dataset, user):
    dataset = create_dataset(user, content=PROFILE_CSV)
    report = create_profile_report(dataset)

    for value in (
        report.summary,
        report.column_statistics,
        report.quality_report,
        report.sensitive_data,
    ):
        json.dumps(value)

    report.refresh_from_db()
    assert report.summary["total_records"] == 4
    assert isinstance(report.column_statistics, list)
    assert report.dataset_id == dataset.id


def test_value_level_entities_are_detected_without_name_hints(create_dataset, user):
    content = (
        b"contact,reference\n"
        b"person@example.com,123-45-6789\n"
        b"other@example.com,987-65-4321\n"
    )
    dataset = create_dataset(user, content=content)
    report = create_profile_report(dataset)

    contact = column(report, "contact")
    reference = column(report, "reference")
    contact_entities = set(contact["sensitive"]["detected_entity_types"])
    assert "EMAIL_ADDRESS" in contact_entities
    assert contact["values_redacted"] is True

    reference_entities = set(reference["sensitive"]["detected_entity_types"])
    assert "US_SSN" in reference_entities
    assert reference["values_redacted"] is True

    serialized = json.dumps(report.column_statistics)
    assert "person@example.com" not in serialized
    assert "123-45-6789" not in serialized


def test_column_classification_rules_are_configurable(create_dataset, user, settings):
    settings.ASDE_SENSITIVE_COLUMN_RULES = {
        "direct_identifier": ["mystery code"],
        "quasi_identifier": [],
        "sensitive_attribute": [],
    }
    dataset = create_dataset(user, content=b"mystery_code\nA1\nA2\n")
    report = create_profile_report(dataset)

    mystery = column(report, "mystery_code")
    assert mystery["sensitive"]["inferred_classifications"] == ["direct_identifier"]
    assert mystery["values_redacted"] is True


def test_all_missing_column_and_edge_case_dataset(create_dataset, user):
    dataset = create_dataset(user, content=b"a,b\n,1\n,2\n")
    report = create_profile_report(dataset)

    first = column(report, "a")
    assert first["data_type"] == "unknown"
    assert first["missing_count"] == 2
    assert first["missing_percentage"] == pytest.approx(100.0)
    assert "a" in report.quality_report["empty_columns"]
    assert report.summary["total_records"] == 2


def test_non_finite_numeric_values_are_handled(create_dataset, user):
    dataset = create_dataset(user, content=b"value\n1\ninf\n-inf\n")
    report = create_profile_report(dataset)
    value = column(report, "value")
    assert value["non_finite_count"] == 2
    assert value["mean"] == pytest.approx(1.0)
    assert value["min"] == pytest.approx(1.0)
    assert value["max"] == pytest.approx(1.0)
    assert report.quality_report["non_finite_numeric_values"] == 2
    json.dumps(report.column_statistics)


def test_reprofiling_retains_report_history(create_dataset, user):
    dataset = create_dataset(user, content=PROFILE_CSV)
    first = create_profile_report(dataset)
    second = create_profile_report(dataset)
    assert first.id != second.id
    assert ProfilingReport.objects.filter(dataset=dataset).count() == 2
    assert dataset.profiling_reports.order_by("-created_at").first().id == second.id


def test_profiling_requires_validated_dataset(create_dataset, user):
    dataset = create_dataset(user)
    dataset.status = Dataset.Status.UPLOADED
    dataset.save(update_fields=["status"])
    with pytest.raises(ProfilingError):
        create_profile_report(dataset)


def test_to_json_safe_converts_pandas_and_numpy_values():
    payload = {
        "numpy_int": np.int64(7),
        "numpy_float": np.float64(1.5),
        "nan": float("nan"),
        "inf": np.inf,
        "na": pd.NA,
        "nat": pd.NaT,
        "timestamp": pd.Timestamp("2024-01-02T03:04:05Z"),
        "numpy_datetime": np.datetime64("2024-02-03"),
        "decimal": Decimal("12.50"),
        "array": np.array([1, np.int64(2)]),
        "nested": {"value": np.bool_(True)},
    }
    safe = to_json_safe(payload)
    encoded = json.dumps(safe)

    assert safe["numpy_int"] == 7
    assert safe["numpy_float"] == 1.5
    assert safe["nan"] is None
    assert safe["inf"] is None
    assert safe["na"] is None
    assert safe["nat"] is None
    assert safe["timestamp"] == "2024-01-02T03:04:05+00:00"
    assert safe["array"] == [1, 2]
    assert safe["nested"]["value"] is True
    assert "NaN" not in encoded
    assert "Infinity" not in encoded

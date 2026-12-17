"""Worker-based PII detection tests (Sprint 2 Stage C)."""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest

from apps.ml_worker import MLWorkerClient
from apps.profiling.services.engine import create_profile_report
from apps.profiling.services.sensitive import (
    _PRESIDIO_ENTITIES,
    SensitiveAnalysisUnavailable,
    analyze_sensitive_data,
)
from workers.ml.pii import _validate_payload
from workers.ml.protocol import WorkerError

pytestmark = pytest.mark.django_db

PROJECT_ROOT = Path(__file__).resolve().parent.parent
REAL_WORKER_PYTHON = PROJECT_ROOT / ".venv-ml" / "Scripts" / "python.exe"

PII_CSV = (
    b"full_name,email,phone,pan_number,notes\n"
    b"Alice Sharma,alice@example.com,9841234567,123456789,hello\n"
    b"Bob Ray,bob@example.com,01-4412345,987654321,world\n"
)

UNIQUE_SOURCE_VALUE = "UNIQUE-SOURCE-7431"


class ModeClient:
    """Delegate to the real subprocess client while injecting fake modes."""

    def __init__(self, mode: str | None = None, extra: dict | None = None, **overrides):
        options = {
            "worker_python": sys.executable,
            "worker_module": "tests.fake_ml_worker",
            "timeout": 10,
        }
        options.update(overrides)
        self.mode = mode
        self.extra = dict(extra or {})
        self._client = MLWorkerClient(**options)
        self.last_payload: dict | None = None
        self.last_timeout = None

    def run(self, command, payload=None, *, timeout=None, request_id=None):
        payload = dict(payload or {})
        if self.mode:
            payload["mode"] = self.mode
        if self.extra:
            payload.update(self.extra)
        self.last_payload = payload
        self.last_timeout = timeout
        return self._client.run(
            command,
            payload,
            timeout=timeout,
            request_id=request_id,
        )


def profile(dataset, *, client=None):
    return create_profile_report(dataset, pii_client=client or ModeClient())


def detection(report, column_name, entity_type, source=None):
    item = next(
        entry
        for entry in report.sensitive_data["columns"]
        if entry["column"] == column_name
    )
    matches = [
        entry
        for entry in item["detected_entities"]
        if entry["entity_type"] == entity_type
        and (source is None or entry["source"] == source)
    ]
    assert matches, (column_name, entity_type, item["detected_entities"])
    return matches[0]


# ---------------------------------------------------------------------------
# Profiling integration with the fake worker
# ---------------------------------------------------------------------------


def test_worker_detections_are_merged_and_redacted(create_dataset, user):
    dataset = create_dataset(user, content=PII_CSV)

    report = profile(dataset)

    pan_detection = detection(report, "pan_number", "NP_PAN", source="presidio")
    assert pan_detection["match_count"] == 2
    assert pan_detection["sample_size"] == 2
    assert pan_detection["match_ratio"] == 1.0
    assert detection(report, "email", "EMAIL_ADDRESS", source="regex")["match_count"] == 2
    assert detection(report, "email", "EMAIL_ADDRESS", source="presidio")["match_count"] == 2

    pan_column = next(
        item for item in report.column_statistics if item["column"] == "pan_number"
    )
    assert pan_column["sensitive"]["values_redacted_in_profile"] is True
    assert pan_column["values_redacted"] is True
    assert "mean" not in pan_column

    method = report.sensitive_data["method"]
    assert method["presidio_enabled"] is True
    assert method["presidio_available"] is True
    assert method["presidio_error"] is False
    assert method["pii_worker_status"] == "ok"
    assert method["pii_worker_error_code"] is None
    assert method["pii_worker_engine"]["presidio_version"] == "2.2.366"
    assert method["pii_worker_engine"]["spacy_model"] == "en_core_web_sm"
    assert method["pii_worker_engine"]["phonenumbers_version"] == "9.0.45"
    assert method["pii_worker_value_cap"] == 2000
    assert method["sampling"]["strategy"] == "first_non_null_values_round_robin"
    assert method["sampling"]["worker_values_submitted"] == 10
    assert method["sampling"]["worker_columns_submitted"] == 5

    serialized = json.dumps(report.sensitive_data) + json.dumps(report.column_statistics)
    for raw_value in (
        "alice@example.com",
        "bob@example.com",
        "Alice Sharma",
        "9841234567",
        "01-4412345",
        "123456789",
        "987654321",
    ):
        assert raw_value not in serialized
    assert "alice@example.com" not in serialized


def test_worker_uses_configured_timeout_and_bounded_payload(
    create_dataset, user, settings
):
    settings.ASDE_PII_WORKER_TIMEOUT_SECONDS = 37
    settings.ASDE_PII_WORKER_MAX_VALUES = 120
    settings.ASDE_PII_WORKER_MAX_TEXT_LENGTH = 10
    client = ModeClient("pii_empty")
    dataset = create_dataset(user, content=PII_CSV)

    profile(dataset, client=client)

    assert client.last_timeout == 37
    payload = client.last_payload
    assert payload is not None
    assert payload["max_values"] == 120
    assert payload["max_columns"] == 200
    assert payload["max_text_length"] == 10
    assert payload["spacy_model"] == "en_core_web_sm"
    assert payload["language"] == "en"
    assert payload["entities"] == _PRESIDIO_ENTITIES
    assert all(
        len(value) <= 10
        for column in payload["columns"]
        for value in column["values"]
    )
    pan_payload = next(
        column
        for column in payload["columns"]
        if "pan number" in column["context"]
    )
    assert "pan" in pan_payload["context"]


def test_worker_sampling_is_round_robin_and_records_incomplete_coverage(
    create_dataset, user, settings
):
    settings.ASDE_SENSITIVE_VALUE_SAMPLE_SIZE = 10
    settings.ASDE_PII_WORKER_COLUMN_SAMPLE_SIZE = 2
    settings.ASDE_PII_WORKER_MAX_VALUES = 4
    content = (
        b"alpha,beta,gamma\n"
        b"A1,B1,C1\n"
        b"A2,B2,C2\n"
        b"A3,B3,C3\n"
        b"A4,B4,C4\n"
        b"A5,B5,C5\n"
    )
    dataset = create_dataset(user, content=content)
    client = ModeClient("pii_empty")

    report = profile(dataset, client=client)

    payload = client.last_payload
    selected = {
        column["column_index"]: column["values"] for column in payload["columns"]
    }
    assert selected == {0: ["A1", "A2"], 1: ["B1"], 2: ["C1"]}
    sampling = report.sensitive_data["method"]["sampling"]
    assert sampling["worker_per_column_sample_limit"] == 2
    assert sampling["worker_value_cap"] == 4
    assert sampling["worker_columns_submitted"] == 3
    assert sampling["worker_values_submitted"] == 4
    assert sampling["worker_values_omitted_by_cap"] == 2
    assert sampling["worker_incomplete_coverage"] is True
    assert sampling["dataset_value_coverage_incomplete"] is False


def test_worker_timeout_falls_back_to_regex_with_safe_metadata(
    create_dataset, user, settings, caplog
):
    settings.ASDE_PII_WORKER_TIMEOUT_SECONDS = 0.3
    dataset = create_dataset(user, content=PII_CSV)
    client = ModeClient("sleep", extra={"seconds": 5})

    with caplog.at_level("DEBUG"):
        report = profile(dataset, client=client)

    method = report.sensitive_data["method"]
    assert method["presidio_enabled"] is True
    assert method["presidio_available"] is False
    assert method["presidio_error"] is True
    assert method["pii_worker_status"] == "timeout"
    assert method["regex_fallback"] is True
    detection(report, "email", "EMAIL_ADDRESS", source="regex")
    serialized = json.dumps(report.sensitive_data) + json.dumps(report.column_statistics)
    assert "alice@example.com" not in serialized
    assert "ALICE-SENSITIVE-VALUE" not in caplog.text


def test_worker_unavailable_falls_back_to_regex(create_dataset, user, tmp_path):
    dataset = create_dataset(user, content=PII_CSV)
    client = ModeClient(worker_python=tmp_path / "missing-python.exe")

    report = profile(dataset, client=client)

    method = report.sensitive_data["method"]
    assert method["presidio_available"] is False
    assert method["presidio_error"] is True
    assert method["pii_worker_status"] == "unavailable"
    detection(report, "email", "EMAIL_ADDRESS", source="regex")
    assert dataset.profile_status == dataset.ProfileStatus.COMPLETED


def test_worker_error_message_cannot_leak_raw_values(
    create_dataset, user, caplog
):
    content = (
        f"full_name,email,notes\nAlice,{UNIQUE_SOURCE_VALUE}@example.com,hello\n"
    ).encode()
    dataset = create_dataset(user, content=content)
    client = ModeClient(
        "error",
        extra={
            "code": "pii_engine_unavailable",
            "message": f"worker failed for {UNIQUE_SOURCE_VALUE}",
        },
    )

    with caplog.at_level("DEBUG"):
        report = profile(dataset, client=client)

    method = report.sensitive_data["method"]
    assert method["pii_worker_status"] == "command_error"
    assert method["pii_worker_error_code"] == "pii_engine_unavailable"
    assert method["presidio_error"] is True
    detection(report, "email", "EMAIL_ADDRESS", source="regex")
    serialized = json.dumps(report.sensitive_data) + json.dumps(report.column_statistics)
    assert UNIQUE_SOURCE_VALUE not in serialized
    assert UNIQUE_SOURCE_VALUE not in caplog.text
    assert f"{UNIQUE_SOURCE_VALUE}@example.com" not in caplog.text


def test_worker_malformed_protocol_falls_back(create_dataset, user, caplog):
    dataset = create_dataset(user, content=PII_CSV)
    client = ModeClient("malformed_json")

    with caplog.at_level("DEBUG"):
        report = profile(dataset, client=client)

    method = report.sensitive_data["method"]
    assert method["pii_worker_status"] == "protocol_error"
    assert method["presidio_error"] is True
    detection(report, "email", "EMAIL_ADDRESS", source="regex")
    assert "alice@example.com" not in caplog.text


@pytest.mark.parametrize(
    "mode",
    [
        "pii_wrong_column_index",
        "pii_missing_column",
        "pii_duplicate_column",
        "pii_wrong_sample_size",
        "pii_count_exceeds_sample",
        "pii_unknown_entity",
        "pii_negative_count",
        "pii_bad_detection_shape",
        "pii_leak_entity",
        "pii_leak_engine",
        "pii_wrong_column_count",
        "pii_wrong_value_count",
        "pii_wrong_entity_summary",
        "pii_duplicate_zero_detection",
        "pii_bool_column_count",
    ],
)
def test_tampered_worker_result_is_rejected(
    create_dataset, user, mode, caplog
):
    content = (
        f"full_name,email,phone,pan_number,notes\n"
        f"Alice Sharma,{UNIQUE_SOURCE_VALUE}@example.com,9841234567,123456789,hello\n"
        f"Bob Ray,bob@example.com,01-4412345,987654321,world\n"
    ).encode()
    dataset = create_dataset(user, content=content)
    client = ModeClient(mode)

    with caplog.at_level("DEBUG"):
        report = profile(dataset, client=client)

    method = report.sensitive_data["method"]
    assert method["pii_worker_status"] == "invalid_result"
    assert method["presidio_error"] is True
    assert method["presidio_available"] is False
    detection(report, "email", "EMAIL_ADDRESS", source="regex")
    serialized = json.dumps(report.sensitive_data) + json.dumps(report.column_statistics)
    assert "ALICE-SENSITIVE-VALUE" not in serialized
    assert UNIQUE_SOURCE_VALUE not in caplog.text


def test_unknown_extra_worker_fields_are_not_copied(create_dataset, user):
    dataset = create_dataset(user, content=PII_CSV)

    report = profile(dataset, client=ModeClient("pii_leak_extra"))

    method = report.sensitive_data["method"]
    assert method["pii_worker_status"] == "ok"
    assert method["presidio_available"] is True
    sensitive_serialized = json.dumps(report.sensitive_data)
    serialized = sensitive_serialized + json.dumps(report.column_statistics)
    assert "ALICE-SENSITIVE-VALUE" not in serialized
    assert "raw_values" not in sensitive_serialized
    assert '"value"' not in sensitive_serialized


def test_empty_worker_result_still_reports_worker_success(create_dataset, user):
    dataset = create_dataset(user, content=PII_CSV)

    report = profile(dataset, client=ModeClient("pii_empty"))

    method = report.sensitive_data["method"]
    assert method["pii_worker_status"] == "ok"
    assert method["presidio_available"] is True
    assert method["presidio_error"] is False
    assert all(
        item["source"] == "regex"
        for column in report.sensitive_data["columns"]
        for item in column["detected_entities"]
    )


def test_disabled_worker_skips_subprocess_and_uses_regex(
    create_dataset, user, settings
):
    settings.ASDE_ENABLE_PRESIDIO = False
    dataset = create_dataset(user, content=PII_CSV)
    client = ModeClient("exit")

    report = profile(dataset, client=client)

    assert client.last_payload is None
    method = report.sensitive_data["method"]
    assert method["presidio_enabled"] is False
    assert method["presidio_available"] is False
    assert method["presidio_error"] is False
    assert method["pii_worker_status"] == "disabled"
    detection(report, "email", "EMAIL_ADDRESS", source="regex")


def test_disabled_regex_fallback_fails_profiling_safely(
    create_dataset, user, settings
):
    from apps.profiling.services.engine import ProfilingError

    settings.ASDE_PII_FALLBACK_TO_REGEX = False
    dataset = create_dataset(user, content=PII_CSV)

    with pytest.raises(ProfilingError, match="regex fallback is disabled"):
        profile(dataset, client=ModeClient("exit"))

    dataset.refresh_from_db()
    assert dataset.profile_status == dataset.ProfileStatus.FAILED
    assert "regex fallback is disabled" in dataset.profile_error
    assert "alice@example.com" not in dataset.profile_error
    assert dataset.profiling_reports.count() == 0


def test_analyze_sensitive_data_raises_when_fallback_disabled(
    settings
):
    settings.ASDE_PII_FALLBACK_TO_REGEX = False
    import pandas as pd

    df = pd.DataFrame({"email": ["alice@example.com"]})
    with pytest.raises(SensitiveAnalysisUnavailable):
        analyze_sensitive_data(df, client=ModeClient("exit"))


def test_method_limitations_document_unsupported_nepal_values(create_dataset, user):
    dataset = create_dataset(user, content=PII_CSV)

    report = profile(dataset)

    limitations = " ".join(report.sensitive_data["limitations"]).lower()
    assert "devanagari" in limitations
    assert "citizenship" in limitations
    assert "context-gated" in limitations
    assert "incomplete" in limitations
    assert "does not guarantee" in report.sensitive_data["disclaimer"].lower()


def test_organization_detection_does_not_redact_by_itself():
    from types import SimpleNamespace

    import pandas as pd

    class OrganizationClient:
        def run(self, command, payload, *, timeout=None, request_id=None):
            assert command == "pii"
            columns = [
                {
                    "column_index": column["column_index"],
                    "sample_size": len(column["values"]),
                    "detections": [
                        {"entity_type": "ORGANIZATION", "match_count": 1}
                    ],
                }
                for column in payload["columns"]
            ]
            return SimpleNamespace(
                result={
                    "columns": columns,
                    "column_count": len(columns),
                    "value_count": sum(item["sample_size"] for item in columns),
                    "detected_entity_types": ["ORGANIZATION"],
                    "engine": {
                        "presidio_version": "2.2.366",
                        "spacy_version": "3.8.21",
                        "spacy_model": "en_core_web_sm",
                        "spacy_model_version": "3.8.0",
                        "phonenumbers_version": "9.0.45",
                        "python_version": "3.12.10",
                    },
                }
            )

    analysis = analyze_sensitive_data(
        pd.DataFrame({"employer": ["Acme Corporation", "Nepal Telecom"]}),
        client=OrganizationClient(),
    )

    column = analysis["columns"][0]
    assert column["column"] == "employer"
    assert column["values_redacted_in_profile"] is False
    assert column["detected_entities"][0]["entity_type"] == "ORGANIZATION"


# ---------------------------------------------------------------------------
# API contract
# ---------------------------------------------------------------------------


def test_api_profile_exposes_worker_metadata_and_redacts_values(
    auth_client, upload_csv, monkeypatch
):
    monkeypatch.setattr(
        "apps.profiling.services.sensitive.MLWorkerClient",
        lambda: ModeClient(),
    )
    upload = auth_client.post(
        "/api/v1/datasets/",
        {"file": upload_csv(PII_CSV, filename="pii.csv"), "name": "PII API data"},
        format="multipart",
    )
    assert upload.status_code == 201
    dataset_id = upload.data["id"]

    report = auth_client.get(f"/api/v1/datasets/{dataset_id}/profile/")
    assert report.status_code == 200
    sensitive = report.data["sensitive_data"]
    assert sensitive["method"]["pii_worker_status"] == "ok"
    assert sensitive["method"]["presidio_available"] is True
    assert sensitive["method"]["pii_worker_engine"]["spacy_model"] == "en_core_web_sm"
    assert sensitive["method"]["sampling"]["worker_values_submitted"] == 10
    assert sensitive["detected_entity_types"]
    assert any("Devanagari" in item for item in sensitive["limitations"])

    rendered = json.dumps(report.data, default=str)
    for raw_value in (
        "Alice Sharma",
        "alice@example.com",
        "9841234567",
        "01-4412345",
        "123456789",
        "987654321",
    ):
        assert raw_value not in rendered


def test_api_profile_degrades_safely_when_worker_errors(
    auth_client, upload_csv, monkeypatch
):
    monkeypatch.setattr(
        "apps.profiling.services.sensitive.MLWorkerClient",
        lambda: ModeClient(
            "error",
            extra={"code": "pii_engine_unavailable", "message": "secret-value"},
        ),
    )
    upload = auth_client.post(
        "/api/v1/datasets/",
        {"file": upload_csv(PII_CSV, filename="pii.csv"), "name": "PII fallback"},
        format="multipart",
    )
    assert upload.status_code == 201
    dataset_id = upload.data["id"]

    report = auth_client.get(f"/api/v1/datasets/{dataset_id}/profile/")
    assert report.status_code == 200
    method = report.data["sensitive_data"]["method"]
    assert method["pii_worker_status"] == "command_error"
    assert method["pii_worker_error_code"] == "pii_engine_unavailable"
    assert method["presidio_error"] is True
    assert method["regex_fallback"] is True
    assert "secret-value" not in json.dumps(report.data, default=str)


# ---------------------------------------------------------------------------
# Worker payload validation (runs in the core environment)
# ---------------------------------------------------------------------------


def valid_payload() -> dict:
    return {
        "columns": [
            {
                "column_index": 0,
                "context": ["pan", "number"],
                "values": ["Alice", "123456789"],
            }
        ],
        "entities": ["PERSON", "NP_PAN"],
        "max_values": 2000,
        "max_columns": 200,
        "max_text_length": 1000,
        "spacy_model": "en_core_web_sm",
        "language": "en",
    }


def test_worker_pii_payload_validation_accepts_valid_request():
    normalized = _validate_payload(valid_payload())

    assert normalized["spacy_model"] == "en_core_web_sm"
    assert normalized["entities"] == ["PERSON", "NP_PAN"]
    assert normalized["columns"][0]["context"] == ["pan", "number"]
    assert normalized["columns"][0]["values"] == ["Alice", "123456789"]


@pytest.mark.parametrize(
    "mutator",
    [
        lambda payload: payload.update({"entities": ["RAW_VALUE_LEAK"]}),
        lambda payload: payload.update({"entities": ["PERSON", "PERSON"]}),
        lambda payload: payload.update({"entities": []}),
        lambda payload: payload.update({"spacy_model": "../evil"}),
        lambda payload: payload.update({"language": "ne"}),
        lambda payload: payload.update({"columns": []}),
        lambda payload: payload.update({"max_values": 1}),
        lambda payload: payload.update({"max_text_length": 5}),
        lambda payload: payload["columns"][0].update({"column_index": 999}),
        lambda payload: payload["columns"][0].update({"values": ["\x00bad"]}),
        lambda payload: payload["columns"][0].update({"context": ["x" * 101]}),
        lambda payload: payload["columns"].append(
            {
                "column_index": 0,
                "context": [],
                "values": ["duplicate"],
            }
        ),
    ],
)
def test_worker_pii_payload_validation_rejects_invalid_requests(mutator):
    payload = valid_payload()
    mutator(payload)

    with pytest.raises(WorkerError):
        _validate_payload(copy.deepcopy(payload))


# ---------------------------------------------------------------------------
# Real worker smoke tests
# ---------------------------------------------------------------------------


def _require_real_worker():
    if not REAL_WORKER_PYTHON.is_file():
        pytest.skip("ML worker environment is not installed")


def test_real_worker_pii_detection_and_aggregate_response():
    _require_real_worker()
    client = MLWorkerClient(worker_python=REAL_WORKER_PYTHON, timeout=120)
    payload = {
        "columns": [
            {
                "column_index": 0,
                "context": ["full", "name"],
                "values": ["Alice Sharma", "Ram Bahadur"],
            },
            {
                "column_index": 1,
                "context": ["email"],
                "values": ["alice@example.com"],
            },
            {
                "column_index": 2,
                "context": ["phone"],
                "values": [
                    "9841234567",
                    "+977-9841234567",
                    "+977 1 4412345",
                    "01-4412345",
                    "014412345",
                    "061-512345",
                    "9779841234567",
                    "009779841234567",
                    "+977-01-4412345",
                    "Call +977-9841234567 now",
                    "Phone: 061-512345.",
                    "123456789",
                    "1234567890",
                    "2024-01-01",
                    "01/01/2024",
                    "12-34-56789",
                    "01-01-2020",
                ],
            },
            {
                "column_index": 3,
                "context": ["pan", "number"],
                "values": ["123456789"],
            },
            {
                "column_index": 4,
                "context": ["reference"],
                "values": ["123456789"],
            },
            {
                "column_index": 5,
                "context": ["reference"],
                "values": ["PAN 123456789"],
            },
            {
                "column_index": 6,
                "context": ["reference"],
                "values": ["12-34-56789"],
            },
            {
                "column_index": 7,
                "context": ["name"],
                "values": ["राम बहादुर"],
            },
            {
                "column_index": 8,
                "context": [
                    "permanent account number",
                    "permanent",
                    "account",
                    "number",
                ],
                "values": ["123456789"],
            },
            {
                "column_index": 9,
                "context": ["reference"],
                "values": ["tax 123456789"],
            },
            {
                "column_index": 10,
                "context": ["citizenship", "number"],
                "values": ["12-34-56789-12345"],
            },
        ],
        "entities": list(_PRESIDIO_ENTITIES),
        "max_values": 2000,
        "max_columns": 200,
        "max_text_length": 1000,
        "spacy_model": "en_core_web_sm",
        "language": "en",
    }

    response = client.run("pii", payload, timeout=120)
    result = response.result
    by_index = {
        item["column_index"]: {
            detection["entity_type"]: detection["match_count"]
            for detection in item["detections"]
        }
        for item in result["columns"]
    }

    assert by_index[0]["PERSON"] == 2
    assert by_index[1]["EMAIL_ADDRESS"] == 1
    assert by_index[2]["PHONE_NUMBER"] == 11
    assert by_index[3]["NP_PAN"] == 1
    assert "NP_PAN" not in by_index[4]
    assert by_index[5]["NP_PAN"] == 1
    assert "NP_PAN" not in by_index[6]
    assert "PERSON" not in by_index[7]
    assert by_index[8]["NP_PAN"] == 1
    assert by_index[9]["NP_PAN"] == 1
    assert "NP_PAN" not in by_index[10]
    assert "PERSON" not in by_index[10]

    assert result["engine"]["presidio_version"] == "2.2.366"
    assert result["engine"]["spacy_model"] == "en_core_web_sm"
    assert result["engine"]["phonenumbers_version"] == "9.0.45"
    assert response.meta["worker_version"] == "0.4.0"
    serialized = json.dumps(result, ensure_ascii=False)
    for raw_value in (
        "Alice Sharma",
        "Ram Bahadur",
        "alice@example.com",
        "9841234567",
        "+977-9841234567",
        "+977 1 4412345",
        "01-4412345",
        "014412345",
        "061-512345",
        "9779841234567",
        "009779841234567",
        "+977-01-4412345",
        "Call +977-9841234567 now",
        "Phone: 061-512345.",
        "1234567890",
        "2024-01-01",
        "01/01/2024",
        "12-34-56789",
        "01-01-2020",
        "123456789",
        "12-34-56789-12345",
        "राम बहादुर",
    ):
        assert raw_value not in serialized


def test_real_worker_profiling_end_to_end(create_dataset, user):
    _require_real_worker()
    content = (
        b"full_name,email,phone,pan_number\n"
        b"Alice Sharma,alice@example.com,9841234567,123456789\n"
        b"Ram Bahadur,ram@example.com,01-4412345,987654321\n"
    )
    dataset = create_dataset(user, content=content)
    client = MLWorkerClient(worker_python=REAL_WORKER_PYTHON, timeout=120)

    report = create_profile_report(dataset, pii_client=client)

    method = report.sensitive_data["method"]
    assert method["pii_worker_status"] == "ok"
    assert method["presidio_available"] is True
    assert method["presidio_error"] is False
    assert method["pii_worker_engine"]["spacy_model"] == "en_core_web_sm"
    detection(report, "full_name", "PERSON", source="presidio")
    detection(report, "phone", "PHONE_NUMBER", source="presidio")
    detection(report, "pan_number", "NP_PAN", source="presidio")
    detection(report, "email", "EMAIL_ADDRESS", source="presidio")

    serialized = json.dumps(report.sensitive_data) + json.dumps(report.column_statistics)
    for raw_value in (
        "Alice Sharma",
        "Ram Bahadur",
        "alice@example.com",
        "ram@example.com",
        "9841234567",
        "01-4412345",
        "123456789",
        "987654321",
    ):
        assert raw_value not in serialized

"""End-to-end Sprint 3B exchange delivery, audit and schema integration tests."""

from __future__ import annotations

import json
import uuid

import pytest

from apps.exchange.models import ExchangeAuditEvent
from apps.synthesis.models import SyntheticDataset
from tests.conftest import VALID_CSV
from tests.exchange_helpers import (
    AUDIT_URL,
    BASE_URL,
    HISTORY_URL,
    action_url,
    client_for,
    create_evaluation,
    create_synthetic,
    request_url,
)

pytestmark = [pytest.mark.django_db, pytest.mark.integration]


def _stream_bytes(response) -> bytes:
    return b"".join(response.streaming_content)


def test_complete_exchange_delivery_report_and_audit_flow(
    auth_client,
    other_auth_client,
    admin_client,
    create_dataset,
    user,
    other_user,
    django_user_model,
):
    dataset = create_dataset(other_user, content=VALID_CSV, name="Integration source")
    synthetic = create_synthetic(dataset, name="Integration synthetic")
    evaluation = create_evaluation(synthetic, marker="integration-report")

    created = auth_client.post(
        BASE_URL,
        {
            "synthetic_dataset": str(synthetic.id),
            "justification": "Integration access request",
        },
        format="json",
    )
    assert created.status_code == 201
    request_id = created.data["id"]
    assert created.data["status"] == "pending"

    pending_report = auth_client.get(action_url(request_id, "evaluation-report"))
    assert pending_report.status_code == 409
    pending_download = auth_client.get(action_url(request_id, "download"))
    assert pending_download.status_code == 409

    approved = other_auth_client.post(
        action_url(request_id, "approve"), format="json"
    )
    assert approved.status_code == 200
    assert approved.data["status"] == "approved"

    report = auth_client.get(action_url(request_id, "evaluation-report"))
    assert report.status_code == 200
    assert report.data["id"] == str(evaluation.id)
    assert report.data["selection"] == "latest_completed"
    assert report.data["exchange_request"] == request_id
    assert report.data["metrics"]["summary"]["marker"] == "integration-report"

    download = auth_client.get(action_url(request_id, "download"))
    assert download.status_code == 200
    assert download["Content-Disposition"].startswith(
        'attachment; filename="integration-synthetic-'
    )
    assert download["Cache-Control"] == "private, no-store"
    assert _stream_bytes(download) == VALID_CSV

    requester_history = auth_client.get(HISTORY_URL)
    assert requester_history.status_code == 200
    assert requester_history.data["count"] == 1
    assert requester_history.data["results"][0]["id"] == request_id
    assert requester_history.data["results"][0]["status"] == "approved"

    owner_history = other_auth_client.get(HISTORY_URL)
    assert owner_history.data["count"] == 1
    assert owner_history.data["results"][0]["id"] == request_id

    requester_audit = auth_client.get(AUDIT_URL)
    assert requester_audit.status_code == 200
    assert requester_audit.data["count"] == 4
    assert {
        item["event_type"]
        for item in requester_audit.data["results"]
    } == {
        "request_created",
        "request_approved",
        "dataset_downloaded",
        "evaluation_report_accessed",
    }
    owner_audit = other_auth_client.get(AUDIT_URL)
    assert owner_audit.data["count"] == 4
    admin_audit = admin_client.get(AUDIT_URL)
    assert admin_audit.data["count"] == 4

    audit_payload = admin_audit.content.decode()
    assert "Integration access request" not in audit_payload
    assert str(synthetic.file.name) not in audit_payload
    assert "Paris" not in audit_payload
    assert "Berlin" not in audit_payload

    report_event = ExchangeAuditEvent.objects.get(
        event_type="evaluation_report_accessed"
    )
    assert report_event.actor_id == user.id
    assert report_event.metadata == {
        "evaluation_id": str(evaluation.id),
        "selection": "latest_completed",
        "evaluation_status": "completed",
    }
    download_event = ExchangeAuditEvent.objects.get(
        event_type="dataset_downloaded"
    )
    assert download_event.actor_id == user.id
    assert download_event.metadata == {
        "file_size": len(VALID_CSV),
        "checksum_verified": True,
    }

    # Owner/admin keep their existing synthetic download endpoint but do not
    # gain access to the requester-only exchange download endpoint.
    for client in (other_auth_client, admin_client):
        assert client.get(action_url(request_id, "download")).status_code == 404
        existing = client.get(f"/api/v1/synthetic/{synthetic.id}/download/")
        assert existing.status_code == 200
        assert _stream_bytes(existing) == VALID_CSV

    # Unrelated users see nothing and cannot confirm resource existence.
    outsider = django_user_model.objects.create_user(
        username="charlie",
        email="charlie@example.com",
        password="StrongTestPass123!",
    )
    outsider_client = client_for(outsider)
    assert outsider_client.get(HISTORY_URL).data["count"] == 0
    assert outsider_client.get(AUDIT_URL).data["count"] == 0
    assert outsider_client.get(request_url(request_id)).status_code == 404
    assert outsider_client.get(action_url(request_id, "download")).status_code == 404
    assert (
        outsider_client.get(action_url(request_id, "evaluation-report")).status_code
        == 404
    )

    # Already-decided requests cannot be changed and do not emit extra events.
    event_count = ExchangeAuditEvent.objects.count()
    assert (
        other_auth_client.post(
            action_url(request_id, "approve"), format="json"
        ).status_code
        == 409
    )
    assert auth_client.delete(request_url(request_id)).status_code == 405
    assert ExchangeAuditEvent.objects.count() == event_count


def test_api_root_and_openapi_schema_document_sprint3b_endpoints(api_client):
    schema_response = api_client.get("/api/schema/", {"format": "json"})
    assert schema_response.status_code == 200
    schema = json.loads(schema_response.content)
    paths = schema["paths"]

    for path in (
        "/api/v1/exchange/requests/{id}/download/",
        "/api/v1/exchange/requests/{id}/evaluation-report/",
        "/api/v1/exchange/history/",
        "/api/v1/exchange/audit-events/",
    ):
        assert path in paths, path

    download_operation = paths["/api/v1/exchange/requests/{id}/download/"]["get"]
    assert download_operation["tags"] == ["exchange"]
    assert "200" in download_operation["responses"]
    assert "text/csv" in download_operation["responses"]["200"]["content"]
    assert "401" in download_operation["responses"]
    assert "404" in download_operation["responses"]
    assert "409" in download_operation["responses"]
    assert set(paths["/api/v1/exchange/requests/{id}/download/"]) == {"get"}

    report_operation = paths[
        "/api/v1/exchange/requests/{id}/evaluation-report/"
    ]["get"]
    assert report_operation["tags"] == ["exchange"]
    query_params = {
        parameter["name"]: parameter
        for parameter in report_operation["parameters"]
        if parameter["in"] == "query"
    }
    assert "evaluation" in query_params
    assert query_params["evaluation"]["schema"]["format"] == "uuid"
    assert set(
        paths["/api/v1/exchange/requests/{id}/evaluation-report/"]
    ) == {"get"}

    for path in (
        "/api/v1/exchange/history/",
        "/api/v1/exchange/audit-events/",
    ):
        assert set(paths[path]) == {"get"}
        assert paths[path]["get"]["tags"] == ["exchange"]
        parameter_names = {
            parameter["name"] for parameter in paths[path]["get"]["parameters"]
        }
        assert {"page", "page_size"}.issubset(parameter_names)
    assert {
        parameter["name"]
        for parameter in paths["/api/v1/exchange/audit-events/"]["get"][
            "parameters"
        ]
    }.issuperset(
        {
            "event_type",
            "exchange_request",
            "synthetic_dataset",
            "actor",
            "created_after",
            "created_before",
        }
    )
    assert {
        parameter["name"]
        for parameter in paths["/api/v1/exchange/history/"]["get"]["parameters"]
    }.issuperset(
        {
            "status",
            "synthetic_dataset",
            "role",
            "created_after",
            "created_before",
        }
    )

    tags = {tag["name"] for tag in schema.get("tags", [])}
    assert "exchange" in tags
    exchange_tag = next(
        tag for tag in schema["tags"] if tag["name"] == "exchange"
    )
    assert "audit" in exchange_tag["description"].lower()
    assert "download" in exchange_tag["description"].lower()

    schema_names = set(schema["components"]["schemas"])
    assert "ExchangeAuditEvent" in schema_names
    assert "ExchangeEvaluationReport" in schema_names
    assert "ExchangeReportError" in schema_names
    audit_schema_fields = schema["components"]["schemas"][
        "ExchangeAuditEvent"
    ]["properties"]
    assert "metadata" in audit_schema_fields
    assert "event_type" in audit_schema_fields

    root = api_client.get("/api/v1/")
    assert root.status_code == 200
    assert root.data["exchange_requests"].endswith(BASE_URL)
    assert root.data["exchange_history"].endswith(HISTORY_URL)
    assert root.data["exchange_audit_events"].endswith(AUDIT_URL)

    # New endpoints stay unavailable anonymously and never expose writes.
    random_id = uuid.uuid4()
    for path in (
        action_url(random_id, "download"),
        action_url(random_id, "evaluation-report"),
        HISTORY_URL,
        AUDIT_URL,
    ):
        assert api_client.get(path).status_code == 401
        assert api_client.post(path, {}, format="json").status_code == 401

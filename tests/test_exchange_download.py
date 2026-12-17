"""Secure synthetic dataset delivery tests (Sprint 3B)."""

from __future__ import annotations

import hashlib
import json
import re
import uuid

import pytest
from rest_framework.authtoken.models import Token

from apps.exchange.exceptions import ExchangeAuditError
from apps.exchange.models import ExchangeAuditEvent
from apps.exchange.services.requests import (
    approve_exchange_request,
    cancel_exchange_request,
    reject_exchange_request,
)
from apps.synthesis.models import SyntheticDataset
from tests.conftest import VALID_CSV
from tests.exchange_helpers import (
    action_url,
    create_approved,
    create_pending,
    create_synthetic,
)

pytestmark = pytest.mark.django_db


def _content(response) -> bytes:
    try:
        return b"".join(response.streaming_content)
    finally:
        # Do not call response.close(): Django's FileResponse.close() sends
        # request_finished, which closes the test DB connection. Close only
        # the underlying file handle.
        file_to_stream = getattr(response, "file_to_stream", None)
        if file_to_stream is not None:
            file_to_stream.close()


def _all_header_values(response) -> str:
    return "\n".join(
        f"{key}: {value}" for key, value in response.items()
    )


def test_approved_requester_downloads_private_csv_with_safe_headers_and_audit(
    auth_client, create_dataset, user, other_user
):
    dataset = create_dataset(other_user, content=VALID_CSV, name="Source data")
    synthetic = create_synthetic(dataset, name="Synthetic exchange dataset")
    request = create_approved(user, synthetic, approver=other_user)
    token, _ = Token.objects.get_or_create(user=user)

    response = auth_client.get(action_url(request.id, "download"))

    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/csv")
    disposition = response["Content-Disposition"]
    assert disposition.startswith('attachment; filename="')
    match = re.fullmatch(
        r'attachment; filename="synthetic-exchange-dataset-[0-9a-f]{8}\.csv"',
        disposition,
    )
    assert match is not None
    assert str(synthetic.file.name) not in disposition
    assert "media" not in disposition.lower()
    assert response["Cache-Control"] == "private, no-store"
    assert response["X-Content-Type-Options"] == "nosniff"
    assert response.get("Set-Cookie") is None
    assert token.key not in _all_header_values(response)
    assert response.streaming is True

    body = _content(response)
    assert body == VALID_CSV
    assert hashlib.sha256(body).hexdigest() == synthetic.checksum_sha256

    events = list(
        ExchangeAuditEvent.objects.filter(exchange_request=request).order_by(
            "created_at"
        )
    )
    assert [event.event_type for event in events] == [
        "request_created",
        "request_approved",
        "dataset_downloaded",
    ]
    download_event = events[-1]
    assert download_event.actor_id == user.id
    assert download_event.exchange_request_id == request.id
    assert download_event.synthetic_dataset_id == synthetic.id
    assert download_event.metadata == {
        "file_size": len(VALID_CSV),
        "checksum_verified": True,
    }
    rendered_event = json.dumps(download_event.metadata)
    assert token.key not in rendered_event
    assert str(synthetic.file.name) not in rendered_event
    assert "Paris" not in rendered_event


def test_download_requires_authentication_and_records_no_audit(
    api_client, create_dataset, user, other_user
):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)
    request = create_approved(user, synthetic, approver=other_user)
    before = ExchangeAuditEvent.objects.count()

    response = api_client.get(action_url(request.id, "download"))

    assert response.status_code == 401
    assert ExchangeAuditEvent.objects.count() == before


def test_download_is_requester_only_for_other_users_owner_and_admin(
    auth_client,
    other_auth_client,
    admin_client,
    create_dataset,
    user,
    other_user,
    django_user_model,
):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)
    request = create_approved(user, synthetic, approver=other_user)
    outsider = django_user_model.objects.create_user(
        username="charlie",
        email="charlie@example.com",
        password="StrongTestPass123!",
    )
    from tests.exchange_helpers import client_for

    outsider_client = client_for(outsider)
    before = ExchangeAuditEvent.objects.count()

    for client in (outsider_client, other_auth_client, admin_client):
        response = client.get(action_url(request.id, "download"))
        assert response.status_code == 404
        assert response.data["code"] == "exchange_not_found"
        assert str(synthetic.file.name) not in response.content.decode()

    assert (
        auth_client.get(action_url(uuid.uuid4(), "download")).status_code == 404
    )
    assert auth_client.get(action_url("not-a-uuid", "download")).status_code == 404
    assert ExchangeAuditEvent.objects.count() == before

    # The owner keeps existing synthetic-dataset download access, without
    # creating exchange delivery audit events.
    existing = other_auth_client.get(f"/api/v1/synthetic/{synthetic.id}/download/")
    assert existing.status_code == 200
    assert _content(existing) == VALID_CSV
    admin_existing = admin_client.get(f"/api/v1/synthetic/{synthetic.id}/download/")
    assert admin_existing.status_code == 200
    assert _content(admin_existing) == VALID_CSV
    assert ExchangeAuditEvent.objects.count() == before


def test_download_requires_approved_status_for_requester(
    auth_client, create_dataset, user, other_user
):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)

    pending = create_pending(user, synthetic)
    response = auth_client.get(action_url(pending.id, "download"))
    assert response.status_code == 409
    assert response.data["code"] == "exchange_not_approved"
    assert set(response.data) == {"code", "message"}

    cancel_exchange_request(request_id=pending.id, actor=user)
    response = auth_client.get(action_url(pending.id, "download"))
    assert response.status_code == 409
    assert response.data["code"] == "exchange_not_approved"

    rejected = create_pending(user, synthetic)
    reject_exchange_request(request_id=rejected.id, actor=other_user)
    response = auth_client.get(action_url(rejected.id, "download"))
    assert response.status_code == 409
    assert response.data["code"] == "exchange_not_approved"

    approved = create_pending(user, synthetic)
    approve_exchange_request(request_id=approved.id, actor=other_user)
    assert not ExchangeAuditEvent.objects.filter(
        event_type="dataset_downloaded"
    ).exists()

    success = auth_client.get(action_url(approved.id, "download"))
    assert success.status_code == 200
    assert _content(success) == VALID_CSV
    assert (
        ExchangeAuditEvent.objects.filter(event_type="dataset_downloaded").count()
        == 1
    )


def test_download_missing_physical_file_returns_safe_conflict_without_audit(
    auth_client, create_dataset, user, other_user
):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)
    request = create_approved(user, synthetic, approver=other_user)
    storage = synthetic.file.storage
    storage.delete(synthetic.file.name)
    before = ExchangeAuditEvent.objects.count()

    response = auth_client.get(action_url(request.id, "download"))

    assert response.status_code == 409
    assert response.data["code"] == "exchange_download_unavailable"
    rendered = response.content.decode()
    assert str(synthetic.file.name) not in rendered
    assert "media" not in rendered.lower()
    assert ExchangeAuditEvent.objects.count() == before


def test_download_corrupt_checksum_returns_conflict_and_no_stream_or_audit(
    auth_client, create_dataset, user, other_user
):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)
    request = create_approved(user, synthetic, approver=other_user)
    original_checksum = synthetic.checksum_sha256
    SyntheticDataset.objects.filter(pk=synthetic.pk).update(
        checksum_sha256="0" * 64
    )
    before = ExchangeAuditEvent.objects.count()

    response = auth_client.get(action_url(request.id, "download"))

    assert response.status_code == 409
    assert response.data["code"] == "exchange_download_unavailable"
    rendered = response.content.decode()
    assert original_checksum not in rendered
    assert "0" * 64 not in rendered
    assert str(synthetic.file.name) not in rendered
    assert "Paris" not in rendered
    assert ExchangeAuditEvent.objects.count() == before


def test_download_missing_checksum_or_invalid_dimensions_is_unavailable(
    auth_client, create_dataset, user, other_user
):
    dataset = create_dataset(other_user, content=VALID_CSV)

    no_checksum = create_synthetic(dataset, name="No checksum")
    request = create_approved(user, no_checksum, approver=other_user)
    SyntheticDataset.objects.filter(pk=no_checksum.pk).update(checksum_sha256="")
    response = auth_client.get(action_url(request.id, "download"))
    assert response.status_code == 409
    assert response.data["code"] == "exchange_download_unavailable"

    uppercase_checksum = create_synthetic(dataset, name="Uppercase checksum")
    request = create_approved(user, uppercase_checksum, approver=other_user)
    SyntheticDataset.objects.filter(pk=uppercase_checksum.pk).update(
        checksum_sha256=uppercase_checksum.checksum_sha256.upper()
    )
    response = auth_client.get(action_url(request.id, "download"))
    assert response.status_code == 200
    assert _content(response) == VALID_CSV

    bad_dimensions = create_synthetic(dataset, name="Bad dimensions")
    request = create_approved(user, bad_dimensions, approver=other_user)
    SyntheticDataset.objects.filter(pk=bad_dimensions.pk).update(row_count=0)
    before = ExchangeAuditEvent.objects.count()
    response = auth_client.get(action_url(request.id, "download"))
    assert response.status_code == 409
    assert response.data["code"] == "exchange_download_unavailable"
    assert ExchangeAuditEvent.objects.count() == before


def test_download_size_mismatch_returns_conflict_without_audit(
    auth_client, create_dataset, user, other_user
):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)
    request = create_approved(user, synthetic, approver=other_user)
    SyntheticDataset.objects.filter(pk=synthetic.pk).update(
        file_size=len(VALID_CSV) + 1
    )
    before = ExchangeAuditEvent.objects.count()

    response = auth_client.get(action_url(request.id, "download"))

    assert response.status_code == 409
    assert response.data["code"] == "exchange_download_unavailable"
    assert ExchangeAuditEvent.objects.count() == before


def test_download_reverifies_source_dataset_eligibility(
    auth_client, create_dataset, user, other_user
):
    from apps.datasets.models import Dataset

    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)
    request = create_approved(user, synthetic, approver=other_user)
    Dataset.objects.filter(pk=dataset.pk).update(status=Dataset.Status.FAILED)
    before = ExchangeAuditEvent.objects.count()

    response = auth_client.get(action_url(request.id, "download"))

    assert response.status_code == 409
    assert response.data["code"] == "exchange_download_unavailable"
    assert ExchangeAuditEvent.objects.count() == before


def test_download_streams_large_artifact_after_chunked_checksum_and_audits_once(
    auth_client, create_dataset, user, other_user
):
    big_content = b"col1,col2\n" + (b"abc,123\n" * 140_000)
    assert len(big_content) > 1024 * 1024
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(
        dataset,
        name="Large synthetic",
        content=big_content,
    )
    request = create_approved(user, synthetic, approver=other_user)
    before = ExchangeAuditEvent.objects.count()

    response = auth_client.get(action_url(request.id, "download"))

    assert response.status_code == 200
    body = _content(response)
    assert len(body) == len(big_content)
    assert hashlib.sha256(body).hexdigest() == synthetic.checksum_sha256
    download_events = list(
        ExchangeAuditEvent.objects.filter(
            exchange_request=request,
            event_type="dataset_downloaded",
        )
    )
    assert len(download_events) == 1
    assert download_events[0].metadata == {
        "file_size": len(big_content),
        "checksum_verified": True,
    }
    assert ExchangeAuditEvent.objects.count() == before + 1


def test_download_sanitizes_untrusted_synthetic_names_in_content_disposition(
    auth_client, create_dataset, user, other_user
):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(
        dataset,
        name='../../evil\r\nname"; filename=other.csv',
    )
    request = create_approved(user, synthetic, approver=other_user)

    response = auth_client.get(action_url(request.id, "download"))
    assert response.status_code == 200
    disposition = response["Content-Disposition"]
    assert disposition.startswith('attachment; filename="')
    assert "\r" not in disposition
    assert "\n" not in disposition
    assert "/" not in disposition
    assert "\\" not in disposition
    assert ".." not in disposition
    assert "evil-name" in disposition
    assert _content(response) == VALID_CSV


def test_download_audit_failure_aborts_delivery_with_safe_error(
    auth_client, create_dataset, user, other_user, monkeypatch
):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)
    request = create_approved(user, synthetic, approver=other_user)
    before = ExchangeAuditEvent.objects.count()

    def _raise_audit(**kwargs):
        raise ExchangeAuditError("audit unavailable")

    monkeypatch.setattr(
        "apps.exchange.services.downloads.record_audit_event",
        _raise_audit,
    )
    response = auth_client.get(action_url(request.id, "download"))

    assert response.status_code == 500
    assert response.data["code"] == "exchange_audit_failed"
    assert set(response.data) == {"code", "message"}
    rendered = response.content.decode()
    assert "audit unavailable" not in response.data["message"]
    assert str(synthetic.file.name) not in rendered
    assert "Paris" not in rendered
    assert ExchangeAuditEvent.objects.count() == before


def test_download_events_survive_actor_deletion_and_serialize_null_username(
    auth_client,
    create_dataset,
    user,
    other_user,
    django_user_model,
):
    from tests.exchange_helpers import AUDIT_URL, client_for

    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)
    approver = django_user_model.objects.create_user(
        username="approver",
        email="approver@example.com",
        password="StrongTestPass123!",
        is_staff=True,
    )
    request = create_approved(user, synthetic, approver=approver)

    download = auth_client.get(action_url(request.id, "download"))
    assert download.status_code == 200
    assert _content(download) == VALID_CSV
    assert (
        ExchangeAuditEvent.objects.filter(
            event_type="dataset_downloaded",
            exchange_request=request,
        ).count()
        == 1
    )

    # Deleting the approver nulls the decision actor but retains the request,
    # its synthetic dataset and both decision/download audit events.
    approver.delete()
    approval_event = ExchangeAuditEvent.objects.get(
        event_type="request_approved"
    )
    assert approval_event.actor_id is None
    assert approval_event.exchange_request_id == request.id
    assert approval_event.synthetic_dataset_id == synthetic.id

    query_admin = django_user_model.objects.create_user(
        username="query-admin",
        email="query-admin@example.com",
        password="StrongTestPass123!",
        is_staff=True,
    )
    response = client_for(query_admin).get(AUDIT_URL)
    assert response.status_code == 200
    assert response.data["count"] == 3
    null_actor_events = [
        item
        for item in response.data["results"]
        if item["id"] == str(approval_event.id)
    ]
    assert len(null_actor_events) == 1
    assert null_actor_events[0]["actor"] is None
    assert null_actor_events[0]["actor_username"] is None
    rendered = response.content.decode()
    assert "approver" not in rendered
    assert "Paris" not in rendered
    assert str(synthetic.file.name) not in rendered

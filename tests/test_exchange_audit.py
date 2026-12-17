"""Persistent exchange audit and history tests (Sprint 3B)."""

from __future__ import annotations

import json
import uuid
from datetime import timedelta

import pytest
from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.exchange.exceptions import (
    ExchangeAuditError,
    ExchangeDatasetNotFoundError,
    ExchangeDuplicateRequestError,
)
from apps.exchange.models import ExchangeAuditEvent, ExchangeRequest
from apps.exchange.services.audit import record_audit_event
from apps.exchange.services.requests import (
    approve_exchange_request,
    cancel_exchange_request,
    create_exchange_request,
    reject_exchange_request,
)
from tests.conftest import VALID_CSV
from tests.exchange_helpers import (
    AUDIT_URL,
    BASE_URL,
    HISTORY_URL,
    action_url,
    client_for,
    create_approved,
    create_evaluation,
    create_pending,
    create_synthetic,
    create_valid_dataset,
    request_url,
)

pytestmark = pytest.mark.django_db


# ---------------------------------------------------------------------------
# Model, constraints and append-only behaviour
# ---------------------------------------------------------------------------


def test_audit_event_model_creation_defaults_choices_and_uuid(
    create_dataset, user, other_user
):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)
    exchange = create_pending(user, synthetic)

    event = ExchangeAuditEvent.objects.get()

    assert isinstance(event.id, uuid.UUID)
    assert event.actor_id == user.id
    assert event.exchange_request_id == exchange.id
    assert event.synthetic_dataset_id == synthetic.id
    assert event.event_type == ExchangeAuditEvent.EventType.REQUEST_CREATED
    assert event.event_type_display == "Request created"
    assert event.metadata == {"status": "pending"}
    assert event.created_at is not None
    assert set(ExchangeAuditEvent.EventType.values) == {
        "request_created",
        "request_approved",
        "request_rejected",
        "request_cancelled",
        "dataset_downloaded",
        "evaluation_report_accessed",
    }


def test_audit_event_invalid_event_type_rejected_by_database_and_validation(
    create_dataset, user, other_user
):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)
    create_pending(user, synthetic)

    with pytest.raises(IntegrityError):
        with transaction.atomic():
            ExchangeAuditEvent.objects.create(event_type="invalid_event")

    candidate = ExchangeAuditEvent(event_type="invalid_event")
    with pytest.raises(ValidationError) as exc_info:
        candidate.full_clean()
    assert "event_type" in exc_info.value.message_dict


def test_audit_event_is_append_only_through_model_save_and_delete(
    create_dataset, user, other_user
):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)
    create_pending(user, synthetic)
    event = ExchangeAuditEvent.objects.get()
    original_metadata = dict(event.metadata)

    event.metadata = {"status": "tampered"}
    with pytest.raises(ValidationError):
        event.save()
    with pytest.raises(ValidationError):
        event.save(update_fields=["metadata"])
    event.refresh_from_db()
    assert event.metadata == original_metadata

    with pytest.raises(ValidationError):
        event.delete()
    assert ExchangeAuditEvent.objects.filter(pk=event.pk).exists()


def test_lifecycle_events_created_for_create_approve_reject_and_cancel(
    create_dataset, user, other_user, django_user_model
):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)

    created = create_pending(
        user,
        synthetic,
        justification="TOP-SECRET-JUSTIFICATION",
    )
    created_events = list(ExchangeAuditEvent.objects.order_by("created_at"))
    assert len(created_events) == 1
    assert created_events[0].event_type == "request_created"
    assert created_events[0].actor_id == user.id
    assert created_events[0].metadata == {"status": "pending"}
    assert "TOP-SECRET-JUSTIFICATION" not in json.dumps(created_events[0].metadata)

    approved = approve_exchange_request(
        request_id=created.id,
        actor=other_user,
    )
    approved_events = list(ExchangeAuditEvent.objects.order_by("created_at"))
    assert len(approved_events) == 2
    approval_event = approved_events[1]
    assert approval_event.event_type == "request_approved"
    assert approval_event.actor_id == other_user.id
    assert approval_event.exchange_request_id == approved.id
    assert approval_event.metadata == {
        "previous_status": "pending",
        "new_status": "approved",
    }
    assert approval_event.created_at is not None

    rejected_request = create_pending(user, synthetic, justification="Second")
    reject_exchange_request(request_id=rejected_request.id, actor=other_user)
    rejected_event = ExchangeAuditEvent.objects.filter(
        exchange_request=rejected_request,
        event_type="request_rejected",
    ).get()
    assert rejected_event.actor_id == other_user.id
    assert rejected_event.metadata == {
        "previous_status": "pending",
        "new_status": "rejected",
    }

    cancelled_request = create_pending(user, synthetic, justification="Third")
    cancel_exchange_request(request_id=cancelled_request.id, actor=user)
    cancelled_event = ExchangeAuditEvent.objects.filter(
        exchange_request=cancelled_request,
        event_type="request_cancelled",
    ).get()
    assert cancelled_event.actor_id == user.id
    assert cancelled_event.metadata == {
        "previous_status": "pending",
        "new_status": "cancelled",
    }


@pytest.mark.parametrize("action", ["approve", "reject", "cancel"])
def test_lifecycle_transition_rolls_back_when_audit_cannot_be_persisted(
    create_dataset, user, other_user, monkeypatch, action
):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)
    exchange = create_pending(user, synthetic)
    original_event_count = ExchangeAuditEvent.objects.count()

    def _raise_audit(**kwargs):
        raise ExchangeAuditError("audit storage unavailable")

    monkeypatch.setattr(
        "apps.exchange.services.requests.record_audit_event",
        _raise_audit,
    )
    with pytest.raises(ExchangeAuditError):
        if action == "approve":
            approve_exchange_request(request_id=exchange.id, actor=other_user)
        elif action == "reject":
            reject_exchange_request(request_id=exchange.id, actor=other_user)
        else:
            cancel_exchange_request(request_id=exchange.id, actor=user)

    exchange.refresh_from_db()
    assert exchange.status == ExchangeRequest.Status.PENDING
    assert exchange.decided_by_id is None
    assert exchange.decided_at is None
    assert ExchangeAuditEvent.objects.count() == original_event_count


def test_create_request_rolls_back_when_audit_cannot_be_persisted(
    create_dataset, user, other_user, monkeypatch
):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)

    def _raise_audit(**kwargs):
        raise ExchangeAuditError("audit storage unavailable")

    monkeypatch.setattr(
        "apps.exchange.services.requests.record_audit_event",
        _raise_audit,
    )
    with pytest.raises(ExchangeAuditError):
        create_exchange_request(
            requester=user,
            synthetic_dataset_id=synthetic.id,
        )

    assert not ExchangeRequest.objects.exists()
    assert not ExchangeAuditEvent.objects.exists()


@pytest.mark.parametrize(
    "metadata",
    [
        "not-a-dict",
        123,
        ["list"],
        {"path": "/private/media/synthetic.csv"},
        {"file_path": "synthetic/secret.csv"},
        {"token": "secret-token"},
        {"session_id": "session-secret"},
        {"content": "raw dataset content"},
        {"justification": "private text"},
        {"nested": {"password": "secret"}},
        {"nested": {"deep": {"deeper": {"deepest": {"too_deep": 1}}}}},
        {"score": float("nan")},
        {"score": object()},
        {"text": "x" * 501},
        {"items": list(range(51))},
        {1: "non-string-key"},
    ],
)
def test_record_audit_event_rejects_unsafe_metadata(
    create_dataset, user, other_user, metadata
):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)
    exchange = create_pending(user, synthetic)
    before = ExchangeAuditEvent.objects.count()

    with pytest.raises(ExchangeAuditError):
        record_audit_event(
            actor=user,
            exchange_request=exchange,
            event_type=ExchangeAuditEvent.EventType.DATASET_DOWNLOADED,
            metadata=metadata,
        )
    assert ExchangeAuditEvent.objects.count() == before


def test_record_audit_event_accepts_safe_metadata_and_validates_inputs(
    create_dataset, user, other_user, django_user_model
):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)
    exchange = create_pending(user, synthetic)
    before = ExchangeAuditEvent.objects.count()

    event = record_audit_event(
        actor=user,
        exchange_request=exchange,
        event_type=ExchangeAuditEvent.EventType.DATASET_DOWNLOADED,
        metadata={
            "file_size": 123,
            "checksum_verified": True,
            "selection": "explicit",
            "items": [1, 2, 3],
        },
    )
    assert event.metadata["file_size"] == 123
    assert ExchangeAuditEvent.objects.count() == before + 1

    other_dataset = create_valid_dataset(other_user, name="Other source")
    other_synthetic = create_synthetic(other_dataset, name="Other synthetic")
    with pytest.raises(ExchangeAuditError):
        record_audit_event(
            actor=AnonymousUser(),
            exchange_request=exchange,
            event_type="request_created",
        )
    with pytest.raises(ExchangeAuditError):
        record_audit_event(
            actor=user,
            exchange_request=exchange,
            event_type="not-a-real-event",
        )
    with pytest.raises(ExchangeAuditError):
        record_audit_event(
            actor=user,
            exchange_request=exchange,
            event_type="dataset_downloaded",
            synthetic_dataset=other_synthetic,
        )
    with pytest.raises(ExchangeAuditError):
        record_audit_event(
            actor=user,
            exchange_request=exchange,
            event_type="request_created",
            metadata=float("inf"),
        )
    assert ExchangeAuditEvent.objects.count() == before + 1


def test_audit_events_survive_actor_request_and_synthetic_deletion(
    create_dataset, user, other_user, admin_user
):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)
    exchange = create_pending(user, synthetic)
    approve_exchange_request(request_id=exchange.id, actor=admin_user)

    events = list(ExchangeAuditEvent.objects.order_by("created_at"))
    assert len(events) == 2
    approval_event = events[1]
    assert approval_event.actor_id == admin_user.id

    admin_user.delete()
    approval_event.refresh_from_db()
    assert approval_event.actor_id is None
    assert approval_event.exchange_request_id == exchange.id
    assert approval_event.synthetic_dataset_id == synthetic.id
    assert approval_event.metadata == {
        "previous_status": "pending",
        "new_status": "approved",
    }

    synthetic.delete()
    assert not ExchangeRequest.objects.filter(pk=exchange.pk).exists()
    retained = list(ExchangeAuditEvent.objects.order_by("created_at"))
    assert len(retained) == 2
    assert all(event.exchange_request_id is None for event in retained)
    assert all(event.synthetic_dataset_id is None for event in retained)
    assert retained[0].actor_id == user.id
    assert retained[0].event_type == "request_created"


def test_deleted_request_events_remain_for_administrators_only(
    create_dataset, user, other_user, auth_client, other_auth_client, admin_client
):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)
    exchange = create_pending(user, synthetic)
    exchange.delete()

    event = ExchangeAuditEvent.objects.get()
    assert event.exchange_request_id is None
    assert event.synthetic_dataset_id == synthetic.id

    assert auth_client.get(AUDIT_URL).data["count"] == 0
    assert other_auth_client.get(AUDIT_URL).data["count"] == 0
    admin_list = admin_client.get(AUDIT_URL)
    assert admin_list.status_code == 200
    assert admin_list.data["count"] == 1
    assert admin_list.data["results"][0]["id"] == str(event.id)
    assert admin_list.data["results"][0]["exchange_request"] is None
    assert admin_list.data["results"][0]["synthetic_dataset"] == synthetic.id


# ---------------------------------------------------------------------------
# Audit API visibility, filtering, pagination and read-only behaviour
# ---------------------------------------------------------------------------


def test_audit_event_endpoints_require_authentication(api_client, create_dataset, user):
    dataset = create_dataset(user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)

    assert api_client.get(AUDIT_URL).status_code == 401
    assert api_client.get(HISTORY_URL).status_code == 401
    assert api_client.get(action_url(uuid.uuid4(), "download")).status_code == 401
    assert (
        api_client.get(action_url(uuid.uuid4(), "evaluation-report")).status_code
        == 401
    )
    assert synthetic is not None


def test_audit_event_visibility_isolates_participants(
    auth_client,
    other_auth_client,
    admin_client,
    create_dataset,
    user,
    other_user,
    django_user_model,
):
    main_dataset = create_dataset(other_user, content=VALID_CSV, name="Bob source")
    main_synthetic = create_synthetic(main_dataset, name="Bob synthetic")
    main_request = create_pending(user, main_synthetic)
    approve_exchange_request(request_id=main_request.id, actor=other_user)

    charlie = django_user_model.objects.create_user(
        username="charlie",
        email="charlie@example.com",
        password="StrongTestPass123!",
    )
    dana = django_user_model.objects.create_user(
        username="dana",
        email="dana@example.com",
        password="StrongTestPass123!",
    )
    other_dataset = create_dataset(dana, content=VALID_CSV, name="Dana source")
    other_synthetic = create_synthetic(other_dataset, name="Dana synthetic")
    other_request = create_pending(charlie, other_synthetic)
    charlie_client = client_for(charlie)
    dana_client = client_for(dana)

    alice_events = auth_client.get(AUDIT_URL)
    assert alice_events.status_code == 200
    assert alice_events.data["count"] == 2
    assert {
        item["exchange_request"] for item in alice_events.data["results"]
    } == {main_request.id}

    bob_events = other_auth_client.get(AUDIT_URL)
    assert bob_events.data["count"] == 2
    assert {
        item["exchange_request"] for item in bob_events.data["results"]
    } == {main_request.id}

    charlie_events = charlie_client.get(AUDIT_URL)
    assert charlie_events.data["count"] == 1
    assert (
        charlie_events.data["results"][0]["exchange_request"] == other_request.id
    )

    dana_events = dana_client.get(AUDIT_URL)
    assert dana_events.data["count"] == 1
    assert dana_events.data["results"][0]["synthetic_dataset"] == other_synthetic.id

    admin_events = admin_client.get(AUDIT_URL)
    assert admin_events.data["count"] == 3

    # Filters cannot bypass visibility: unrelated request filters yield empty.
    assert (
        charlie_client.get(
            AUDIT_URL,
            {"exchange_request": str(main_request.id)},
        ).data["count"]
        == 0
    )
    assert (
        auth_client.get(
            AUDIT_URL,
            {"synthetic_dataset": str(other_synthetic.id)},
        ).data["count"]
        == 0
    )
    assert (
        admin_client.get(
            AUDIT_URL,
            {"exchange_request": str(main_request.id)},
        ).data["count"]
        == 2
    )


def test_audit_listing_and_serialization_do_not_duplicate_events(
    auth_client, other_auth_client, create_dataset, user, other_user
):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)
    exchange = create_pending(user, synthetic)
    assert ExchangeAuditEvent.objects.count() == 1

    assert auth_client.get(BASE_URL).status_code == 200
    assert auth_client.get(request_url(exchange.id)).status_code == 200
    assert other_auth_client.get(request_url(exchange.id)).status_code == 200
    assert auth_client.get(HISTORY_URL).status_code == 200
    assert ExchangeAuditEvent.objects.count() == 1

    approve_exchange_request(request_id=exchange.id, actor=other_user)
    assert ExchangeAuditEvent.objects.count() == 2
    for _ in range(3):
        assert auth_client.get(request_url(exchange.id)).status_code == 200
    assert ExchangeAuditEvent.objects.count() == 2


def test_audit_event_filters_pagination_ordering_and_validation(
    auth_client,
    create_dataset,
    user,
    other_user,
):
    first_dataset = create_dataset(other_user, content=VALID_CSV, name="First source")
    second_dataset = create_dataset(other_user, content=VALID_CSV, name="Second source")
    first_synthetic = create_synthetic(first_dataset, name="First synthetic")
    second_synthetic = create_synthetic(second_dataset, name="Second synthetic")
    first = create_pending(user, first_synthetic)
    approve_exchange_request(request_id=first.id, actor=other_user)
    download = auth_client.get(action_url(first.id, "download"))
    assert download.status_code == 200
    b"".join(download.streaming_content)
    second = create_pending(user, second_synthetic, justification="Second")

    all_events = auth_client.get(AUDIT_URL)
    assert all_events.status_code == 200
    assert all_events.data["count"] == 4

    by_type = auth_client.get(AUDIT_URL, {"event_type": "request_created"})
    assert by_type.data["count"] == 2
    assert {
        item["exchange_request"] for item in by_type.data["results"]
    } == {first.id, second.id}

    by_request = auth_client.get(AUDIT_URL, {"exchange_request": str(first.id)})
    assert by_request.data["count"] == 3
    assert {
        item["event_type"] for item in by_request.data["results"]
    } == {"request_created", "request_approved", "dataset_downloaded"}

    by_synthetic = auth_client.get(
        AUDIT_URL, {"synthetic_dataset": str(first_synthetic.id)}
    )
    assert by_synthetic.data["count"] == 3

    by_alice = auth_client.get(AUDIT_URL, {"actor": user.id})
    assert by_alice.data["count"] == 3
    by_bob = auth_client.get(AUDIT_URL, {"actor": other_user.id})
    assert by_bob.data["count"] == 1

    oldest_event = ExchangeAuditEvent.objects.filter(
        exchange_request=first, event_type="request_created"
    ).get()
    old_time = timezone.now() - timedelta(days=2)
    ExchangeAuditEvent.objects.filter(pk=oldest_event.pk).update(created_at=old_time)
    cutoff = (timezone.now() - timedelta(days=1)).isoformat()
    before = auth_client.get(AUDIT_URL, {"created_before": cutoff})
    assert before.data["count"] == 1
    assert before.data["results"][0]["id"] == str(oldest_event.id)
    after = auth_client.get(AUDIT_URL, {"created_after": cutoff})
    assert after.data["count"] == 3

    paged = auth_client.get(AUDIT_URL, {"page_size": 2})
    assert paged.status_code == 200
    assert paged.data["count"] == 4
    assert len(paged.data["results"]) == 2
    assert paged.data["next"] is not None
    # Newest first: the second request's creation event is the newest.
    assert paged.data["results"][0]["exchange_request"] == second.id

    invalid_filters = [
        {"event_type": "unknown"},
        {"exchange_request": "not-a-uuid"},
        {"synthetic_dataset": "not-a-uuid"},
        {"actor": "0"},
        {"actor": "not-an-int"},
        {"created_after": "not-a-date"},
        {
            "created_after": (timezone.now() + timedelta(minutes=1)).isoformat(),
            "created_before": timezone.now().isoformat(),
        },
    ]
    for params in invalid_filters:
        response = auth_client.get(AUDIT_URL, params)
        assert response.status_code == 400, params


def test_audit_event_api_is_read_only_and_cannot_forge_events(
    auth_client, create_dataset, user, other_user
):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)
    create_pending(user, synthetic)
    event = ExchangeAuditEvent.objects.get()
    before = ExchangeAuditEvent.objects.count()

    assert (
        auth_client.post(
            AUDIT_URL,
            {"event_type": "request_approved", "metadata": {"forged": True}},
            format="json",
        ).status_code
        == 405
    )
    assert auth_client.put(AUDIT_URL, {}, format="json").status_code == 405
    assert auth_client.patch(AUDIT_URL, {}, format="json").status_code == 405
    assert auth_client.delete(AUDIT_URL).status_code == 405
    assert auth_client.get(f"{AUDIT_URL}{event.id}/").status_code == 404
    assert (
        auth_client.patch(
            f"{AUDIT_URL}{event.id}/",
            {"metadata": {"forged": True}},
            format="json",
        ).status_code
        == 404
    )
    assert auth_client.delete(f"{AUDIT_URL}{event.id}/").status_code == 404

    event.refresh_from_db()
    assert event.event_type == "request_created"
    assert event.metadata == {"status": "pending"}
    assert ExchangeAuditEvent.objects.count() == before


def test_audit_event_responses_exclude_sensitive_information(
    admin_client, auth_client, create_dataset, user, other_user
):
    from rest_framework.authtoken.models import Token

    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)
    exchange = create_pending(
        user,
        synthetic,
        justification="TOP-SECRET-JUSTIFICATION",
    )
    approve_exchange_request(request_id=exchange.id, actor=other_user)
    download = auth_client.get(action_url(exchange.id, "download"))
    assert download.status_code == 200
    b"".join(download.streaming_content)

    token, _ = Token.objects.get_or_create(user=user)
    response = admin_client.get(AUDIT_URL)
    assert response.status_code == 200
    rendered = response.content.decode()
    assert "TOP-SECRET-JUSTIFICATION" not in rendered
    assert token.key not in rendered
    assert str(synthetic.file.name) not in rendered
    assert "synthetic/" not in rendered
    assert "Paris" not in rendered
    assert "Berlin" not in rendered

    download_event = ExchangeAuditEvent.objects.get(
        event_type="dataset_downloaded"
    )
    assert download_event.metadata == {
        "file_size": len(VALID_CSV),
        "checksum_verified": True,
    }
    for event in ExchangeAuditEvent.objects.all():
        assert set(event.metadata) <= {
            "status",
            "previous_status",
            "new_status",
            "file_size",
            "checksum_verified",
            "evaluation_id",
            "selection",
            "evaluation_status",
        }


# ---------------------------------------------------------------------------
# Exchange history API
# ---------------------------------------------------------------------------


def test_exchange_history_visibility_filters_pagination_and_read_only(
    auth_client,
    other_auth_client,
    admin_client,
    create_dataset,
    user,
    other_user,
    django_user_model,
):
    dataset = create_dataset(other_user, content=VALID_CSV, name="Bob source")
    synthetic = create_synthetic(dataset, name="Bob synthetic")
    alice_request = create_pending(user, synthetic, justification="Alice")
    charlie = django_user_model.objects.create_user(
        username="charlie",
        email="charlie@example.com",
        password="StrongTestPass123!",
    )
    charlie_client = client_for(charlie)
    charlie_request = create_pending(charlie, synthetic, justification="Charlie")
    dana = django_user_model.objects.create_user(
        username="dana",
        email="dana@example.com",
        password="StrongTestPass123!",
    )
    dana_client = client_for(dana)

    alice_history = auth_client.get(HISTORY_URL)
    assert alice_history.status_code == 200
    assert alice_history.data["count"] == 1
    assert alice_history.data["results"][0]["id"] == str(alice_request.id)

    charlie_history = charlie_client.get(HISTORY_URL)
    assert charlie_history.data["count"] == 1
    assert charlie_history.data["results"][0]["id"] == str(charlie_request.id)

    owner_history = other_auth_client.get(HISTORY_URL)
    assert owner_history.data["count"] == 2
    assert {
        item["id"] for item in owner_history.data["results"]
    } == {str(alice_request.id), str(charlie_request.id)}

    assert dana_client.get(HISTORY_URL).data["count"] == 0
    assert admin_client.get(HISTORY_URL).data["count"] == 2

    by_status = other_auth_client.get(HISTORY_URL, {"status": "pending"})
    assert by_status.data["count"] == 2
    by_dataset = other_auth_client.get(
        HISTORY_URL, {"synthetic_dataset": str(synthetic.id)}
    )
    assert by_dataset.data["count"] == 2
    by_owner_role = other_auth_client.get(HISTORY_URL, {"role": "owner"})
    assert by_owner_role.data["count"] == 2
    requester_role = auth_client.get(HISTORY_URL, {"role": "requester"})
    assert requester_role.data["count"] == 1
    assert auth_client.get(HISTORY_URL, {"role": "owner"}).data["count"] == 0

    old_time = timezone.now() - timedelta(days=2)
    ExchangeRequest.objects.filter(pk=alice_request.pk).update(created_at=old_time)
    cutoff = (timezone.now() - timedelta(days=1)).isoformat()
    before = other_auth_client.get(HISTORY_URL, {"created_before": cutoff})
    assert before.data["count"] == 1
    assert before.data["results"][0]["id"] == str(alice_request.id)
    after = other_auth_client.get(HISTORY_URL, {"created_after": cutoff})
    assert after.data["count"] == 1
    assert after.data["results"][0]["id"] == str(charlie_request.id)

    paged = other_auth_client.get(HISTORY_URL, {"page_size": 1})
    assert paged.status_code == 200
    assert paged.data["count"] == 2
    assert len(paged.data["results"]) == 1
    assert paged.data["next"] is not None

    for params in (
        {"status": "unknown"},
        {"role": "admin"},
        {"synthetic_dataset": "not-a-uuid"},
        {"created_after": "not-a-date"},
        {
            "created_after": (timezone.now() + timedelta(minutes=1)).isoformat(),
            "created_before": timezone.now().isoformat(),
        },
    ):
        assert other_auth_client.get(HISTORY_URL, params).status_code == 400

    rendered = owner_history.content.decode()
    assert str(synthetic.file.name) not in rendered
    assert "Paris" not in rendered

    before_count = ExchangeRequest.objects.count()
    assert (
        auth_client.post(
            HISTORY_URL,
            {"synthetic_dataset": str(synthetic.id)},
            format="json",
        ).status_code
        == 405
    )
    assert auth_client.put(HISTORY_URL, {}, format="json").status_code == 405
    assert auth_client.patch(HISTORY_URL, {}, format="json").status_code == 405
    assert auth_client.delete(HISTORY_URL).status_code == 405
    assert ExchangeRequest.objects.count() == before_count


def test_exchange_history_response_does_not_include_private_fields(
    auth_client, create_dataset, user, other_user
):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)
    exchange = create_pending(user, synthetic, justification="Safe justification")
    response = auth_client.get(HISTORY_URL)
    assert response.status_code == 200
    rendered = response.content.decode()
    assert str(exchange.id) in rendered
    assert str(synthetic.file.name) not in rendered
    assert "checksum_sha256" not in rendered
    assert "Paris" not in rendered

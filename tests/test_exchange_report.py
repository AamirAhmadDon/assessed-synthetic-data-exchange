"""Authorized evaluation report retrieval tests (Sprint 3B)."""

from __future__ import annotations

import json
import uuid
from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework.authtoken.models import Token

from apps.evaluation.models import EvaluationJob
from apps.exchange.exceptions import ExchangeAuditError
from apps.exchange.models import ExchangeAuditEvent
from apps.exchange.services.requests import (
    approve_exchange_request,
    cancel_exchange_request,
    reject_exchange_request,
)
from tests.conftest import VALID_CSV
from tests.exchange_helpers import (
    action_url,
    client_for,
    create_approved,
    create_evaluation,
    create_pending,
    create_synthetic,
)

pytestmark = pytest.mark.django_db


def _report_url(request_id, evaluation_id=None) -> str:
    base = action_url(request_id, "evaluation-report")
    if evaluation_id is None:
        return base
    return f"{base}?evaluation={evaluation_id}"


def _report_audit_events(exchange_request):
    return ExchangeAuditEvent.objects.filter(
        exchange_request=exchange_request,
        event_type="evaluation_report_accessed",
    )


def test_approved_requester_gets_latest_completed_report_without_worker(
    auth_client, create_dataset, user, other_user, monkeypatch
):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)
    request = create_approved(user, synthetic, approver=other_user)

    now = timezone.now()
    older = create_evaluation(
        synthetic,
        marker="older-completed",
        completed_at=now - timedelta(hours=3),
        duration_ms=111,
    )
    create_evaluation(
        synthetic,
        status=EvaluationJob.Status.FAILED,
        completed_at=None,
        failure_message="TOP-SECRET-FAILURE",
    )
    latest = create_evaluation(
        synthetic,
        marker="latest-completed",
        completed_at=now - timedelta(hours=1),
        duration_ms=777,
    )
    create_evaluation(
        synthetic,
        status=EvaluationJob.Status.RUNNING,
        completed_at=None,
    )
    create_evaluation(
        synthetic,
        marker="slow-completed",
        completed_at=now - timedelta(hours=2),
        duration_ms=222,
    )

    def _fail_if_called(*args, **kwargs):
        raise AssertionError("report retrieval must not invoke the ML worker")

    monkeypatch.setattr(
        "apps.evaluation.services.evaluation.create_evaluation_job",
        _fail_if_called,
    )
    jobs_before = EvaluationJob.objects.count()
    audit_before = ExchangeAuditEvent.objects.count()

    response = auth_client.get(_report_url(request.id))

    assert response.status_code == 200
    assert EvaluationJob.objects.count() == jobs_before
    data = response.data
    assert data["id"] == str(latest.id)
    assert data["status"] == "completed"
    assert data["status_display"] == "Completed"
    assert data["duration_ms"] == 777
    assert data["exchange_request"] == str(request.id)
    assert data["selection"] == "latest_completed"
    assert data["available_completed_evaluations"] == 3
    assert data["source_dataset"] == dataset.id
    assert data["synthetic_dataset"] == synthetic.id
    assert data["metrics"]["summary"]["marker"] == "latest-completed"
    assert data["configuration"]["random_seed"] == 42
    assert data["completed_at"] is not None
    assert data["id"] != str(older.id)

    events = list(_report_audit_events(request))
    assert len(events) == 1
    assert ExchangeAuditEvent.objects.count() == audit_before + 1
    event = events[0]
    assert event.actor_id == user.id
    assert event.synthetic_dataset_id == synthetic.id
    assert event.metadata == {
        "evaluation_id": str(latest.id),
        "selection": "latest_completed",
        "evaluation_status": "completed",
    }


def test_explicit_completed_evaluation_selection_is_honored_and_audited(
    auth_client, create_dataset, user, other_user
):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)
    request = create_approved(user, synthetic, approver=other_user)
    now = timezone.now()
    older = create_evaluation(
        synthetic,
        marker="explicit-older",
        completed_at=now - timedelta(hours=2),
        duration_ms=333,
    )
    latest = create_evaluation(
        synthetic,
        marker="latest",
        completed_at=now - timedelta(hours=1),
    )

    response = auth_client.get(_report_url(request.id, older.id))

    assert response.status_code == 200
    assert response.data["id"] == str(older.id)
    assert response.data["selection"] == "explicit"
    assert response.data["available_completed_evaluations"] == 2
    assert response.data["metrics"]["summary"]["marker"] == "explicit-older"
    assert response.data["duration_ms"] == 333
    assert response.data["id"] != str(latest.id)

    event = _report_audit_events(request).get()
    assert event.actor_id == user.id
    assert event.metadata == {
        "evaluation_id": str(older.id),
        "selection": "explicit",
        "evaluation_status": "completed",
    }

    default_response = auth_client.get(_report_url(request.id))
    assert default_response.status_code == 200
    assert default_response.data["id"] == str(latest.id)
    assert default_response.data["selection"] == "latest_completed"
    assert _report_audit_events(request).count() == 2


def test_report_falls_back_deterministically_when_completed_timestamps_are_missing_or_equal(
    auth_client, create_dataset, user, other_user
):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)
    request = create_approved(user, synthetic, approver=other_user)
    same_completed_at = timezone.now() - timedelta(hours=1)

    # A completed job with a null completion timestamp must not outrank jobs
    # with real timestamps.
    null_completed = EvaluationJob.objects.create(
        owner=other_user,
        source_dataset=dataset,
        synthetic_dataset=synthetic,
        status=EvaluationJob.Status.COMPLETED,
        configuration={},
        metrics={"summary": {"marker": "null"}},
        metadata={},
        completed_at=None,
    )
    first = create_evaluation(
        synthetic,
        marker="tie-one",
        completed_at=same_completed_at,
    )
    second = create_evaluation(
        synthetic,
        marker="tie-two",
        completed_at=same_completed_at,
    )
    now = timezone.now()
    EvaluationJob.objects.filter(pk=first.pk).update(
        created_at=now - timedelta(minutes=2)
    )
    EvaluationJob.objects.filter(pk=second.pk).update(
        created_at=now - timedelta(minutes=1)
    )

    responses = [
        auth_client.get(_report_url(request.id)) for _ in range(3)
    ]
    assert all(response.status_code == 200 for response in responses)
    selected_ids = {response.data["id"] for response in responses}
    assert len(selected_ids) == 1
    assert selected_ids == {str(second.id)}
    assert responses[0].data["selection"] == "latest_completed"
    assert responses[0].data["available_completed_evaluations"] == 3
    assert _report_audit_events(request).count() == 3
    assert str(null_completed.id) not in selected_ids
    assert str(first.id) not in selected_ids


def test_requester_report_access_requires_approved_status(
    auth_client, create_dataset, user, other_user
):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)
    evaluation = create_evaluation(synthetic)

    pending = create_pending(user, synthetic)
    response = auth_client.get(_report_url(pending.id))
    assert response.status_code == 409
    assert response.data["code"] == "exchange_not_approved"
    assert set(response.data) == {"code", "message"}

    cancel_exchange_request(request_id=pending.id, actor=user)
    assert auth_client.get(_report_url(pending.id)).status_code == 409

    rejected = create_pending(user, synthetic)
    reject_exchange_request(request_id=rejected.id, actor=other_user)
    assert auth_client.get(_report_url(rejected.id)).status_code == 409
    assert _report_audit_events(pending).count() == 0
    assert _report_audit_events(rejected).count() == 0

    approved = create_pending(user, synthetic)
    approve_exchange_request(request_id=approved.id, actor=other_user)
    success = auth_client.get(_report_url(approved.id))
    assert success.status_code == 200
    assert success.data["id"] == str(evaluation.id)
    assert _report_audit_events(approved).count() == 1


def test_owner_and_admin_keep_existing_report_access_for_pending_requests(
    auth_client,
    other_auth_client,
    admin_client,
    create_dataset,
    user,
    other_user,
):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)
    evaluation = create_evaluation(synthetic, marker="owner-report")
    request = create_pending(user, synthetic)

    requester_response = auth_client.get(_report_url(request.id))
    assert requester_response.status_code == 409

    owner_response = other_auth_client.get(_report_url(request.id))
    assert owner_response.status_code == 200
    assert owner_response.data["id"] == str(evaluation.id)
    assert owner_response.data["metrics"]["summary"]["marker"] == "owner-report"
    assert owner_response.data["selection"] == "latest_completed"
    assert _report_audit_events(request).filter(actor=other_user).count() == 1

    admin_response = admin_client.get(_report_url(request.id))
    assert admin_response.status_code == 200
    assert admin_response.data["id"] == str(evaluation.id)
    assert _report_audit_events(request).count() == 2


def test_unrelated_users_and_missing_requests_receive_404_without_audit(
    create_dataset,
    user,
    other_user,
    django_user_model,
):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)
    request = create_approved(user, synthetic, approver=other_user)
    create_evaluation(synthetic)
    outsider = django_user_model.objects.create_user(
        username="charlie",
        email="charlie@example.com",
        password="StrongTestPass123!",
    )
    outsider_client = client_for(outsider)
    before = ExchangeAuditEvent.objects.count()

    for target in (request.id, uuid.uuid4()):
        response = outsider_client.get(_report_url(target))
        assert response.status_code == 404
        assert response.data["code"] == "exchange_not_found"
        assert str(synthetic.file.name) not in response.content.decode()

    assert (
        outsider_client.get(_report_url(uuid.uuid4(), uuid.uuid4())).status_code
        == 404
    )
    assert ExchangeAuditEvent.objects.count() == before


def test_report_unavailable_states_return_safe_409_without_audit(
    auth_client, create_dataset, user, other_user
):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)
    request = create_approved(user, synthetic, approver=other_user)

    no_eval = auth_client.get(_report_url(request.id))
    assert no_eval.status_code == 409
    assert no_eval.data["code"] == "exchange_report_unavailable"
    assert no_eval.data["evaluation_status"] is None
    assert "TOP-SECRET" not in no_eval.content.decode()
    assert _report_audit_events(request).count() == 0

    create_evaluation(
        synthetic,
        status=EvaluationJob.Status.FAILED,
        completed_at=None,
        failure_message="TOP-SECRET-FAILURE-MESSAGE",
    )
    running = create_evaluation(
        synthetic,
        status=EvaluationJob.Status.RUNNING,
        completed_at=None,
    )
    response = auth_client.get(_report_url(request.id))
    assert response.status_code == 409
    assert response.data["code"] == "exchange_report_unavailable"
    assert response.data["evaluation_status"] == EvaluationJob.Status.RUNNING
    rendered = response.content.decode()
    assert "TOP-SECRET-FAILURE-MESSAGE" not in rendered
    assert str(synthetic.file.name) not in rendered
    assert "metrics" not in response.data
    assert _report_audit_events(request).count() == 0

    explicit_running = auth_client.get(_report_url(request.id, running.id))
    assert explicit_running.status_code == 409
    assert explicit_running.data["code"] == "exchange_report_unavailable"
    assert explicit_running.data["evaluation_status"] == EvaluationJob.Status.RUNNING
    assert set(explicit_running.data) == {
        "code",
        "message",
        "evaluation_status",
    }
    assert _report_audit_events(request).count() == 0


def test_explicit_report_selection_validates_ownership_and_completion(
    auth_client, create_dataset, user, other_user, django_user_model
):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)
    request = create_approved(user, synthetic, approver=other_user)
    create_evaluation(synthetic, marker="completed")
    failed = create_evaluation(
        synthetic,
        status=EvaluationJob.Status.FAILED,
        completed_at=None,
        failure_message="private failure detail",
    )
    pending = create_evaluation(
        synthetic,
        status=EvaluationJob.Status.PENDING,
        completed_at=None,
    )

    other_owner = django_user_model.objects.create_user(
        username="dana",
        email="dana@example.com",
        password="StrongTestPass123!",
    )
    other_dataset = create_dataset(other_owner, content=VALID_CSV, name="Other")
    other_synthetic = create_synthetic(other_dataset, name="Other synthetic")
    foreign = create_evaluation(other_synthetic, marker="foreign")

    before = _report_audit_events(request).count()
    cases = [
        (failed.id, 409, "exchange_report_unavailable", "failed"),
        (pending.id, 409, "exchange_report_unavailable", "pending"),
        (foreign.id, 404, "exchange_report_not_found", None),
        (uuid.uuid4(), 404, "exchange_report_not_found", None),
    ]
    for evaluation_id, expected_status, expected_code, evaluation_status in cases:
        response = auth_client.get(_report_url(request.id, evaluation_id))
        assert response.status_code == expected_status
        assert response.data["code"] == expected_code
        rendered = response.content.decode()
        assert "private failure detail" not in rendered
        assert "foreign" not in rendered
        if evaluation_status is not None:
            assert response.data["evaluation_status"] == evaluation_status
    assert _report_audit_events(request).count() == before

    malformed = auth_client.get(
        action_url(request.id, "evaluation-report") + "?evaluation=not-a-uuid"
    )
    assert malformed.status_code == 400
    assert _report_audit_events(request).count() == before

    for method in ("post", "put", "patch", "delete"):
        response = getattr(auth_client, method)(_report_url(request.id))
        assert response.status_code == 405
    assert _report_audit_events(request).count() == before


def test_report_response_excludes_private_request_and_storage_fields(
    auth_client, create_dataset, user, other_user
):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)
    request = create_pending(
        user,
        synthetic,
        justification="TOP-SECRET-JUSTIFICATION",
    )
    approve_exchange_request(request_id=request.id, actor=other_user)
    evaluation = create_evaluation(synthetic)
    token, _ = Token.objects.get_or_create(user=user)

    response = auth_client.get(_report_url(request.id))

    assert response.status_code == 200
    assert set(response.data) == {
        "id",
        "source_dataset",
        "synthetic_dataset",
        "status",
        "status_display",
        "configuration",
        "metrics",
        "metadata",
        "completed_at",
        "duration_ms",
        "exchange_request",
        "selection",
        "available_completed_evaluations",
    }
    rendered_text = response.content.decode()
    assert "TOP-SECRET-JUSTIFICATION" not in rendered_text
    assert token.key not in rendered_text
    assert str(synthetic.file.name) not in rendered_text
    assert "media" not in rendered_text.lower()
    assert "Paris" not in rendered_text
    assert "Berlin" not in rendered_text
    assert "justification" not in rendered_text
    assert response.data["id"] == str(evaluation.id)


def test_report_audit_failure_blocks_report_response(
    auth_client, create_dataset, user, other_user, monkeypatch
):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)
    request = create_approved(user, synthetic, approver=other_user)
    create_evaluation(synthetic, marker="must-not-leak")
    before = ExchangeAuditEvent.objects.count()

    def _raise_audit(**kwargs):
        raise ExchangeAuditError("audit unavailable")

    monkeypatch.setattr(
        "apps.exchange.services.reports.record_audit_event",
        _raise_audit,
    )
    response = auth_client.get(_report_url(request.id))

    assert response.status_code == 500
    assert response.data["code"] == "exchange_audit_failed"
    assert set(response.data) == {"code", "message"}
    rendered = response.content.decode()
    assert "must-not-leak" not in rendered
    assert "audit unavailable" not in rendered
    assert "metrics" not in response.data
    assert ExchangeAuditEvent.objects.count() == before

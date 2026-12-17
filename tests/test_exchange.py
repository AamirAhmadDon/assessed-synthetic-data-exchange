"""Exchange request workflow tests (Sprint 3A)."""

from __future__ import annotations

import hashlib
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.db import IntegrityError, close_old_connections, connection, transaction
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from apps.accounts.models import UserProfile
from apps.datasets.models import Dataset
from apps.exchange.exceptions import (
    ExchangeDatasetIneligibleError,
    ExchangeDatasetNotFoundError,
    ExchangeDuplicateRequestError,
    ExchangeOwnDatasetError,
    ExchangePermissionError,
    ExchangeRequestError,
    ExchangeRequestNotFoundError,
    ExchangeStateError,
)
from apps.exchange.models import ExchangeRequest
from apps.exchange.services.requests import (
    approve_exchange_request,
    cancel_exchange_request,
    create_exchange_request,
    is_synthetic_dataset_eligible,
    reject_exchange_request,
)
from apps.synthesis.models import SyntheticDataset
from tests.conftest import VALID_CSV

pytestmark = pytest.mark.django_db

User = get_user_model()

BASE_URL = "/api/v1/exchange/requests/"


def _url(request_id) -> str:
    return f"{BASE_URL}{request_id}/"


def _action_url(request_id, action: str) -> str:
    return f"{BASE_URL}{request_id}/{action}/"


def _client_for(user) -> APIClient:
    client = APIClient()
    token, _ = Token.objects.get_or_create(user=user)
    client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
    return client


def create_synthetic(
    dataset,
    *,
    name: str = "Synthetic exchange dataset",
    content: bytes = VALID_CSV,
    row_count: int = 2,
) -> SyntheticDataset:
    return SyntheticDataset.objects.create(
        source_dataset=dataset,
        name=name,
        model_type=SyntheticDataset.ModelType.GAUSSIAN_COPULA,
        random_seed=42,
        generation_config={},
        generation_metadata={},
        schema=dataset.schema,
        row_count=row_count,
        column_count=len(dataset.schema),
        file=ContentFile(content, name="synthetic.csv"),
        file_size=len(content),
        checksum_sha256=hashlib.sha256(content).hexdigest(),
    )


def create_pending(
    requester,
    synthetic,
    *,
    justification: str = "Research use",
) -> ExchangeRequest:
    return create_exchange_request(
        requester=requester,
        synthetic_dataset_id=synthetic.id,
        justification=justification,
    )


def _expect_integrity_error(callable_obj):
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            callable_obj()


def create_valid_dataset(owner, *, name: str = "Source") -> Dataset:
    content = VALID_CSV
    return Dataset.objects.create(
        owner=owner,
        name=name,
        original_filename="source.csv",
        file=ContentFile(content, name="source.csv"),
        file_size=len(content),
        checksum_sha256=hashlib.sha256(content).hexdigest(),
        record_count=2,
        column_count=3,
        schema=[
            {"name": "name", "position": 0, "inferred_type": "categorical", "nullable": False},
            {"name": "age", "position": 1, "inferred_type": "integer", "nullable": False},
            {"name": "city", "position": 2, "inferred_type": "categorical", "nullable": False},
        ],
        status=Dataset.Status.VALIDATED,
    )


# ---------------------------------------------------------------------------
# Model and database constraints
# ---------------------------------------------------------------------------


def test_exchange_request_model_creation_and_defaults(create_dataset, user, other_user):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)

    exchange = ExchangeRequest.objects.create(
        requester=user,
        synthetic_dataset=synthetic,
        owner=other_user,
        justification="For review",
    )

    assert isinstance(exchange.id, uuid.UUID)
    assert exchange.status == ExchangeRequest.Status.PENDING
    assert exchange.status_display == "Pending"
    assert exchange.is_pending is True
    assert exchange.requester_id == user.id
    assert exchange.owner_id == other_user.id
    assert exchange.synthetic_dataset_id == synthetic.id
    assert exchange.justification == "For review"
    assert exchange.decided_by is None
    assert exchange.decided_at is None
    assert exchange.created_at is not None
    assert exchange.updated_at is not None


def test_exchange_request_invalid_status_rejected(create_dataset, user, other_user):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)

    _expect_integrity_error(
        lambda: ExchangeRequest.objects.create(
            requester=user,
            synthetic_dataset=synthetic,
            owner=other_user,
            status="invalid_status",
        )
    )

    candidate = ExchangeRequest(
        requester=user,
        synthetic_dataset=synthetic,
        owner=other_user,
        status="not-a-status",
    )
    with pytest.raises(ValidationError):
        candidate.full_clean()


def test_exchange_request_requester_cannot_be_owner_constraint(create_dataset, user):
    dataset = create_dataset(user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)

    _expect_integrity_error(
        lambda: ExchangeRequest.objects.create(
            requester=user,
            synthetic_dataset=synthetic,
            owner=user,
        )
    )


def test_exchange_request_decision_metadata_constraints(create_dataset, user, other_user):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)

    _expect_integrity_error(
        lambda: ExchangeRequest.objects.create(
            requester=user,
            synthetic_dataset=synthetic,
            owner=other_user,
            status=ExchangeRequest.Status.PENDING,
            decided_at=timezone.now(),
            decided_by=other_user,
        )
    )
    _expect_integrity_error(
        lambda: ExchangeRequest.objects.create(
            requester=user,
            synthetic_dataset=synthetic,
            owner=other_user,
            status=ExchangeRequest.Status.APPROVED,
            decided_at=None,
        )
    )

    decided = ExchangeRequest.objects.create(
        requester=user,
        synthetic_dataset=synthetic,
        owner=other_user,
        status=ExchangeRequest.Status.APPROVED,
        decided_at=timezone.now(),
        decided_by=other_user,
    )
    assert decided.status == ExchangeRequest.Status.APPROVED


def test_duplicate_pending_request_prevented_but_new_after_terminal_allowed(
    create_dataset, user, other_user
):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)
    first = create_pending(user, synthetic)

    _expect_integrity_error(
        lambda: ExchangeRequest.objects.create(
            requester=user,
            synthetic_dataset=synthetic,
            owner=other_user,
            status=ExchangeRequest.Status.PENDING,
        )
    )

    ExchangeRequest.objects.filter(pk=first.pk).update(
        status=ExchangeRequest.Status.REJECTED,
        decided_at=timezone.now(),
        decided_by=other_user,
    )
    second = ExchangeRequest.objects.create(
        requester=user,
        synthetic_dataset=synthetic,
        owner=other_user,
        status=ExchangeRequest.Status.PENDING,
    )
    assert second.status == ExchangeRequest.Status.PENDING
    assert (
        ExchangeRequest.objects.filter(
            requester=user,
            synthetic_dataset=synthetic,
            status=ExchangeRequest.Status.PENDING,
        ).count()
        == 1
    )

    ExchangeRequest.objects.filter(pk=second.pk).update(
        status=ExchangeRequest.Status.CANCELLED,
        decided_at=timezone.now(),
        decided_by=user,
    )
    third = ExchangeRequest.objects.create(
        requester=user,
        synthetic_dataset=synthetic,
        owner=other_user,
        status=ExchangeRequest.Status.PENDING,
    )
    assert third.status == ExchangeRequest.Status.PENDING


def test_exchange_request_deletion_behaviour(create_dataset, user, other_user, admin_user):
    # Synthetic dataset deletion cascades to requests.
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)
    pending = create_pending(user, synthetic)
    synthetic.delete()
    assert not ExchangeRequest.objects.filter(pk=pending.pk).exists()

    # Deleting the decision actor preserves the request with a null actor.
    dataset2 = create_dataset(other_user, content=VALID_CSV, name="Second source")
    synthetic2 = create_synthetic(dataset2, name="Second synthetic")
    approved = create_pending(user, synthetic2)
    approve_exchange_request(request_id=approved.id, actor=admin_user)
    admin_user.delete()
    approved.refresh_from_db()
    assert approved.status == ExchangeRequest.Status.APPROVED
    assert approved.decided_by_id is None
    assert approved.decided_at is not None

    # Deleting the dataset owner cascades through dataset/synthetic to requests.
    owner = User.objects.create_user(
        username="owner_delete",
        email="owner_delete@example.com",
        password="StrongTestPass123!",
    )
    owner_dataset = create_valid_dataset(owner)
    owner_synthetic = create_synthetic(owner_dataset)
    owner_request = create_pending(user, owner_synthetic)
    owner.delete()
    assert not ExchangeRequest.objects.filter(pk=owner_request.pk).exists()


# ---------------------------------------------------------------------------
# Service: creation validation and eligibility
# ---------------------------------------------------------------------------


def test_service_create_request_persists_owner_snapshot_and_justification(
    create_dataset, user, other_user
):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)

    exchange = create_exchange_request(
        requester=user,
        synthetic_dataset_id=str(synthetic.id),
        justification="  Shared analysis  ",
    )

    assert exchange.status == ExchangeRequest.Status.PENDING
    assert exchange.requester_id == user.id
    assert exchange.owner_id == other_user.id
    assert exchange.synthetic_dataset_id == synthetic.id
    assert exchange.justification == "Shared analysis"


def test_synthetic_dataset_eligibility_rules(create_dataset, user):
    dataset = create_dataset(user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)
    assert is_synthetic_dataset_eligible(synthetic) is True

    dataset.status = Dataset.Status.FAILED
    dataset.save(update_fields=["status"])
    synthetic.refresh_from_db()
    assert is_synthetic_dataset_eligible(synthetic) is False

    dataset.status = Dataset.Status.VALIDATED
    dataset.save(update_fields=["status"])
    SyntheticDataset.objects.filter(pk=synthetic.pk).update(row_count=0)
    synthetic.refresh_from_db()
    assert is_synthetic_dataset_eligible(synthetic) is False

    SyntheticDataset.objects.filter(pk=synthetic.pk).update(row_count=2, file="")
    synthetic.refresh_from_db()
    assert is_synthetic_dataset_eligible(synthetic) is False

    SyntheticDataset.objects.filter(pk=synthetic.pk).update(file="synthetic/missing.csv")
    synthetic.refresh_from_db()
    assert is_synthetic_dataset_eligible(synthetic) is False


def test_service_create_request_rejects_own_dataset_and_ineligible(create_dataset, user):
    own_dataset = create_dataset(user, content=VALID_CSV)
    own_synthetic = create_synthetic(own_dataset)
    with pytest.raises(ExchangeOwnDatasetError):
        create_exchange_request(requester=user, synthetic_dataset_id=own_synthetic.id)

    own_dataset.status = Dataset.Status.FAILED
    own_dataset.save(update_fields=["status"])
    with pytest.raises(ExchangeOwnDatasetError):
        create_exchange_request(requester=user, synthetic_dataset_id=own_synthetic.id)


def test_service_create_request_ineligible_dataset(create_dataset, user, other_user):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)
    dataset.status = Dataset.Status.FAILED
    dataset.save(update_fields=["status"])

    with pytest.raises(ExchangeDatasetIneligibleError):
        create_exchange_request(requester=user, synthetic_dataset_id=synthetic.id)
    assert not ExchangeRequest.objects.exists()


def test_service_create_request_validation_errors(create_dataset, user, other_user):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)

    with pytest.raises(ExchangePermissionError):
        create_exchange_request(
            requester=AnonymousUser(),
            synthetic_dataset_id=synthetic.id,
        )
    with pytest.raises(ExchangeRequestError):
        create_exchange_request(
            requester=user,
            synthetic_dataset_id="not-a-uuid",
        )
    with pytest.raises(ExchangeDatasetNotFoundError):
        create_exchange_request(
            requester=user,
            synthetic_dataset_id=uuid.uuid4(),
        )
    with pytest.raises(ExchangeRequestError):
        create_exchange_request(
            requester=user,
            synthetic_dataset_id=synthetic.id,
            justification="\x00bad",
        )
    with pytest.raises(ExchangeRequestError):
        create_exchange_request(
            requester=user,
            synthetic_dataset_id=synthetic.id,
            justification="x" * (ExchangeRequest.MAX_JUSTIFICATION_LENGTH + 1),
        )
    with pytest.raises(ExchangeRequestError):
        create_exchange_request(
            requester=user,
            synthetic_dataset_id=synthetic.id,
            justification=123,
        )
    assert not ExchangeRequest.objects.exists()


def test_service_duplicate_pending_and_retry_after_cancel(create_dataset, user, other_user):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)
    first = create_pending(user, synthetic)

    with pytest.raises(ExchangeDuplicateRequestError):
        create_exchange_request(requester=user, synthetic_dataset_id=synthetic.id)

    cancel_exchange_request(request_id=first.id, actor=user)
    second = create_exchange_request(
        requester=user,
        synthetic_dataset_id=synthetic.id,
    )
    assert second.status == ExchangeRequest.Status.PENDING
    assert second.pk != first.pk


# ---------------------------------------------------------------------------
# Service: lifecycle, permissions, and transitions
# ---------------------------------------------------------------------------


def test_approve_persists_decision_actor_and_timestamp(create_dataset, user, other_user):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)
    exchange = create_pending(user, synthetic)

    approved = approve_exchange_request(request_id=exchange.id, actor=other_user)

    assert approved.status == ExchangeRequest.Status.APPROVED
    assert approved.decided_by_id == other_user.id
    assert approved.decided_at is not None
    approved.refresh_from_db()
    assert approved.status == ExchangeRequest.Status.APPROVED
    assert approved.decided_by_id == other_user.id
    assert approved.decided_at is not None


def test_reject_persists_decision_actor_and_timestamp(create_dataset, user, other_user):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)
    exchange = create_pending(user, synthetic)

    rejected = reject_exchange_request(request_id=exchange.id, actor=other_user)

    assert rejected.status == ExchangeRequest.Status.REJECTED
    assert rejected.decided_by_id == other_user.id
    assert rejected.decided_at is not None
    rejected.refresh_from_db()
    assert rejected.status == ExchangeRequest.Status.REJECTED
    assert rejected.decided_by_id == other_user.id
    assert rejected.decided_at is not None


def test_cancel_persists_status_and_requester_actor(create_dataset, user, other_user):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)
    exchange = create_pending(user, synthetic)

    cancelled = cancel_exchange_request(request_id=exchange.id, actor=user)

    assert cancelled.status == ExchangeRequest.Status.CANCELLED
    assert cancelled.decided_by_id == user.id
    assert cancelled.decided_at is not None
    cancelled.refresh_from_db()
    assert cancelled.status == ExchangeRequest.Status.CANCELLED
    assert cancelled.decided_by_id == user.id
    assert cancelled.decided_at is not None


def test_service_lifecycle_permission_checks(create_dataset, user, other_user, django_user_model):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)
    outsider = django_user_model.objects.create_user(
        username="outsider",
        email="outsider@example.com",
        password="StrongTestPass123!",
    )
    exchange = create_pending(user, synthetic)

    with pytest.raises(ExchangePermissionError):
        approve_exchange_request(request_id=exchange.id, actor=user)
    with pytest.raises(ExchangePermissionError):
        reject_exchange_request(request_id=exchange.id, actor=user)
    with pytest.raises(ExchangeRequestNotFoundError):
        approve_exchange_request(request_id=exchange.id, actor=outsider)
    with pytest.raises(ExchangeRequestNotFoundError):
        reject_exchange_request(request_id=exchange.id, actor=outsider)
    with pytest.raises(ExchangePermissionError):
        cancel_exchange_request(request_id=exchange.id, actor=other_user)
    with pytest.raises(ExchangeRequestNotFoundError):
        cancel_exchange_request(request_id=exchange.id, actor=outsider)
    with pytest.raises(ExchangeRequestNotFoundError):
        approve_exchange_request(request_id=uuid.uuid4(), actor=other_user)
    with pytest.raises(ExchangeRequestNotFoundError):
        approve_exchange_request(request_id="not-a-uuid", actor=other_user)
    with pytest.raises(ExchangePermissionError):
        approve_exchange_request(request_id=exchange.id, actor=AnonymousUser())

    exchange.refresh_from_db()
    assert exchange.status == ExchangeRequest.Status.PENDING
    assert exchange.decided_by is None
    assert exchange.decided_at is None


@pytest.mark.parametrize(
    "terminal_state",
    [
        ExchangeRequest.Status.APPROVED,
        ExchangeRequest.Status.REJECTED,
        ExchangeRequest.Status.CANCELLED,
    ],
)
def test_completed_decisions_cannot_be_changed(
    create_dataset, user, other_user, terminal_state
):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)
    exchange = create_pending(user, synthetic)

    if terminal_state == ExchangeRequest.Status.APPROVED:
        exchange = approve_exchange_request(request_id=exchange.id, actor=other_user)
    elif terminal_state == ExchangeRequest.Status.REJECTED:
        exchange = reject_exchange_request(request_id=exchange.id, actor=other_user)
    else:
        exchange = cancel_exchange_request(request_id=exchange.id, actor=user)

    original_decided_by = exchange.decided_by_id
    original_decided_at = exchange.decided_at

    with pytest.raises(ExchangeStateError):
        approve_exchange_request(request_id=exchange.id, actor=other_user)
    with pytest.raises(ExchangeStateError):
        reject_exchange_request(request_id=exchange.id, actor=other_user)
    with pytest.raises(ExchangeStateError):
        cancel_exchange_request(request_id=exchange.id, actor=user)

    exchange.refresh_from_db()
    assert exchange.status == terminal_state
    assert exchange.decided_by_id == original_decided_by
    assert exchange.decided_at == original_decided_at


def test_approval_rechecks_dataset_eligibility(create_dataset, user, other_user):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)
    exchange = create_pending(user, synthetic)
    dataset.status = Dataset.Status.FAILED
    dataset.save(update_fields=["status"])

    with pytest.raises(ExchangeDatasetIneligibleError):
        approve_exchange_request(request_id=exchange.id, actor=other_user)

    exchange.refresh_from_db()
    assert exchange.status == ExchangeRequest.Status.PENDING
    assert exchange.decided_by is None

    # Rejection still works so owners can clear stale requests.
    rejected = reject_exchange_request(request_id=exchange.id, actor=other_user)
    assert rejected.status == ExchangeRequest.Status.REJECTED


def test_administrator_role_can_approve(create_dataset, user, other_user, django_user_model):
    admin = django_user_model.objects.create_user(
        username="roleadmin",
        email="roleadmin@example.com",
        password="StrongTestPass123!",
    )
    profile, _ = UserProfile.objects.get_or_create(user=admin)
    profile.role = UserProfile.Role.ADMIN
    profile.save(update_fields=["role"])
    admin.refresh_from_db()

    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)
    exchange = create_pending(user, synthetic)

    approved = approve_exchange_request(request_id=exchange.id, actor=admin)
    assert approved.status == ExchangeRequest.Status.APPROVED
    assert approved.decided_by_id == admin.id


# ---------------------------------------------------------------------------
# API: creation
# ---------------------------------------------------------------------------


def test_authenticated_user_can_create_exchange_request_via_api(
    auth_client, create_dataset, user, other_user
):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset, name="Bob synthetic")

    response = auth_client.post(
        BASE_URL,
        {
            "synthetic_dataset": str(synthetic.id),
            "justification": "  Research collaboration  ",
        },
        format="json",
    )

    assert response.status_code == 201
    assert response.data["id"]
    assert response.data["requester"] == user.id
    assert response.data["requester_username"] == user.username
    assert response.data["synthetic_dataset"] == synthetic.id
    assert response.data["synthetic_dataset_name"] == "Bob synthetic"
    assert response.data["source_dataset"] == dataset.id
    assert response.data["owner"] == other_user.id
    assert response.data["owner_username"] == other_user.username
    assert response.data["status"] == ExchangeRequest.Status.PENDING
    assert response.data["status_display"] == "Pending"
    assert response.data["justification"] == "Research collaboration"
    assert response.data["decided_by"] is None
    assert response.data["decided_by_username"] is None
    assert response.data["decided_at"] is None

    exchange = ExchangeRequest.objects.get(pk=response.data["id"])
    assert exchange.requester_id == user.id
    assert exchange.owner_id == other_user.id
    assert exchange.synthetic_dataset_id == synthetic.id
    assert exchange.justification == "Research collaboration"


def test_create_request_without_justification(auth_client, create_dataset, other_user):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)

    response = auth_client.post(
        BASE_URL,
        {"synthetic_dataset": str(synthetic.id)},
        format="json",
    )

    assert response.status_code == 201
    assert response.data["justification"] == ""
    assert ExchangeRequest.objects.count() == 1


def test_exchange_endpoints_require_authentication(api_client, create_dataset, user, other_user):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)
    request_id = uuid.uuid4()

    assert api_client.get(BASE_URL).status_code == 401
    assert (
        api_client.post(
            BASE_URL,
            {"synthetic_dataset": str(synthetic.id)},
            format="json",
        ).status_code
        == 401
    )
    assert api_client.get(_url(request_id)).status_code == 401
    assert api_client.post(_action_url(request_id, "approve")).status_code == 401
    assert api_client.post(_action_url(request_id, "reject")).status_code == 401
    assert api_client.post(_action_url(request_id, "cancel")).status_code == 401


def test_create_request_nonexistent_dataset_returns_404(
    auth_client, create_dataset, user, other_user
):
    response = auth_client.post(
        BASE_URL,
        {"synthetic_dataset": str(uuid.uuid4())},
        format="json",
    )
    assert response.status_code == 404
    assert response.data["code"] == "exchange_dataset_not_found"
    assert not ExchangeRequest.objects.exists()


def test_create_request_own_dataset_returns_400(auth_client, create_dataset, user):
    dataset = create_dataset(user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)

    response = auth_client.post(
        BASE_URL,
        {"synthetic_dataset": str(synthetic.id)},
        format="json",
    )
    assert response.status_code == 400
    assert response.data["code"] == "exchange_own_dataset"
    assert not ExchangeRequest.objects.exists()


def test_create_request_duplicate_pending_returns_409(
    auth_client, create_dataset, user, other_user
):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)

    first = auth_client.post(
        BASE_URL,
        {"synthetic_dataset": str(synthetic.id)},
        format="json",
    )
    assert first.status_code == 201

    duplicate = auth_client.post(
        BASE_URL,
        {"synthetic_dataset": str(synthetic.id)},
        format="json",
    )
    assert duplicate.status_code == 409
    assert duplicate.data["code"] == "exchange_duplicate_pending"
    assert ExchangeRequest.objects.count() == 1

    cancelled = auth_client.post(_action_url(first.data["id"], "cancel"))
    assert cancelled.status_code == 200
    retried = auth_client.post(
        BASE_URL,
        {"synthetic_dataset": str(synthetic.id)},
        format="json",
    )
    assert retried.status_code == 201
    assert ExchangeRequest.objects.count() == 2


def test_create_request_ineligible_dataset_returns_409(
    auth_client, create_dataset, other_user
):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)
    dataset.status = Dataset.Status.FAILED
    dataset.save(update_fields=["status"])

    response = auth_client.post(
        BASE_URL,
        {"synthetic_dataset": str(synthetic.id)},
        format="json",
    )
    assert response.status_code == 409
    assert response.data["code"] == "exchange_dataset_ineligible"
    assert not ExchangeRequest.objects.exists()


@pytest.mark.parametrize(
    "payload",
    [
        {"synthetic_dataset": "not-a-uuid"},
        {},
        {"synthetic_dataset": None},
        {"synthetic_dataset": 12345},
    ],
)
def test_create_request_malformed_identifiers_return_400(
    auth_client, create_dataset, other_user, payload
):
    create_dataset(other_user, content=VALID_CSV)
    response = auth_client.post(BASE_URL, payload, format="json")
    assert response.status_code == 400
    assert not ExchangeRequest.objects.exists()


@pytest.mark.parametrize(
    "justification",
    [
        "x" * (ExchangeRequest.MAX_JUSTIFICATION_LENGTH + 1),
        "contains\x00nul",
        123,
        ["list"],
        {"object": "value"},
        None,
    ],
)
def test_invalid_justification_returns_400(
    auth_client, create_dataset, other_user, justification
):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)

    response = auth_client.post(
        BASE_URL,
        {
            "synthetic_dataset": str(synthetic.id),
            "justification": justification,
        },
        format="json",
    )
    assert response.status_code == 400
    assert not ExchangeRequest.objects.exists()


def test_forged_creation_fields_are_ignored(auth_client, create_dataset, user, other_user):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)
    forged_id = str(uuid.uuid4())

    response = auth_client.post(
        BASE_URL,
        {
            "id": forged_id,
            "requester": other_user.id,
            "owner": user.id,
            "status": "approved",
            "decided_by": user.id,
            "decided_at": "2026-01-01T00:00:00Z",
            "synthetic_dataset": str(synthetic.id),
        },
        format="json",
    )

    assert response.status_code == 201
    assert response.data["id"] != forged_id
    assert response.data["requester"] == user.id
    assert response.data["owner"] == other_user.id
    assert response.data["status"] == ExchangeRequest.Status.PENDING
    assert response.data["decided_by"] is None
    assert response.data["decided_at"] is None

    exchange = ExchangeRequest.objects.get(pk=response.data["id"])
    assert exchange.requester_id == user.id
    assert exchange.owner_id == other_user.id
    assert exchange.status == ExchangeRequest.Status.PENDING
    assert exchange.decided_by is None
    assert exchange.decided_at is None


# ---------------------------------------------------------------------------
# API: authorization, visibility, filters
# ---------------------------------------------------------------------------


def test_requester_and_owner_can_list_and_retrieve(
    auth_client, other_auth_client, create_dataset, user, other_user
):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)
    exchange = create_pending(user, synthetic)

    requester_list = auth_client.get(BASE_URL)
    assert requester_list.status_code == 200
    assert requester_list.data["count"] == 1
    assert requester_list.data["results"][0]["id"] == str(exchange.id)

    requester_detail = auth_client.get(_url(exchange.id))
    assert requester_detail.status_code == 200
    assert requester_detail.data["id"] == str(exchange.id)

    owner_list = other_auth_client.get(BASE_URL)
    assert owner_list.status_code == 200
    assert owner_list.data["count"] == 1
    assert owner_list.data["results"][0]["id"] == str(exchange.id)

    owner_detail = other_auth_client.get(_url(exchange.id))
    assert owner_detail.status_code == 200
    assert owner_detail.data["id"] == str(exchange.id)


def test_unrelated_user_cannot_inspect_or_act(
    auth_client, other_auth_client, create_dataset, user, other_user, django_user_model
):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)
    exchange = create_pending(user, synthetic)
    outsider = django_user_model.objects.create_user(
        username="unrelated",
        email="unrelated@example.com",
        password="StrongTestPass123!",
    )
    outsider_client = _client_for(outsider)

    listed = outsider_client.get(BASE_URL)
    assert listed.status_code == 200
    assert listed.data["count"] == 0
    assert outsider_client.get(_url(exchange.id)).status_code == 404
    assert outsider_client.post(_action_url(exchange.id, "approve")).status_code == 404
    assert outsider_client.post(_action_url(exchange.id, "reject")).status_code == 404
    assert outsider_client.post(_action_url(exchange.id, "cancel")).status_code == 404

    exchange.refresh_from_db()
    assert exchange.status == ExchangeRequest.Status.PENDING


def test_requester_cannot_approve_or_reject_own_request(
    auth_client, create_dataset, user, other_user
):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)
    exchange = create_pending(user, synthetic)

    approve = auth_client.post(_action_url(exchange.id, "approve"))
    reject = auth_client.post(_action_url(exchange.id, "reject"))

    assert approve.status_code == 403
    assert reject.status_code == 403
    exchange.refresh_from_db()
    assert exchange.status == ExchangeRequest.Status.PENDING
    assert exchange.decided_by is None
    assert exchange.decided_at is None


def test_owner_and_admin_can_decide(
    auth_client, other_auth_client, admin_client, create_dataset, user, other_user, admin_user
):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)
    first = create_pending(user, synthetic)

    rejected = other_auth_client.post(_action_url(first.id, "reject"))
    assert rejected.status_code == 200
    assert rejected.data["status"] == ExchangeRequest.Status.REJECTED
    assert rejected.data["decided_by"] == other_user.id
    assert rejected.data["decided_by_username"] == other_user.username
    assert rejected.data["decided_at"] is not None

    second = create_pending(user, synthetic)
    approved = admin_client.post(_action_url(second.id, "approve"))
    assert approved.status_code == 200
    assert approved.data["status"] == ExchangeRequest.Status.APPROVED
    assert approved.data["decided_by"] == admin_user.id
    assert approved.data["decided_at"] is not None


def test_requester_cannot_cancel_another_users_request(
    auth_client, other_auth_client, create_dataset, user, other_user, django_user_model
):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)
    alice_request = create_pending(user, synthetic)

    charlie = django_user_model.objects.create_user(
        username="charlie",
        email="charlie@example.com",
        password="StrongTestPass123!",
    )
    charlie_client = _client_for(charlie)
    charlie_request = create_pending(charlie, synthetic, justification="Charlie")

    # Owner can see but cannot cancel the requester's request.
    owner_cancel = other_auth_client.post(_action_url(alice_request.id, "cancel"))
    assert owner_cancel.status_code == 403

    # Another requester cannot see/cancel requests belonging to someone else.
    assert charlie_client.post(_action_url(alice_request.id, "cancel")).status_code == 404
    assert auth_client.post(_action_url(charlie_request.id, "cancel")).status_code == 404

    # Each requester can cancel their own pending request.
    own_cancel = charlie_client.post(_action_url(charlie_request.id, "cancel"))
    assert own_cancel.status_code == 200
    assert own_cancel.data["status"] == ExchangeRequest.Status.CANCELLED
    assert own_cancel.data["decided_by"] == charlie.id


def test_admin_role_user_can_view_and_decide(
    create_dataset, user, other_user, django_user_model
):
    admin = django_user_model.objects.create_user(
        username="exchangeadmin",
        email="exchangeadmin@example.com",
        password="StrongTestPass123!",
    )
    profile, _ = UserProfile.objects.get_or_create(user=admin)
    profile.role = UserProfile.Role.ADMIN
    profile.save(update_fields=["role"])
    admin.refresh_from_db()
    admin_client = _client_for(admin)

    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)
    exchange = create_pending(user, synthetic)

    assert admin_client.get(BASE_URL).data["count"] == 1
    assert admin_client.get(_url(exchange.id)).status_code == 200
    approved = admin_client.post(_action_url(exchange.id, "approve"))
    assert approved.status_code == 200
    assert approved.data["status"] == ExchangeRequest.Status.APPROVED
    assert approved.data["decided_by"] == admin.id


def test_admin_requester_can_approve_own_request(
    admin_client, create_dataset, admin_user, other_user
):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)

    created = admin_client.post(
        BASE_URL,
        {"synthetic_dataset": str(synthetic.id)},
        format="json",
    )
    assert created.status_code == 201
    assert created.data["requester"] == admin_user.id

    approved = admin_client.post(_action_url(created.data["id"], "approve"))
    assert approved.status_code == 200
    assert approved.data["status"] == ExchangeRequest.Status.APPROVED
    assert approved.data["decided_by"] == admin_user.id


def test_action_payload_cannot_forge_decision_metadata(
    other_auth_client, create_dataset, user, other_user
):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)
    exchange = create_pending(user, synthetic)

    response = other_auth_client.post(
        _action_url(exchange.id, "approve"),
        {
            "status": "rejected",
            "decided_by": user.id,
            "decided_at": "2026-01-01T00:00:00Z",
            "owner": user.id,
            "requester": other_user.id,
        },
        format="json",
    )
    assert response.status_code == 200
    assert response.data["status"] == ExchangeRequest.Status.APPROVED
    assert response.data["decided_by"] == other_user.id
    assert response.data["owner"] == other_user.id
    assert response.data["requester"] == user.id

    exchange.refresh_from_db()
    assert exchange.status == ExchangeRequest.Status.APPROVED
    assert exchange.decided_by_id == other_user.id
    assert exchange.owner_id == other_user.id
    assert exchange.requester_id == user.id


def test_request_detail_is_read_only_api(
    auth_client, create_dataset, user, other_user
):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)
    exchange = create_pending(user, synthetic)
    url = _url(exchange.id)

    patch = auth_client.patch(url, {"status": "approved"}, format="json")
    put = auth_client.put(url, {"status": "approved"}, format="json")
    delete = auth_client.delete(url)

    assert patch.status_code == 405
    assert put.status_code == 405
    assert delete.status_code == 405
    exchange.refresh_from_db()
    assert exchange.status == ExchangeRequest.Status.PENDING


def test_list_filters_and_pagination(
    auth_client, other_auth_client, create_dataset, user, other_user
):
    dataset_a = create_dataset(other_user, content=VALID_CSV, name="Source A")
    dataset_b = create_dataset(other_user, content=VALID_CSV, name="Source B")
    synthetic_a = create_synthetic(dataset_a, name="Synthetic A")
    synthetic_b = create_synthetic(dataset_b, name="Synthetic B")
    first = create_pending(user, synthetic_a, justification="A1")
    second = create_pending(user, synthetic_b, justification="B1")

    # Requester role only sees own submitted requests, filtered by status.
    own = auth_client.get(BASE_URL, {"role": "requester", "status": "pending"})
    assert own.status_code == 200
    assert own.data["count"] == 2
    assert {item["id"] for item in own.data["results"]} == {
        str(first.id),
        str(second.id),
    }

    by_dataset = auth_client.get(
        BASE_URL,
        {"synthetic_dataset": str(synthetic_a.id)},
    )
    assert by_dataset.status_code == 200
    assert by_dataset.data["count"] == 1
    assert by_dataset.data["results"][0]["id"] == str(first.id)

    # Rejecting one request allows submitting a fresh pending request.
    reject_exchange_request(request_id=second.id, actor=other_user)
    third = create_pending(user, synthetic_b, justification="B2")
    assert third.status == ExchangeRequest.Status.PENDING

    # Owner filter sees requests for their synthetic datasets.
    incoming = other_auth_client.get(BASE_URL, {"role": "owner"})
    assert incoming.status_code == 200
    assert incoming.data["count"] == 3

    rejected = other_auth_client.get(BASE_URL, {"status": "rejected"})
    assert rejected.data["count"] == 1
    assert rejected.data["results"][0]["id"] == str(second.id)

    paged = other_auth_client.get(BASE_URL, {"page_size": 2})
    assert paged.status_code == 200
    assert paged.data["count"] == 3
    assert len(paged.data["results"]) == 2
    assert paged.data["next"] is not None

    invalid_status = other_auth_client.get(BASE_URL, {"status": "unknown"})
    assert invalid_status.status_code == 400
    invalid_uuid = other_auth_client.get(
        BASE_URL, {"synthetic_dataset": "not-a-uuid"}
    )
    assert invalid_uuid.status_code == 400
    invalid_role = other_auth_client.get(BASE_URL, {"role": "admin"})
    assert invalid_role.status_code == 400


# ---------------------------------------------------------------------------
# API: lifecycle and error mapping
# ---------------------------------------------------------------------------


def test_approve_and_reject_api_success(
    auth_client, other_auth_client, create_dataset, user, other_user
):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)
    first = create_pending(user, synthetic)

    approved = other_auth_client.post(_action_url(first.id, "approve"))
    assert approved.status_code == 200
    assert approved.data["status"] == ExchangeRequest.Status.APPROVED
    assert approved.data["decided_by"] == other_user.id
    assert approved.data["decided_by_username"] == other_user.username
    assert approved.data["decided_at"] is not None

    second = create_pending(user, synthetic)
    rejected = other_auth_client.post(_action_url(second.id, "reject"))
    assert rejected.status_code == 200
    assert rejected.data["status"] == ExchangeRequest.Status.REJECTED
    assert rejected.data["decided_by"] == other_user.id
    assert rejected.data["decided_at"] is not None


def test_approve_already_decided_returns_409(
    other_auth_client, auth_client, create_dataset, user, other_user
):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)
    exchange = create_pending(user, synthetic)

    first = other_auth_client.post(_action_url(exchange.id, "approve"))
    assert first.status_code == 200
    decided_at = first.data["decided_at"]

    second_approve = other_auth_client.post(_action_url(exchange.id, "approve"))
    assert second_approve.status_code == 409
    assert second_approve.data["code"] == "exchange_not_pending"

    reject_decided = other_auth_client.post(_action_url(exchange.id, "reject"))
    assert reject_decided.status_code == 409
    assert reject_decided.data["code"] == "exchange_not_pending"

    cancel_decided = auth_client.post(_action_url(exchange.id, "cancel"))
    assert cancel_decided.status_code == 409
    assert cancel_decided.data["code"] == "exchange_not_pending"

    exchange.refresh_from_db()
    assert exchange.status == ExchangeRequest.Status.APPROVED
    from datetime import datetime

    assert datetime.fromisoformat(decided_at.replace("Z", "+00:00")) == exchange.decided_at


def test_cancel_completed_request_and_reject_rejected_returns_409(
    auth_client, other_auth_client, create_dataset, user, other_user
):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)
    exchange = create_pending(user, synthetic)
    cancelled = auth_client.post(_action_url(exchange.id, "cancel"))
    assert cancelled.status_code == 200

    assert auth_client.post(_action_url(exchange.id, "cancel")).status_code == 409
    assert other_auth_client.post(_action_url(exchange.id, "reject")).status_code == 409
    assert other_auth_client.post(_action_url(exchange.id, "approve")).status_code == 409

    exchange.refresh_from_db()
    assert exchange.status == ExchangeRequest.Status.CANCELLED


def test_approve_ineligible_request_api_returns_409(
    other_auth_client, create_dataset, user, other_user
):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)
    exchange = create_pending(user, synthetic)
    dataset.status = Dataset.Status.FAILED
    dataset.save(update_fields=["status"])

    response = other_auth_client.post(_action_url(exchange.id, "approve"))
    assert response.status_code == 409
    assert response.data["code"] == "exchange_dataset_ineligible"
    exchange.refresh_from_db()
    assert exchange.status == ExchangeRequest.Status.PENDING


def test_missing_and_malformed_request_identifiers_return_404(
    auth_client, create_dataset, user, other_user
):
    dataset = create_dataset(other_user, content=VALID_CSV)
    create_synthetic(dataset)

    assert auth_client.get(f"{BASE_URL}{uuid.uuid4()}/").status_code == 404
    assert auth_client.get(f"{BASE_URL}not-a-uuid/").status_code == 404
    assert (
        auth_client.post(_action_url(uuid.uuid4(), "approve")).status_code == 404
    )
    assert (
        auth_client.post(_action_url(uuid.uuid4(), "reject")).status_code == 404
    )
    assert (
        auth_client.post(_action_url(uuid.uuid4(), "cancel")).status_code == 404
    )


def test_error_mapping_to_api_status_codes(
    auth_client, create_dataset, other_auth_client, user, other_user, monkeypatch
):
    dataset = create_dataset(other_user, content=VALID_CSV)
    synthetic = create_synthetic(dataset)
    exchange = create_pending(user, synthetic)

    cases = [
        (ExchangeRequestError, 400, "exchange_invalid_request"),
        (ExchangeOwnDatasetError, 400, "exchange_own_dataset"),
        (ExchangeDatasetNotFoundError, 404, "exchange_dataset_not_found"),
        (ExchangeDatasetIneligibleError, 409, "exchange_dataset_ineligible"),
        (ExchangeDuplicateRequestError, 409, "exchange_duplicate_pending"),
    ]
    for exc_type, status_code, code in cases:
        def _raise(**kwargs):
            raise exc_type()

        monkeypatch.setattr(
            "apps.exchange.views.create_exchange_request",
            _raise,
        )
        response = auth_client.post(
            BASE_URL,
            {"synthetic_dataset": str(synthetic.id)},
            format="json",
        )
        assert response.status_code == status_code
        assert response.data["code"] == code

    def _raise_state(**kwargs):
        raise ExchangeStateError()

    monkeypatch.setattr(
        "apps.exchange.views.approve_exchange_request",
        _raise_state,
    )
    response = other_auth_client.post(_action_url(exchange.id, "approve"))
    assert response.status_code == 409
    assert response.data["code"] == "exchange_not_pending"


def test_schema_documents_exchange_paths(api_client):
    response = api_client.get("/api/schema/", {"format": "json"})
    assert response.status_code == 200
    import json

    payload = json.loads(response.content)
    paths = payload["paths"]
    assert "/api/v1/exchange/requests/" in paths
    assert "/api/v1/exchange/requests/{id}/" in paths
    assert "/api/v1/exchange/requests/{id}/approve/" in paths
    assert "/api/v1/exchange/requests/{id}/reject/" in paths
    assert "/api/v1/exchange/requests/{id}/cancel/" in paths
    tags = {tag["name"] for tag in payload.get("tags", [])}
    assert "exchange" in tags

    root = api_client.get("/api/v1/")
    assert "exchange_requests" in root.data


# ---------------------------------------------------------------------------
# Concurrency and integrity
# ---------------------------------------------------------------------------


@pytest.mark.django_db(transaction=True)
def test_concurrent_decisions_only_one_succeeds():
    owner = User.objects.create_user(
        username="conc_owner",
        email="conc_owner@example.com",
        password="StrongTestPass123!",
    )
    requester = User.objects.create_user(
        username="conc_requester",
        email="conc_requester@example.com",
        password="StrongTestPass123!",
    )
    admin = User.objects.create_user(
        username="conc_admin",
        email="conc_admin@example.com",
        password="StrongTestPass123!",
        is_staff=True,
    )
    dataset = create_valid_dataset(owner)
    synthetic = create_synthetic(dataset)
    exchange = create_pending(requester, synthetic)

    barrier = threading.Barrier(2)

    def decide(actor_id: int, decision: str) -> str:
        close_old_connections()
        try:
            actor = User.objects.get(pk=actor_id)
            barrier.wait(timeout=10)
            if decision == "approve":
                approve_exchange_request(request_id=exchange.id, actor=actor)
            else:
                reject_exchange_request(request_id=exchange.id, actor=actor)
            return decision
        except ExchangeStateError:
            return "conflict"
        finally:
            connection.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [
            pool.submit(decide, owner.id, "approve"),
            pool.submit(decide, admin.id, "reject"),
        ]
        outcomes = sorted(future.result(timeout=20) for future in futures)

    assert outcomes in (["approve", "conflict"], ["conflict", "reject"])
    exchange.refresh_from_db()
    if outcomes[0] == "approve":
        assert exchange.status == ExchangeRequest.Status.APPROVED
        assert exchange.decided_by_id == owner.id
    else:
        assert exchange.status == ExchangeRequest.Status.REJECTED
        assert exchange.decided_by_id == admin.id
    assert exchange.decided_at is not None


@pytest.mark.django_db(transaction=True)
def test_concurrent_duplicate_creates_only_one_pending_request():
    owner = User.objects.create_user(
        username="dup_owner",
        email="dup_owner@example.com",
        password="StrongTestPass123!",
    )
    requester = User.objects.create_user(
        username="dup_requester",
        email="dup_requester@example.com",
        password="StrongTestPass123!",
    )
    dataset = create_valid_dataset(owner)
    synthetic = create_synthetic(dataset)

    barrier = threading.Barrier(2)

    def create() -> str:
        close_old_connections()
        try:
            actor = User.objects.get(pk=requester.id)
            barrier.wait(timeout=10)
            create_exchange_request(
                requester=actor,
                synthetic_dataset_id=synthetic.id,
                justification="Concurrent",
            )
            return "created"
        except ExchangeDuplicateRequestError:
            return "duplicate"
        finally:
            connection.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(create), pool.submit(create)]
        outcomes = sorted(future.result(timeout=20) for future in futures)

    assert outcomes == ["created", "duplicate"]
    assert (
        ExchangeRequest.objects.filter(
            requester=requester,
            synthetic_dataset=synthetic,
            status=ExchangeRequest.Status.PENDING,
        ).count()
        == 1
    )

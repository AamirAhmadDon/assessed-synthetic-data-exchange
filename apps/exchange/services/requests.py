"""Exchange request lifecycle services.

The service layer owns validation, authorization, database constraints and
transaction/locking behaviour for creating and deciding exchange requests:

1. validate the requester, justification and target synthetic dataset;
2. enforce ownership, eligibility and duplicate-pending rules;
3. approve, reject or cancel with ``select_for_update`` inside a transaction;
4. persist the decision actor and timestamp atomically.

No dataset contents, files or internal paths are read into responses or stored
on the request. Lifecycle events are persisted atomically with state changes;
secure delivery and report retrieval live in sibling service modules.
"""

from __future__ import annotations

import uuid

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.accounts.permissions import is_admin_user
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
from apps.exchange.models import ExchangeAuditEvent, ExchangeRequest
from apps.exchange.services.audit import record_audit_event
from apps.synthesis.models import SyntheticDataset


def is_synthetic_dataset_eligible(synthetic: SyntheticDataset) -> bool:
    """Return whether a synthetic dataset can be requested for exchange.

    Eligibility requires a validated source dataset, non-empty generated
    dimensions and an existing private output file. These checks are evaluated
    again before approval so an approved request cannot silently point at a
    dataset that became unavailable.
    """
    source = getattr(synthetic, "source_dataset", None)
    if source is None or source.status != Dataset.Status.VALIDATED:
        return False
    if synthetic.row_count <= 0 or synthetic.column_count <= 0:
        return False
    if not synthetic.file or not synthetic.file.name:
        return False
    try:
        return bool(synthetic.file.storage.exists(synthetic.file.name))
    except Exception:
        return False


def _require_authenticated(actor) -> None:
    if not getattr(actor, "is_authenticated", False):
        raise ExchangePermissionError("Authentication is required.")


def _parse_uuid(value, *, error: type[Exception]) -> uuid.UUID:
    if isinstance(value, uuid.UUID):
        return value
    try:
        return uuid.UUID(str(value))
    except (AttributeError, TypeError, ValueError):
        raise error()


def _normalize_justification(justification) -> str:
    if justification is None:
        return ""
    if not isinstance(justification, str):
        raise ExchangeRequestError("The justification must be a string.")
    if "\x00" in justification:
        raise ExchangeRequestError("The justification contains invalid characters.")
    cleaned = justification.strip()
    if len(cleaned) > ExchangeRequest.MAX_JUSTIFICATION_LENGTH:
        raise ExchangeRequestError(
            "The justification exceeds the maximum length of "
            f"{ExchangeRequest.MAX_JUSTIFICATION_LENGTH} characters."
        )
    return cleaned


def _lock_request(request_id) -> ExchangeRequest:
    """Fetch and row-lock one exchange request inside the current transaction."""
    pk = _parse_uuid(request_id, error=ExchangeRequestNotFoundError)
    try:
        return (
            ExchangeRequest.objects.select_for_update()
            .select_related(
                "requester",
                "owner",
                "synthetic_dataset",
                "synthetic_dataset__source_dataset",
                "synthetic_dataset__source_dataset__owner",
            )
            .get(pk=pk)
        )
    except ExchangeRequest.DoesNotExist as exc:
        raise ExchangeRequestNotFoundError() from exc


def _ensure_can_view(actor, exchange: ExchangeRequest) -> None:
    """Hide unrelated requests as 404 rather than disclosing their existence."""
    if (
        exchange.requester_id == actor.id
        or exchange.owner_id == actor.id
        or is_admin_user(actor)
    ):
        return
    raise ExchangeRequestNotFoundError()


def _finalize(
    exchange: ExchangeRequest,
    *,
    status_value: str,
    actor,
    event_type: str,
) -> ExchangeRequest:
    previous_status = exchange.status
    now = timezone.now()
    exchange.status = status_value
    exchange.decided_by = actor
    exchange.decided_at = now
    exchange.save(
        update_fields=["status", "decided_by", "decided_at", "updated_at"]
    )
    # The caller holds the surrounding transaction; an audit failure rolls the
    # status change back rather than persisting an unaudited decision.
    record_audit_event(
        actor=actor,
        exchange_request=exchange,
        event_type=event_type,
        metadata={
            "previous_status": previous_status,
            "new_status": status_value,
        },
    )
    return exchange


def create_exchange_request(
    *,
    requester,
    synthetic_dataset_id,
    justification: str = "",
) -> ExchangeRequest:
    """Create a pending exchange request for another user's synthetic dataset."""
    _require_authenticated(requester)
    cleaned_justification = _normalize_justification(justification)
    dataset_pk = _parse_uuid(synthetic_dataset_id, error=ExchangeRequestError)

    try:
        synthetic = SyntheticDataset.objects.select_related(
            "source_dataset",
            "source_dataset__owner",
        ).get(pk=dataset_pk)
    except SyntheticDataset.DoesNotExist as exc:
        raise ExchangeDatasetNotFoundError() from exc

    source_dataset = synthetic.source_dataset
    owner = source_dataset.owner

    if requester.id == owner.id:
        raise ExchangeOwnDatasetError()
    if not is_synthetic_dataset_eligible(synthetic):
        raise ExchangeDatasetIneligibleError()

    with transaction.atomic():
        if ExchangeRequest.objects.filter(
            requester=requester,
            synthetic_dataset=synthetic,
            status=ExchangeRequest.Status.PENDING,
        ).exists():
            raise ExchangeDuplicateRequestError()

        try:
            # Use a savepoint so a concurrent duplicate insert does not poison
            # the surrounding transaction while we classify the conflict.
            with transaction.atomic():
                exchange = ExchangeRequest.objects.create(
                    requester=requester,
                    synthetic_dataset=synthetic,
                    owner=owner,
                    status=ExchangeRequest.Status.PENDING,
                    justification=cleaned_justification,
                )
        except IntegrityError as exc:
            # A concurrent request can create the pending row between the check
            # and insert; the partial unique constraint is the final backstop.
            if not SyntheticDataset.objects.filter(pk=synthetic.pk).exists():
                raise ExchangeDatasetNotFoundError() from exc
            if ExchangeRequest.objects.filter(
                requester=requester,
                synthetic_dataset=synthetic,
                status=ExchangeRequest.Status.PENDING,
            ).exists():
                raise ExchangeDuplicateRequestError() from exc
            raise ExchangeRequestError(
                "The exchange request could not be created."
            ) from exc

        record_audit_event(
            actor=requester,
            exchange_request=exchange,
            event_type=ExchangeAuditEvent.EventType.REQUEST_CREATED,
            metadata={"status": ExchangeRequest.Status.PENDING},
        )
        return exchange


def approve_exchange_request(*, request_id, actor) -> ExchangeRequest:
    """Approve one pending request as the dataset owner or an administrator."""
    _require_authenticated(actor)
    with transaction.atomic():
        exchange = _lock_request(request_id)
        _ensure_can_view(actor, exchange)
        if not (exchange.owner_id == actor.id or is_admin_user(actor)):
            raise ExchangePermissionError(
                "Only the dataset owner or an administrator can approve this "
                "exchange request."
            )
        if exchange.status != ExchangeRequest.Status.PENDING:
            raise ExchangeStateError(
                "Only pending exchange requests can be approved."
            )
        if not is_synthetic_dataset_eligible(exchange.synthetic_dataset):
            raise ExchangeDatasetIneligibleError(
                "The synthetic dataset is no longer eligible for exchange."
            )
        return _finalize(
            exchange,
            status_value=ExchangeRequest.Status.APPROVED,
            actor=actor,
            event_type=ExchangeAuditEvent.EventType.REQUEST_APPROVED,
        )


def reject_exchange_request(*, request_id, actor) -> ExchangeRequest:
    """Reject one pending request as the dataset owner or an administrator."""
    _require_authenticated(actor)
    with transaction.atomic():
        exchange = _lock_request(request_id)
        _ensure_can_view(actor, exchange)
        if not (exchange.owner_id == actor.id or is_admin_user(actor)):
            raise ExchangePermissionError(
                "Only the dataset owner or an administrator can reject this "
                "exchange request."
            )
        if exchange.status != ExchangeRequest.Status.PENDING:
            raise ExchangeStateError(
                "Only pending exchange requests can be rejected."
            )
        return _finalize(
            exchange,
            status_value=ExchangeRequest.Status.REJECTED,
            actor=actor,
            event_type=ExchangeAuditEvent.EventType.REQUEST_REJECTED,
        )


def cancel_exchange_request(*, request_id, actor) -> ExchangeRequest:
    """Cancel one pending request as its original requester."""
    _require_authenticated(actor)
    with transaction.atomic():
        exchange = _lock_request(request_id)
        _ensure_can_view(actor, exchange)
        if exchange.requester_id != actor.id:
            raise ExchangePermissionError(
                "Only the requester can cancel this exchange request."
            )
        if exchange.status != ExchangeRequest.Status.PENDING:
            raise ExchangeStateError(
                "Only pending exchange requests can be cancelled."
            )
        return _finalize(
            exchange,
            status_value=ExchangeRequest.Status.CANCELLED,
            actor=actor,
            event_type=ExchangeAuditEvent.EventType.REQUEST_CANCELLED,
        )

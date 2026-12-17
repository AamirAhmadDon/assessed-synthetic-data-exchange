"""Persisted evaluation report selection for approved exchanges.

Report retrieval reads only persisted ``EvaluationJob`` rows; it never invokes
the ML worker. Requesters need an approved exchange request. Dataset owners and
administrators keep their existing evaluation access and may inspect reports
for requests they can already see. Unrelated users are hidden as 404.

When no explicit evaluation UUID is supplied, the most recently completed
evaluation for the exchange's synthetic dataset is returned and the selection
strategy is included in the response. Multiple evaluations are never sampled
arbitrarily.
"""

from __future__ import annotations

from django.core.exceptions import ValidationError
from django.db.models import F

from apps.accounts.permissions import is_admin_user
from apps.evaluation.models import EvaluationJob
from apps.exchange.access import accessible_exchange_requests
from apps.exchange.exceptions import (
    ExchangeNotApprovedError,
    ExchangeReportNotFoundError,
    ExchangeReportUnavailableError,
    ExchangeRequestNotFoundError,
)
from apps.exchange.models import ExchangeAuditEvent, ExchangeRequest
from apps.exchange.services.audit import record_audit_event


def _get_visible_request(actor, request_id) -> ExchangeRequest:
    try:
        return accessible_exchange_requests(actor).get(pk=request_id)
    except (ExchangeRequest.DoesNotExist, ValidationError, ValueError, TypeError) as exc:
        raise ExchangeRequestNotFoundError() from exc


def _authorize_report_access(actor, exchange: ExchangeRequest) -> None:
    is_requester = exchange.requester_id == actor.id
    is_owner = exchange.owner_id == actor.id
    is_admin = is_admin_user(actor)
    if not (is_requester or is_owner or is_admin):
        raise ExchangeRequestNotFoundError()
    if is_requester and not is_admin and exchange.status != ExchangeRequest.Status.APPROVED:
        raise ExchangeNotApprovedError()


def _select_report(exchange: ExchangeRequest, evaluation_id):
    evaluations = EvaluationJob.objects.filter(
        synthetic_dataset=exchange.synthetic_dataset
    )
    completed = evaluations.filter(status=EvaluationJob.Status.COMPLETED)
    completed_count = completed.count()

    if evaluation_id is not None:
        try:
            evaluation = evaluations.get(pk=evaluation_id)
        except (EvaluationJob.DoesNotExist, ValidationError, ValueError, TypeError) as exc:
            raise ExchangeReportNotFoundError() from exc
        if evaluation.status != EvaluationJob.Status.COMPLETED:
            raise ExchangeReportUnavailableError(
                evaluation_status=evaluation.status
            )
        return evaluation, "explicit", completed_count

    evaluation = (
        completed.order_by(
            F("completed_at").desc(nulls_last=True),
            "-created_at",
            "-id",
        )
        .first()
    )
    if evaluation is None:
        latest = evaluations.order_by("-created_at", "-id").first()
        raise ExchangeReportUnavailableError(
            evaluation_status=latest.status if latest is not None else None
        )
    return evaluation, "latest_completed", completed_count


def get_exchange_evaluation_report(*, actor, request_id, evaluation_id=None):
    """Return ``(exchange, evaluation, selection, completed_count)``.

    An ``evaluation_report_accessed`` audit event is recorded only after a
    completed report has been authorized and selected. If the audit cannot be
    persisted, the service raises and no report is returned.
    """
    if not getattr(actor, "is_authenticated", False):
        raise ExchangeRequestNotFoundError()
    exchange = _get_visible_request(actor, request_id)
    _authorize_report_access(actor, exchange)
    evaluation, selection, completed_count = _select_report(
        exchange, evaluation_id
    )
    record_audit_event(
        actor=actor,
        exchange_request=exchange,
        synthetic_dataset=exchange.synthetic_dataset,
        event_type=ExchangeAuditEvent.EventType.EVALUATION_REPORT_ACCESSED,
        metadata={
            "evaluation_id": str(evaluation.id),
            "selection": selection,
            "evaluation_status": evaluation.status,
        },
    )
    return exchange, evaluation, selection, completed_count

"""Append-only audit event creation for exchange activity.

The service is the only supported write path for ``ExchangeAuditEvent``. Callers
provide a small, explicitly constructed metadata object; raw dataset rows, file
contents, storage paths, credentials and session identifiers are rejected by a
conservative key and value validator. Audit creation deliberately propagates
failures so lifecycle transactions roll back instead of reporting a successful
state change without its audit record.
"""

from __future__ import annotations

import json
import math
from typing import Any

from apps.exchange.exceptions import ExchangeAuditError
from apps.exchange.models import ExchangeAuditEvent

_MAX_METADATA_DEPTH = 4
_MAX_METADATA_ITEMS = 50
_MAX_METADATA_STRING = 500
_FORBIDDEN_METADATA_KEYS = frozenset(
    {
        "absolute_path",
        "address",
        "authorization",
        "auth_token",
        "content",
        "cookie",
        "dataset_content",
        "email",
        "file",
        "file_content",
        "file_path",
        "filesystem_path",
        "justification",
        "password",
        "path",
        "phone",
        "raw",
        "raw_data",
        "records",
        "rows",
        "secret",
        "session",
        "session_id",
        "storage",
        "storage_path",
        "token",
    }
)


def _validate_metadata(value: Any, *, depth: int = 0) -> None:
    """Reject unsafe metadata shapes, keys and scalar values."""
    if depth > _MAX_METADATA_DEPTH:
        raise ExchangeAuditError("The audit metadata is too deeply nested.")
    if isinstance(value, dict):
        if len(value) > _MAX_METADATA_ITEMS:
            raise ExchangeAuditError("The audit metadata has too many fields.")
        for key, item in value.items():
            if not isinstance(key, str) or not key or len(key) > 64:
                raise ExchangeAuditError("The audit metadata contains an invalid key.")
            if key.lower() in _FORBIDDEN_METADATA_KEYS:
                raise ExchangeAuditError(
                    "The audit metadata contains a disallowed field."
                )
            _validate_metadata(item, depth=depth + 1)
        return
    if isinstance(value, list):
        if len(value) > _MAX_METADATA_ITEMS:
            raise ExchangeAuditError("The audit metadata has too many items.")
        for item in value:
            _validate_metadata(item, depth=depth + 1)
        return
    if isinstance(value, str):
        if len(value) > _MAX_METADATA_STRING:
            raise ExchangeAuditError("The audit metadata value is too long.")
        return
    if isinstance(value, bool) or value is None or isinstance(value, int):
        return
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ExchangeAuditError("The audit metadata contains a non-finite number.")
        return
    raise ExchangeAuditError("The audit metadata contains an unsupported value.")


def _safe_metadata(metadata: dict | None) -> dict:
    if metadata is None:
        return {}
    if not isinstance(metadata, dict):
        raise ExchangeAuditError("The audit metadata must be a JSON object.")
    _validate_metadata(metadata)
    try:
        json.dumps(metadata, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise ExchangeAuditError("The audit metadata is not JSON serializable.") from exc
    return metadata


def record_audit_event(
    *,
    actor,
    exchange_request,
    event_type: str,
    metadata: dict | None = None,
    synthetic_dataset=None,
) -> ExchangeAuditEvent:
    """Persist one append-only audit event.

    ``actor`` may be ``None`` for system-originated events, but anonymous user
    objects are rejected. The event's synthetic dataset must match the exchange
    request so a caller cannot attach unrelated provenance.
    """
    if event_type not in ExchangeAuditEvent.EventType.values:
        raise ExchangeAuditError("The audit event type is invalid.")
    if exchange_request is None or exchange_request.pk is None:
        raise ExchangeAuditError("An exchange request is required for an audit event.")
    if actor is not None and not getattr(actor, "is_authenticated", False):
        raise ExchangeAuditError("An authenticated actor is required for an audit event.")

    if synthetic_dataset is None:
        synthetic_dataset = exchange_request.synthetic_dataset
    if (
        synthetic_dataset is None
        or synthetic_dataset.pk is None
        or synthetic_dataset.pk != exchange_request.synthetic_dataset_id
    ):
        raise ExchangeAuditError(
            "The audit dataset does not match the exchange request."
        )

    safe_metadata = _safe_metadata(metadata)
    try:
        return ExchangeAuditEvent.objects.create(
            actor=actor,
            exchange_request=exchange_request,
            synthetic_dataset=synthetic_dataset,
            event_type=event_type,
            metadata=safe_metadata,
        )
    except ExchangeAuditError:
        raise
    except Exception as exc:
        # Never expose database errors, paths or constraint details to clients.
        raise ExchangeAuditError() from exc

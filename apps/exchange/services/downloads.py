"""Authorized, integrity-checked delivery of approved exchange artifacts.

Only the original requester may use the exchange download endpoint, and only
while the request is approved. Dataset owners and administrators keep their
existing access through the authenticated synthetic-dataset download endpoint;
they are not implicitly authorized here.

The private file is opened through Django's storage abstraction, hashed with
SHA-256 while reading, rewound and streamed from the same handle. This avoids
loading the artifact into memory and ensures the bytes checked are the bytes
served. Absolute paths and storage internals never appear in responses.
"""

from __future__ import annotations

import hashlib

from django.core.exceptions import ValidationError
from django.http import FileResponse
from django.utils.text import slugify

from apps.exchange.exceptions import (
    ExchangeDownloadUnavailableError,
    ExchangeError,
    ExchangeNotApprovedError,
    ExchangePermissionError,
    ExchangeRequestNotFoundError,
)
from apps.exchange.models import ExchangeAuditEvent, ExchangeRequest
from apps.exchange.services.audit import record_audit_event
from apps.exchange.services.requests import is_synthetic_dataset_eligible

_CHUNK_SIZE = 1024 * 1024


def safe_download_filename(synthetic) -> str:
    """Return a bounded, path-free attachment filename for a synthetic dataset."""
    base = slugify(synthetic.name) or "synthetic-dataset"
    return f"{base[:80]}-{synthetic.id.hex[:8]}.csv"


def _get_requester_request(actor, request_id) -> ExchangeRequest:
    if not getattr(actor, "is_authenticated", False):
        raise ExchangePermissionError("Authentication is required.")
    try:
        return (
            ExchangeRequest.objects.select_related(
                "requester",
                "owner",
                "synthetic_dataset",
                "synthetic_dataset__source_dataset",
                "synthetic_dataset__source_dataset__owner",
            ).get(pk=request_id, requester=actor)
        )
    except (ExchangeRequest.DoesNotExist, ValidationError, ValueError, TypeError) as exc:
        # Missing requests, malformed identifiers and other users' requests are
        # deliberately indistinguishable to hide existence.
        raise ExchangeRequestNotFoundError() from exc


def _open_verified_artifact(synthetic):
    """Open, checksum-verify and rewind a private synthetic artifact."""
    try:
        handle = synthetic.file.open("rb")
    except (FileNotFoundError, OSError, ValueError) as exc:
        raise ExchangeDownloadUnavailableError() from exc

    try:
        digest = hashlib.sha256()
        total = 0
        for chunk in iter(lambda: handle.read(_CHUNK_SIZE), b""):
            total += len(chunk)
            digest.update(chunk)
        handle.seek(0)

        configured = (synthetic.checksum_sha256 or "").strip().lower()
        if not configured or total <= 0:
            raise ExchangeDownloadUnavailableError()
        if configured != digest.hexdigest():
            raise ExchangeDownloadUnavailableError()
        if synthetic.file_size is not None and synthetic.file_size != total:
            raise ExchangeDownloadUnavailableError()
        return handle, total
    except ExchangeError:
        handle.close()
        raise
    except (OSError, ValueError) as exc:
        handle.close()
        raise ExchangeDownloadUnavailableError() from exc


def prepare_exchange_download(*, actor, request_id):
    """Return the exchange request and a verified streaming FileResponse.

    The ``dataset_downloaded`` audit event is recorded after the file has been
    opened and verified but before the response is handed back to Django. An
    audit persistence failure closes the handle and aborts the delivery.
    Failed attempts (unauthenticated, non-approved, unavailable or invalid
    artifacts) are not audited.
    """
    exchange = _get_requester_request(actor, request_id)
    if exchange.status != ExchangeRequest.Status.APPROVED:
        raise ExchangeNotApprovedError()

    synthetic = exchange.synthetic_dataset
    if not is_synthetic_dataset_eligible(synthetic):
        raise ExchangeDownloadUnavailableError()

    handle, size = _open_verified_artifact(synthetic)
    try:
        response = FileResponse(
            handle,
            as_attachment=True,
            filename=safe_download_filename(synthetic),
            content_type="text/csv",
        )
    except Exception:
        handle.close()
        raise

    response["Cache-Control"] = "private, no-store"
    response["X-Content-Type-Options"] = "nosniff"

    try:
        record_audit_event(
            actor=actor,
            exchange_request=exchange,
            synthetic_dataset=synthetic,
            event_type=ExchangeAuditEvent.EventType.DATASET_DOWNLOADED,
            metadata={"file_size": size, "checksum_verified": True},
        )
    except Exception:
        handle.close()
        raise
    return exchange, response

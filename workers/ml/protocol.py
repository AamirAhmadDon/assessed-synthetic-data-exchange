"""Structured request/response contract for the ML/NLP subprocess worker."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from workers.ml import PROTOCOL_VERSION


@dataclass(frozen=True)
class WorkerError(Exception):
    """A handled worker-side error that can be returned in a response envelope."""

    code: str
    message: str

    def __str__(self) -> str:
        return self.message


@dataclass(frozen=True)
class WorkerRequest:
    """Validated request envelope read from the server-controlled request file."""

    command: str
    payload: dict[str, Any] = field(default_factory=dict)
    request_id: str | None = None
    protocol_version: int = PROTOCOL_VERSION


def error_response(
    *,
    command: str | None,
    request_id: str | None,
    code: str,
    message: str,
    meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a failed response envelope."""
    return {
        "protocol_version": PROTOCOL_VERSION,
        "request_id": request_id,
        "ok": False,
        "command": command,
        "error": {"code": code, "message": message},
        "meta": meta or {},
    }


def success_response(
    *,
    command: str,
    request_id: str | None,
    result: dict[str, Any],
    meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a successful response envelope."""
    return {
        "protocol_version": PROTOCOL_VERSION,
        "request_id": request_id,
        "ok": True,
        "command": command,
        "result": result,
        "meta": meta or {},
    }

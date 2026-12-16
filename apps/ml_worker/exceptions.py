"""Exceptions raised by the ML/NLP worker client."""

from __future__ import annotations

from typing import Any


class MLWorkerError(Exception):
    """Base class for safe, structured worker-client failures."""

    code = "ml_worker_error"

    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}


class MLWorkerUnavailable(MLWorkerError):
    """The configured worker executable is missing or cannot be started."""

    code = "ml_worker_unavailable"


class MLWorkerTimeout(MLWorkerError):
    """The worker did not finish within the configured time limit."""

    code = "ml_worker_timeout"


class MLWorkerFailed(MLWorkerError):
    """The worker process failed or returned an unusable response."""

    code = "ml_worker_failed"


class MLWorkerProtocolError(MLWorkerFailed):
    """The request or worker response violated the JSON contract."""

    code = "ml_worker_protocol_error"


class MLWorkerCommandError(MLWorkerFailed):
    """The worker handled the request but returned a structured command error."""

    code = "ml_worker_command_error"

    def __init__(
        self,
        message: str,
        *,
        worker_code: str = "worker_error",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)
        self.worker_code = worker_code

"""Safe, structured errors for privacy and utility evaluation.

Service exceptions carry only a stable code and a user-facing message. Internal
filesystem paths, worker stderr, source values and raw metric payloads must
never be attached here.
"""

from __future__ import annotations

from rest_framework import status
from rest_framework.exceptions import APIException


class EvaluationError(Exception):
    """Base class for a handled evaluation failure."""

    code = "evaluation_failed"
    status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    default_message = "Privacy and utility evaluation failed."

    def __init__(self, message: str | None = None, *, code: str | None = None) -> None:
        self.message = message or self.default_message
        if code:
            self.code = code
        super().__init__(self.message)


class EvaluationRequestError(EvaluationError):
    """The evaluation request or configuration is invalid."""

    code = "evaluation_invalid_request"
    status_code = status.HTTP_400_BAD_REQUEST
    default_message = "The evaluation request is invalid."


class EvaluationConflictError(EvaluationError):
    """A dataset state conflicts with evaluation."""

    code = "evaluation_conflict"
    status_code = status.HTTP_409_CONFLICT
    default_message = "The datasets are not in a state that permits evaluation."


class EvaluationUnavailableError(EvaluationError):
    """The isolated worker environment is unavailable."""

    code = "evaluation_worker_unavailable"
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_message = "The evaluation service is unavailable."


class EvaluationTimeoutError(EvaluationError):
    """The worker did not finish within the configured evaluation timeout."""

    code = "evaluation_timeout"
    status_code = status.HTTP_504_GATEWAY_TIMEOUT
    default_message = "Privacy and utility evaluation timed out."


class EvaluationFailedError(EvaluationError):
    """Evaluation failed for an internal, safely-described reason."""

    code = "evaluation_failed"
    status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    default_message = "Privacy and utility evaluation failed."


class EvaluationAPIError(APIException):
    """DRF response wrapper for a safe evaluation failure."""

    status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    default_detail = "Privacy and utility evaluation failed."
    default_code = "evaluation_failed"

    def __init__(
        self,
        message: str | None = None,
        *,
        code: str | None = None,
        response_status: int | None = None,
    ) -> None:
        if response_status is not None:
            self.status_code = response_status
        self.detail = {
            "code": code or self.default_code,
            "message": message or self.default_detail,
        }
        super().__init__(self.detail)


def as_api_error(exc: EvaluationError) -> EvaluationAPIError:
    """Convert a service exception without exposing internal details."""
    return EvaluationAPIError(
        exc.message,
        code=exc.code,
        response_status=exc.status_code,
    )

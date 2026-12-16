"""Safe, structured errors for synthetic generation.

Service exceptions carry only a stable code and a user-facing message. Internal
filesystem paths, worker stderr and source values must never be attached here.
"""

from __future__ import annotations

from rest_framework import status
from rest_framework.exceptions import APIException


class SynthesisError(Exception):
    """Base class for a handled generation failure."""

    code = "synthesis_failed"
    status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    default_message = "Synthetic data generation failed."

    def __init__(self, message: str | None = None, *, code: str | None = None) -> None:
        self.message = message or self.default_message
        if code:
            self.code = code
        super().__init__(self.message)


class SynthesisRequestError(SynthesisError):
    """The request or generation configuration is invalid."""

    code = "synthesis_invalid_request"
    status_code = status.HTTP_400_BAD_REQUEST
    default_message = "The synthetic generation request is invalid."


class SynthesisConflictError(SynthesisError):
    """The source dataset state conflicts with generation."""

    code = "synthesis_conflict"
    status_code = status.HTTP_409_CONFLICT
    default_message = "The dataset is not in a state that permits generation."


class SynthesisUnavailableError(SynthesisError):
    """The isolated worker environment is unavailable."""

    code = "synthesis_worker_unavailable"
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_message = "The synthetic generation service is unavailable."


class SynthesisTimeoutError(SynthesisError):
    """The worker did not finish within the configured generation timeout."""

    code = "synthesis_timeout"
    status_code = status.HTTP_504_GATEWAY_TIMEOUT
    default_message = "Synthetic generation timed out."


class SynthesisFailedError(SynthesisError):
    """Generation failed for an internal, safely-described reason."""

    code = "synthesis_failed"
    status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    default_message = "Synthetic data generation failed."


class SynthesisAPIError(APIException):
    """DRF response wrapper for a safe synthesis failure."""

    status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    default_detail = "Synthetic data generation failed."
    default_code = "synthesis_failed"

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


def as_api_error(exc: SynthesisError) -> SynthesisAPIError:
    """Convert a service exception without exposing internal details."""
    return SynthesisAPIError(
        exc.message,
        code=exc.code,
        response_status=exc.status_code,
    )

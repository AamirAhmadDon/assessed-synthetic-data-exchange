"""Safe, structured errors for the exchange-request workflow.

Service exceptions carry only a stable code and a user-facing message. Internal
paths, database errors and unrelated user data must never be attached here.
"""

from __future__ import annotations

from rest_framework import status
from rest_framework.exceptions import APIException


class ExchangeError(Exception):
    """Base class for a handled exchange-request failure."""

    code = "exchange_error"
    status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    default_message = "Exchange request operation failed."

    def __init__(self, message: str | None = None, *, code: str | None = None) -> None:
        self.message = message or self.default_message
        if code:
            self.code = code
        super().__init__(self.message)


class ExchangeRequestError(ExchangeError):
    """The exchange request or its justification is invalid."""

    code = "exchange_invalid_request"
    status_code = status.HTTP_400_BAD_REQUEST
    default_message = "The exchange request is invalid."


class ExchangeOwnDatasetError(ExchangeRequestError):
    """The requester cannot request access to their own synthetic dataset."""

    code = "exchange_own_dataset"
    default_message = "You cannot request access to your own synthetic dataset."


class ExchangeDatasetNotFoundError(ExchangeError):
    """The target synthetic dataset does not exist."""

    code = "exchange_dataset_not_found"
    status_code = status.HTTP_404_NOT_FOUND
    default_message = "The synthetic dataset was not found."


class ExchangeDatasetIneligibleError(ExchangeError):
    """The target synthetic dataset is not eligible for exchange."""

    code = "exchange_dataset_ineligible"
    status_code = status.HTTP_409_CONFLICT
    default_message = "The synthetic dataset is not eligible for exchange."


class ExchangeDuplicateRequestError(ExchangeError):
    """A pending request already exists for this requester and dataset."""

    code = "exchange_duplicate_pending"
    status_code = status.HTTP_409_CONFLICT
    default_message = (
        "A pending exchange request already exists for this synthetic dataset."
    )


class ExchangePermissionError(ExchangeError):
    """The actor is not allowed to perform the requested action."""

    code = "exchange_permission_denied"
    status_code = status.HTTP_403_FORBIDDEN
    default_message = "You do not have permission to perform this action."


class ExchangeStateError(ExchangeError):
    """The request is not pending and cannot be transitioned."""

    code = "exchange_not_pending"
    status_code = status.HTTP_409_CONFLICT
    default_message = "Only pending exchange requests can be modified."


class ExchangeRequestNotFoundError(ExchangeError):
    """The exchange request does not exist or is hidden from the actor."""

    code = "exchange_not_found"
    status_code = status.HTTP_404_NOT_FOUND
    default_message = "The exchange request was not found."


class ExchangeAPIError(APIException):
    """DRF response wrapper for a safe exchange-request failure."""

    status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    default_detail = "Exchange request operation failed."
    default_code = "exchange_error"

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


def as_api_error(exc: ExchangeError) -> ExchangeAPIError:
    """Convert a service exception without exposing internal details."""
    return ExchangeAPIError(
        exc.message,
        code=exc.code,
        response_status=exc.status_code,
    )

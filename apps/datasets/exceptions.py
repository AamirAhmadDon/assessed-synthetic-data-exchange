"""API exceptions for dataset ingestion."""

from __future__ import annotations

from rest_framework import status
from rest_framework.exceptions import APIException


class DatasetValidationFailed(APIException):
    """Structured 400 response returned when a CSV cannot be accepted."""

    status_code = status.HTTP_400_BAD_REQUEST
    default_detail = "Dataset validation failed."
    default_code = "dataset_invalid"

    def __init__(self, errors: list[dict], message: str | None = None) -> None:
        self.detail = {
            "code": self.default_code,
            "message": message or self.default_detail,
            "errors": errors,
        }
        super().__init__(self.detail)

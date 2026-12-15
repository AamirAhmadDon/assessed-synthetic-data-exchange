"""API exception for profiling failures."""

from __future__ import annotations

from rest_framework import status
from rest_framework.exceptions import APIException


class ProfilingFailed(APIException):
    """Safe 500 response for an unexpected profiling failure."""

    status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    default_detail = "Profiling failed."
    default_code = "profiling_failed"

    def __init__(self, message: str | None = None) -> None:
        self.detail = {
            "code": self.default_code,
            "message": message or self.default_detail,
        }
        super().__init__(self.detail)

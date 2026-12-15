"""Shared API pagination configuration."""

from rest_framework.pagination import PageNumberPagination


class StandardResultsSetPagination(PageNumberPagination):
    """Page-number pagination with a bounded page size."""

    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100

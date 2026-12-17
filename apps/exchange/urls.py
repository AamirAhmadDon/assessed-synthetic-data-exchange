"""Exchange URL routes, included under /api/v1/."""

from django.urls import path

from apps.exchange.views import (
    ExchangeRequestApproveView,
    ExchangeRequestCancelView,
    ExchangeRequestDetailView,
    ExchangeRequestListCreateView,
    ExchangeRequestRejectView,
)

urlpatterns = [
    path(
        "exchange/requests/",
        ExchangeRequestListCreateView.as_view(),
        name="exchange-request-list",
    ),
    path(
        "exchange/requests/<uuid:pk>/",
        ExchangeRequestDetailView.as_view(),
        name="exchange-request-detail",
    ),
    path(
        "exchange/requests/<uuid:pk>/approve/",
        ExchangeRequestApproveView.as_view(),
        name="exchange-request-approve",
    ),
    path(
        "exchange/requests/<uuid:pk>/reject/",
        ExchangeRequestRejectView.as_view(),
        name="exchange-request-reject",
    ),
    path(
        "exchange/requests/<uuid:pk>/cancel/",
        ExchangeRequestCancelView.as_view(),
        name="exchange-request-cancel",
    ),
]

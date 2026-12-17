"""Exchange URL routes, included under /api/v1/."""

from django.urls import path

from apps.exchange.views import (
    ExchangeAuditEventListView,
    ExchangeHistoryListView,
    ExchangeRequestApproveView,
    ExchangeRequestCancelView,
    ExchangeRequestDetailView,
    ExchangeRequestDownloadView,
    ExchangeRequestEvaluationReportView,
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
    path(
        "exchange/requests/<uuid:pk>/download/",
        ExchangeRequestDownloadView.as_view(),
        name="exchange-request-download",
    ),
    path(
        "exchange/requests/<uuid:pk>/evaluation-report/",
        ExchangeRequestEvaluationReportView.as_view(),
        name="exchange-request-evaluation-report",
    ),
    path(
        "exchange/history/",
        ExchangeHistoryListView.as_view(),
        name="exchange-history",
    ),
    path(
        "exchange/audit-events/",
        ExchangeAuditEventListView.as_view(),
        name="exchange-audit-event-list",
    ),
]

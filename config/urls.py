"""URL configuration for the ASDE backend."""

from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from config.views import api_root, health_check

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path(
        "api/docs/",
        SpectacularSwaggerView.as_view(url_name="schema"),
        name="swagger-ui",
    ),
    path("api/v1/", api_root, name="api-root"),
    path("api/v1/health/", health_check, name="health-check"),
    path("api/v1/accounts/", include("apps.accounts.urls")),
    path("api/v1/datasets/", include("apps.datasets.urls")),
    path("api/v1/", include("apps.profiling.urls")),
    path("api/v1/", include("apps.synthesis.urls")),
    path("api/v1/", include("apps.evaluation.urls")),
    path("api/v1/", include("apps.exchange.urls")),
]

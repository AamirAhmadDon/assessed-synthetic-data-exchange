"""URL routes for account endpoints."""

from django.urls import path

from apps.accounts.views import LoginView, LogoutView, MeView, RegisterView

urlpatterns = [
    path("register/", RegisterView.as_view(), name="accounts-register"),
    path("login/", LoginView.as_view(), name="accounts-login"),
    path("me/", MeView.as_view(), name="accounts-me"),
    path("logout/", LogoutView.as_view(), name="accounts-logout"),
]

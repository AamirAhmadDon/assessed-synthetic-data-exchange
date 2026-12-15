"""Authentication and profile API tests."""

from __future__ import annotations

import pytest
from django.contrib.auth import get_user_model
from rest_framework.authtoken.models import Token

from apps.accounts.models import UserProfile

pytestmark = [pytest.mark.django_db, pytest.mark.integration]

User = get_user_model()

REGISTER_URL = "/api/v1/accounts/register/"
LOGIN_URL = "/api/v1/accounts/login/"
ME_URL = "/api/v1/accounts/me/"
LOGOUT_URL = "/api/v1/accounts/logout/"


def registration_payload(**overrides):
    payload = {
        "username": "newuser",
        "email": "newuser@example.com",
        "password": "A-strong-password-123!",
        "password_confirm": "A-strong-password-123!",
        "first_name": "New",
        "last_name": "User",
    }
    payload.update(overrides)
    return payload


def test_registration_creates_hashed_user_and_token(api_client):
    response = api_client.post(REGISTER_URL, registration_payload(), format="json")

    assert response.status_code == 201
    assert response.data["token"]
    assert response.data["user"]["role"] == UserProfile.Role.MEMBER
    assert "password" not in response.data["user"]

    user = User.objects.get(username="newuser")
    assert user.check_password("A-strong-password-123!")
    assert user.password != "A-strong-password-123!"
    assert Token.objects.filter(user=user).exists()


def test_registration_rejects_duplicate_username(api_client, user):
    response = api_client.post(
        REGISTER_URL,
        registration_payload(username=user.username, email="different@example.com"),
        format="json",
    )
    assert response.status_code == 400
    assert "username" in response.data


def test_registration_rejects_duplicate_email_case_insensitively(api_client, user):
    response = api_client.post(
        REGISTER_URL,
        registration_payload(username="another", email=user.email.upper()),
        format="json",
    )
    assert response.status_code == 400
    assert "email" in response.data


def test_registration_rejects_password_mismatch(api_client):
    response = api_client.post(
        REGISTER_URL,
        registration_payload(password_confirm="different-password"),
        format="json",
    )
    assert response.status_code == 400
    assert "password_confirm" in response.data


def test_registration_rejects_weak_password(api_client):
    response = api_client.post(
        REGISTER_URL,
        registration_payload(password="123", password_confirm="123"),
        format="json",
    )
    assert response.status_code == 400
    assert "password" in response.data


def test_registration_ignores_client_role_and_staff_fields(api_client):
    response = api_client.post(
        REGISTER_URL,
        registration_payload(role="admin", is_staff=True, is_superuser=True),
        format="json",
    )
    assert response.status_code == 201
    user = User.objects.get(username="newuser")
    assert user.profile.role == UserProfile.Role.MEMBER
    assert user.is_staff is False
    assert user.is_superuser is False


def test_login_with_username(api_client, user):
    response = api_client.post(
        LOGIN_URL,
        {"username": user.username, "password": "StrongTestPass123!"},
        format="json",
    )
    assert response.status_code == 200
    assert response.data["token"]
    assert response.data["user"]["username"] == user.username


def test_login_with_email(api_client, user):
    response = api_client.post(
        LOGIN_URL,
        {"username": user.email.upper(), "password": "StrongTestPass123!"},
        format="json",
    )
    assert response.status_code == 200
    assert response.data["user"]["username"] == user.username


def test_login_with_invalid_credentials_is_generic(api_client, user):
    response = api_client.post(
        LOGIN_URL,
        {"username": user.username, "password": "wrong-password"},
        format="json",
    )
    assert response.status_code == 401
    assert "Invalid username/email or password" in str(response.data)


def test_me_requires_authentication(api_client):
    response = api_client.get(ME_URL)
    assert response.status_code == 401


def test_me_returns_authenticated_profile(auth_client, user):
    response = auth_client.get(ME_URL)
    assert response.status_code == 200
    assert response.data["id"] == user.id
    assert response.data["username"] == "alice"
    assert response.data["role"] == UserProfile.Role.MEMBER
    assert response.data["is_admin"] is False


def test_logout_invalidates_current_token(auth_client, user):
    response = auth_client.post(LOGOUT_URL)
    assert response.status_code == 204
    assert not Token.objects.filter(user=user).exists()
    assert auth_client.get(ME_URL).status_code == 401

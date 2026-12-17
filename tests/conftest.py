"""Shared pytest fixtures for isolated Sprint 1 tests."""

from __future__ import annotations

import sys

import pytest
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils.functional import empty
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from apps.datasets.services.ingestion import create_dataset_from_upload
from apps.ml_worker import MLWorkerClient

VALID_CSV = b"name,age,city\nAlice,30,Paris\nBob,25,Berlin\n"

PROFILE_CSV = (
    b"customer_id,email,age,income,city,active,signup_date\n"
    b"1,alice@example.com,30,55000,Paris,true,2023-01-01\n"
    b"2,bob@example.com,,42000,Berlin,false,2022-06-15\n"
    b"1,alice@example.com,30,55000,Paris,true,2023-01-01\n"
    b"4,carol@example.com,41,61000,Paris,true,2022-12-31\n"
)


@pytest.fixture(autouse=True)
def isolated_media(settings, tmp_path):
    """Keep every test's stored files outside the repository."""
    settings.MEDIA_ROOT = str(tmp_path / "media")
    default_storage._wrapped = empty
    yield
    default_storage._wrapped = empty


@pytest.fixture(autouse=True)
def fake_pii_worker(monkeypatch):
    """Use the deterministic fake worker unless a test injects its own client."""
    client = MLWorkerClient(
        worker_python=sys.executable,
        worker_module="tests.fake_ml_worker",
        timeout=10,
    )
    monkeypatch.setattr(
        "apps.profiling.services.sensitive.MLWorkerClient",
        lambda: client,
    )


@pytest.fixture(autouse=True)
def fake_evaluation_worker(monkeypatch):
    """Use the deterministic fake worker unless a test injects its own client."""
    client = MLWorkerClient(
        worker_python=sys.executable,
        worker_module="tests.fake_ml_worker",
        timeout=10,
    )
    monkeypatch.setattr(
        "apps.evaluation.services.evaluation.MLWorkerClient",
        lambda: client,
    )


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def user(db, django_user_model):
    return django_user_model.objects.create_user(
        username="alice",
        email="alice@example.com",
        password="StrongTestPass123!",
        first_name="Alice",
        last_name="Tester",
    )


@pytest.fixture
def other_user(db, django_user_model):
    return django_user_model.objects.create_user(
        username="bob",
        email="bob@example.com",
        password="StrongTestPass123!",
    )


@pytest.fixture
def admin_user(db, django_user_model):
    return django_user_model.objects.create_user(
        username="admin",
        email="admin@example.com",
        password="StrongTestPass123!",
        is_staff=True,
    )


def _authenticated_client(user) -> APIClient:
    client = APIClient()
    token, _ = Token.objects.get_or_create(user=user)
    client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
    return client


@pytest.fixture
def auth_client(user):
    return _authenticated_client(user)


@pytest.fixture
def other_auth_client(other_user):
    return _authenticated_client(other_user)


@pytest.fixture
def admin_client(admin_user):
    return _authenticated_client(admin_user)


@pytest.fixture
def upload_csv():
    def _upload(content: bytes, filename: str = "dataset.csv", content_type: str = "text/csv"):
        return SimpleUploadedFile(filename, content, content_type=content_type)

    return _upload


@pytest.fixture
def create_dataset(upload_csv):
    def _create(owner, content: bytes = VALID_CSV, filename: str = "dataset.csv", name: str = "Dataset"):
        return create_dataset_from_upload(
            owner=owner,
            uploaded_file=upload_csv(content, filename=filename),
            name=name,
        )

    return _create

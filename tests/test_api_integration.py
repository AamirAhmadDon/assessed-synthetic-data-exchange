"""End-to-end API integration and documentation tests."""

from __future__ import annotations

import json

import pytest

from apps.datasets.models import Dataset

pytestmark = [pytest.mark.django_db, pytest.mark.integration]


def test_api_root_and_health_are_public(api_client):
    root = api_client.get("/api/v1/")
    assert root.status_code == 200
    assert root.data["name"] == "ASDE API"
    assert "datasets" in root.data

    health = api_client.get("/api/v1/health/")
    assert health.status_code == 200
    assert health.data == {"status": "ok", "database": "ok"}


def test_openapi_schema_and_docs_are_available(api_client):
    schema = api_client.get("/api/schema/")
    assert schema.status_code == 200

    docs = api_client.get("/api/docs/")
    assert docs.status_code == 200
    assert b"swagger" in docs.content.lower() or b"ASDE" in docs.content


def test_schema_documents_dataset_and_profile_paths(api_client):
    response = api_client.get("/api/schema/", {"format": "json"})
    assert response.status_code == 200
    payload = json.loads(response.content)
    paths = payload["paths"]
    assert "/api/v1/datasets/" in paths
    assert "/api/v1/datasets/{id}/" in paths
    assert "/api/v1/datasets/{id}/validate/" in paths
    assert "/api/v1/datasets/{dataset_id}/profile/" in paths
    assert "/api/v1/accounts/register/" in paths
    assert "/api/v1/accounts/login/" in paths
    assert "/api/v1/accounts/me/" in paths
    assert payload["info"]["title"] == "ASDE API"


def test_upload_retrieve_and_profile_flow(auth_client, upload_csv):
    from tests.conftest import PROFILE_CSV

    upload = auth_client.post(
        "/api/v1/datasets/",
        {"file": upload_csv(PROFILE_CSV), "name": "Adult-like test data"},
        format="multipart",
    )
    assert upload.status_code == 201
    dataset_id = upload.data["id"]

    detail = auth_client.get(f"/api/v1/datasets/{dataset_id}/")
    assert detail.status_code == 200
    assert detail.data["profile_status"] == Dataset.ProfileStatus.COMPLETED

    report = auth_client.get(f"/api/v1/datasets/{dataset_id}/profile/")
    assert report.status_code == 200
    assert report.data["summary"]["total_records"] == 4
    assert report.data["quality_report"]["duplicate_record_count"] == 1
    assert report.data["sensitive_data"]["method"]["presidio_enabled"] is True
    assert "disclaimer" in report.data["sensitive_data"]


def test_media_files_are_not_served(api_client, create_dataset, user):
    dataset = create_dataset(user)
    response = api_client.get(f"/media/{dataset.file.name}")
    assert response.status_code == 404


def test_validation_and_profiling_require_authentication(api_client, create_dataset, user):
    dataset = create_dataset(user)
    assert api_client.post(f"/api/v1/datasets/{dataset.id}/validate/").status_code == 401
    assert api_client.get(f"/api/v1/datasets/{dataset.id}/profile/").status_code == 401
    assert api_client.delete(f"/api/v1/datasets/{dataset.id}/").status_code == 401


def test_login_token_can_be_used_for_dataset_access(api_client, user, create_dataset):
    create_dataset(user, name="Token dataset")
    login = api_client.post(
        "/api/v1/accounts/login/",
        {"username": user.username, "password": "StrongTestPass123!"},
        format="json",
    )
    assert login.status_code == 200
    token = login.data["token"]

    client = api_client
    client.credentials(HTTP_AUTHORIZATION=f"Token {token}")
    response = client.get("/api/v1/datasets/")
    assert response.status_code == 200
    assert response.data["count"] == 1

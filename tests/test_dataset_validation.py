"""CSV ingestion, validation and dataset API tests."""

from __future__ import annotations

import codecs
import hashlib
from pathlib import Path

import pytest
from django.urls import reverse

from apps.datasets.models import Dataset
from apps.datasets.services.ingestion import create_dataset_from_upload
from apps.datasets.services.validators import DatasetValidationError

from tests.conftest import PROFILE_CSV, VALID_CSV

pytestmark = pytest.mark.django_db

DATASETS_URL = reverse("dataset-list")


def detail_url(dataset_id) -> str:
    return reverse("dataset-detail", kwargs={"pk": dataset_id})


def validate_url(dataset_id) -> str:
    return reverse("dataset-validate", kwargs={"pk": dataset_id})


def profile_url(dataset_id) -> str:
    return reverse("dataset-profile", kwargs={"dataset_id": dataset_id})


def issue_codes(exc: DatasetValidationError) -> list[str]:
    return [issue["code"] for issue in exc.issue_dicts]


def upload_payload(upload_csv, content: bytes = VALID_CSV, filename: str = "dataset.csv"):
    return {"file": upload_csv(content, filename=filename), "name": "Test dataset"}


# ---------------------------------------------------------------------------
# Service-level validation
# ---------------------------------------------------------------------------


def test_valid_csv_is_stored_and_metadata_inferred(user, create_dataset):
    dataset = create_dataset(user, content=VALID_CSV, name="People")

    assert dataset.status == Dataset.Status.VALIDATED
    assert dataset.record_count == 2
    assert dataset.column_count == 3
    assert dataset.file_size == len(VALID_CSV)
    assert dataset.checksum_sha256 == hashlib.sha256(VALID_CSV).hexdigest()
    assert [item["name"] for item in dataset.schema] == ["name", "age", "city"]
    assert dataset.schema[1]["inferred_type"] == "integer"


def test_uploaded_file_bytes_are_preserved(user, upload_csv):
    content = codecs.BOM_UTF8 + b"name,age\nAlice,30\n"
    dataset = create_dataset_from_upload(
        owner=user,
        uploaded_file=upload_csv(content, filename="bom.csv"),
        name="BOM",
    )
    with dataset.file.open("rb") as handle:
        assert handle.read() == content


def test_utf8_bom_is_accepted(user, create_dataset):
    content = codecs.BOM_UTF8 + b"name,age\nAlice,30\n"
    dataset = create_dataset(user, content=content)
    assert dataset.status == Dataset.Status.VALIDATED
    assert dataset.schema[0]["name"] == "name"


@pytest.mark.parametrize(
    ("content", "expected_code"),
    [
        (b"", "empty_file"),
        (b"name,age\n", "no_records"),
        (b"name,age\n\n\n", "no_records"),
        (b"name,age\n,\n", "no_records"),
        (b"name,,age\nAlice,x,30\n", "empty_column_name"),
        (b"name,age,Name\nAlice,30,31\n", "duplicate_column_name"),
        (b"name,age\nAlice,30,extra\n", "inconsistent_column_count"),
        (b"name,age\nAlice,30\nBob\n", "inconsistent_column_count"),
        (b'name,age\n"Alice,30\n', "malformed_csv"),
        (b"name,age\nAlice\x00,30\n", "nul_byte"),
        (b"name,age\nAlice,\xff\n", "invalid_encoding"),
    ],
)
def test_invalid_csvs_are_rejected_with_structured_issues(
    user,
    upload_csv,
    content,
    expected_code,
):
    with pytest.raises(DatasetValidationError) as error:
        create_dataset_from_upload(
            owner=user,
            uploaded_file=upload_csv(content),
            name="Invalid",
        )

    assert expected_code in issue_codes(error.value)
    assert Dataset.objects.count() == 0


def test_unsupported_extension_is_rejected(user, upload_csv):
    with pytest.raises(DatasetValidationError) as error:
        create_dataset_from_upload(
            owner=user,
            uploaded_file=upload_csv(VALID_CSV, filename="data.txt"),
            name="Text",
        )
    assert "unsupported_format" in issue_codes(error.value)
    assert Dataset.objects.count() == 0


def test_oversized_file_is_rejected(user, upload_csv, settings):
    settings.ASDE_MAX_UPLOAD_SIZE_BYTES = 20
    with pytest.raises(DatasetValidationError) as error:
        create_dataset_from_upload(
            owner=user,
            uploaded_file=upload_csv(VALID_CSV),
            name="Large",
        )
    assert "file_too_large" in issue_codes(error.value)
    assert Dataset.objects.count() == 0


def test_dataset_with_too_many_cells_is_rejected(user, upload_csv, settings):
    settings.ASDE_MAX_DATASET_CELLS = 2
    with pytest.raises(DatasetValidationError) as error:
        create_dataset_from_upload(
            owner=user,
            uploaded_file=upload_csv(VALID_CSV),
            name="Wide",
        )
    assert "too_many_cells" in issue_codes(error.value)
    assert Dataset.objects.count() == 0


def test_rejected_upload_removes_stored_file(user, upload_csv, settings):
    with pytest.raises(DatasetValidationError):
        create_dataset_from_upload(
            owner=user,
            uploaded_file=upload_csv(b"name,age\nAlice,30,extra\n"),
            name="Bad",
        )
    assert not any(Path(settings.MEDIA_ROOT).rglob("*.csv"))


# ---------------------------------------------------------------------------
# Dataset API
# ---------------------------------------------------------------------------


def test_upload_valid_csv_returns_metadata_and_report(auth_client, upload_csv, user):
    response = auth_client.post(DATASETS_URL, upload_payload(upload_csv), format="multipart")

    assert response.status_code == 201
    assert response.data["status"] == Dataset.Status.VALIDATED
    assert response.data["profile_status"] == Dataset.ProfileStatus.COMPLETED
    assert response.data["record_count"] == 2
    assert response.data["column_count"] == 3
    assert "file" not in response.data
    assert "media" not in str(response.data).lower()

    dataset = Dataset.objects.get(pk=response.data["id"])
    assert dataset.owner == user

    report_response = auth_client.get(profile_url(dataset.id))
    assert report_response.status_code == 200
    assert report_response.data["summary"]["total_records"] == 2


def test_upload_requires_authentication(api_client, upload_csv):
    response = api_client.post(DATASETS_URL, upload_payload(upload_csv), format="multipart")
    assert response.status_code == 401
    assert Dataset.objects.count() == 0


def test_upload_rejects_unsupported_extension(auth_client, upload_csv):
    response = auth_client.post(
        DATASETS_URL,
        upload_payload(upload_csv, filename="data.txt"),
        format="multipart",
    )
    assert response.status_code == 400
    assert Dataset.objects.count() == 0


def test_upload_rejects_empty_file(auth_client, upload_csv):
    response = auth_client.post(
        DATASETS_URL,
        upload_payload(upload_csv, content=b""),
        format="multipart",
    )
    assert response.status_code == 400
    assert response.data["errors"][0]["code"] == "empty_file"
    assert Dataset.objects.count() == 0


def test_upload_rejects_malformed_csv(auth_client, upload_csv):
    response = auth_client.post(
        DATASETS_URL,
        upload_payload(upload_csv, content=b"name,age\nAlice,30,extra\n"),
        format="multipart",
    )
    assert response.status_code == 400
    assert response.data["errors"][0]["code"] == "inconsistent_column_count"
    assert Dataset.objects.count() == 0


def test_upload_rejects_duplicate_columns(auth_client, upload_csv):
    response = auth_client.post(
        DATASETS_URL,
        upload_payload(upload_csv, content=b"name,name\nAlice,Bob\n"),
        format="multipart",
    )
    assert response.status_code == 400
    assert response.data["errors"][0]["code"] == "duplicate_column_name"


def test_upload_rejects_oversized_file(auth_client, upload_csv, settings):
    settings.ASDE_MAX_UPLOAD_SIZE_BYTES = 10
    response = auth_client.post(
        DATASETS_URL,
        upload_payload(upload_csv),
        format="multipart",
    )
    assert response.status_code == 400
    assert "file" in response.data
    assert Dataset.objects.count() == 0


def test_list_only_returns_own_datasets(auth_client, create_dataset, user, other_user):
    own = create_dataset(user, name="Own")
    create_dataset(other_user, name="Other")

    response = auth_client.get(DATASETS_URL)
    assert response.status_code == 200
    assert response.data["count"] == 1
    assert response.data["results"][0]["id"] == str(own.id)


def test_admin_can_see_all_datasets(admin_client, create_dataset, user, admin_user):
    create_dataset(user, name="User dataset")
    create_dataset(admin_user, name="Admin dataset")

    response = admin_client.get(DATASETS_URL)
    assert response.status_code == 200
    assert response.data["count"] == 2


def test_list_is_paginated(auth_client, create_dataset, user):
    for index in range(3):
        create_dataset(user, name=f"Dataset {index}")

    response = auth_client.get(DATASETS_URL, {"page_size": 2})
    assert response.status_code == 200
    assert response.data["count"] == 3
    assert len(response.data["results"]) == 2
    assert response.data["next"] is not None


def test_retrieve_dataset(auth_client, create_dataset, user):
    dataset = create_dataset(user)
    response = auth_client.get(detail_url(dataset.id))
    assert response.status_code == 200
    assert response.data["id"] == str(dataset.id)


def test_cross_user_access_is_hidden(auth_client, other_auth_client, create_dataset, user):
    dataset = create_dataset(user)

    assert other_auth_client.get(detail_url(dataset.id)).status_code == 404
    assert other_auth_client.delete(detail_url(dataset.id)).status_code == 404
    assert other_auth_client.post(validate_url(dataset.id)).status_code == 404
    assert other_auth_client.post(profile_url(dataset.id)).status_code == 404
    assert other_auth_client.get(profile_url(dataset.id)).status_code == 404


def test_validation_endpoint_runs_and_returns_dataset(auth_client, create_dataset, user):
    dataset = create_dataset(user)
    response = auth_client.post(validate_url(dataset.id))
    assert response.status_code == 200
    assert response.data["status"] == Dataset.Status.VALIDATED


def test_validation_endpoint_persists_failure(auth_client, create_dataset, user, settings):
    dataset = create_dataset(user)
    # Simulate an externally damaged stored file without modifying the original
    # upload path used by production request handling.
    with dataset.file.open("wb") as handle:
        handle.write(b"name,age\nAlice,30,extra\n")
    dataset.file_size = 26
    dataset.save(update_fields=["file_size"])

    response = auth_client.post(validate_url(dataset.id))
    assert response.status_code == 400
    assert response.data["errors"][0]["code"] == "inconsistent_column_count"
    dataset.refresh_from_db()
    assert dataset.status == Dataset.Status.FAILED


def test_delete_dataset_removes_file_and_reports(
    auth_client,
    create_dataset,
    user,
    django_capture_on_commit_callbacks,
):
    dataset = create_dataset(user)
    path = Path(dataset.file.path)
    assert path.exists()

    with django_capture_on_commit_callbacks(execute=True):
        response = auth_client.delete(detail_url(dataset.id))

    assert response.status_code == 204
    assert not Dataset.objects.filter(pk=dataset.id).exists()
    assert not path.exists()


def test_profile_get_without_report_returns_404(auth_client, create_dataset, user):
    dataset = create_dataset(user)
    response = auth_client.get(profile_url(dataset.id))
    assert response.status_code == 404


def test_profile_post_creates_report(auth_client, create_dataset, user):
    dataset = create_dataset(user, content=PROFILE_CSV)
    response = auth_client.post(profile_url(dataset.id))
    assert response.status_code == 201
    assert response.data["summary"]["total_records"] == 4

    latest = auth_client.get(profile_url(dataset.id))
    assert latest.status_code == 200
    assert latest.data["id"] == response.data["id"]

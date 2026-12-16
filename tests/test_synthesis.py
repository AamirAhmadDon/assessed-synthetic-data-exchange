"""Synthetic data generation tests (Sprint 2 Stage B)."""

from __future__ import annotations

import csv
import json
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest
from django.conf import settings

from apps.ml_worker import MLWorkerClient
from apps.synthesis.exceptions import (
    SynthesisConflictError,
    SynthesisFailedError,
    SynthesisRequestError,
    SynthesisTimeoutError,
    SynthesisUnavailableError,
)
from apps.synthesis.models import SyntheticDataset
from apps.synthesis.services.generation import (
    generate_synthetic_dataset,
    normalize_generation_config,
)

pytestmark = pytest.mark.django_db

PROJECT_ROOT = Path(__file__).resolve().parent.parent
REAL_WORKER_PYTHON = PROJECT_ROOT / ".venv-ml" / "Scripts" / "python.exe"

SYNTHESIS_CSV = (
    b"customer_id,name,age,city,active,email\n"
    b"1,Alice,30,Kathmandu,true,alice@example.com\n"
    b"2,Bob,25,Pokhara,false,bob@example.com\n"
    b"3,Carol,41,Lalitpur,true,carol@example.com\n"
    b"4,Dave,36,Kathmandu,false,dave@example.com\n"
    b"5,Eve,29,Pokhara,true,eve@example.com\n"
)

UNIQUE_SOURCE_VALUE = "UNIQUE-SOURCE-VALUE-7431"


class ModeClient:
    """Delegate to the real subprocess client while injecting a fake mode."""

    def __init__(self, mode: str | None = None, **overrides) -> None:
        options = {
            "worker_python": sys.executable,
            "worker_module": "tests.fake_ml_worker",
            "timeout": 10,
        }
        options.update(overrides)
        self.mode = mode
        self._client = MLWorkerClient(**options)

    def run(self, command, payload=None, *, timeout=None, request_id=None):
        payload = dict(payload or {})
        if self.mode:
            payload["mode"] = self.mode
        return self._client.run(
            command,
            payload,
            timeout=timeout,
            request_id=request_id,
        )


class RecordingModeClient(ModeClient):
    """Record the timeout for assertions without changing worker behaviour."""

    last_timeout = None

    def run(self, command, payload=None, *, timeout=None, request_id=None):
        self.last_timeout = timeout
        return super().run(
            command,
            payload,
            timeout=timeout,
            request_id=request_id,
        )


def generate(dataset, *, mode: str | None = None, client=None, **overrides):
    options = {
        "model_type": "gaussian_copula",
        "row_count": 5,
        "random_seed": 42,
        "name": "Synthetic test",
    }
    options.update(overrides)
    return generate_synthetic_dataset(
        dataset=dataset,
        client=client or ModeClient(mode),
        **options,
    )


def synthetic_media_files() -> list[Path]:
    root = Path(settings.MEDIA_ROOT) / "synthetic"
    return [path for path in root.rglob("*") if path.is_file()] if root.exists() else []


def read_csv(path: Path) -> list[list[str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.reader(handle))


# ---------------------------------------------------------------------------
# Service: success paths
# ---------------------------------------------------------------------------


def test_gaussian_copula_generation_stores_validated_output(
    create_dataset, user, settings
):
    settings.ASDE_SYNTHESIS_MAX_OUTPUT_BYTES = 1024 * 1024
    dataset = create_dataset(user, content=SYNTHESIS_CSV, name="Source data")
    source_checksum = dataset.checksum_sha256
    source_size = dataset.file_size

    synthetic = generate(dataset, mode="generate")

    assert synthetic.source_dataset_id == dataset.id
    assert synthetic.model_type == SyntheticDataset.ModelType.GAUSSIAN_COPULA
    assert synthetic.random_seed == 42
    assert synthetic.row_count == 5
    assert synthetic.column_count == 6
    assert synthetic.file_size > 0
    assert len(synthetic.checksum_sha256) == 64
    assert synthetic.file.name.startswith("synthetic/")
    assert Path(synthetic.file.path).is_file()

    rows = read_csv(Path(synthetic.file.path))
    assert rows[0] == ["customer_id", "name", "age", "city", "active", "email"]
    assert len(rows) == 6

    metadata = synthetic.generation_metadata
    assert metadata["source_row_count"] == 5
    assert metadata["training_row_count"] == 5
    assert metadata["warnings"] == []
    assert set(metadata["column_sdtypes"]) == set(rows[0])
    assert metadata["engine"]["sdv_version"] == "2.2.0"
    assert metadata["source_checksum_sha256"] == source_checksum
    assert metadata["source_checksum_configured"] is True
    assert metadata["source_checksum_verified"] is True

    # The original upload is untouched.
    dataset.refresh_from_db()
    assert dataset.checksum_sha256 == source_checksum
    assert dataset.file_size == source_size
    assert synthetic.generation_config["model"] == {}


def test_generation_metadata_does_not_include_source_values(
    create_dataset, user
):
    content = (
        f"customer_id,name,age,city\n1,{UNIQUE_SOURCE_VALUE},30,Kathmandu\n"
        "2,Bob,25,Pokhara\n"
    ).encode()
    dataset = create_dataset(user, content=content)

    synthetic = generate(dataset, mode="generate_metadata_value")

    serialized = json.dumps(synthetic.generation_metadata)
    assert UNIQUE_SOURCE_VALUE not in serialized
    assert "ALICE-SENSITIVE-VALUE" not in serialized
    assert "leak" not in synthetic.generation_metadata


def test_source_values_are_not_logged(create_dataset, user, caplog):
    content = (
        f"customer_id,name,age,city\n1,{UNIQUE_SOURCE_VALUE},30,Kathmandu\n"
        "2,Bob,25,Pokhara\n"
    ).encode()
    dataset = create_dataset(user, content=content)

    with caplog.at_level("DEBUG"):
        generate(dataset, mode="generate")

    assert UNIQUE_SOURCE_VALUE not in caplog.text


def test_ctgan_generation_records_effective_configuration(create_dataset, user):
    dataset = create_dataset(user, content=SYNTHESIS_CSV)

    synthetic = generate(
        dataset,
        mode="generate",
        model_type="ctgan",
        config={"epochs": 5, "batch_size": 20},
    )

    assert synthetic.model_type == SyntheticDataset.ModelType.CTGAN
    assert synthetic.generation_config["model"] == {"epochs": 5, "batch_size": 20}
    assert synthetic.generation_config["row_count"] == 5
    assert synthetic.generation_config["random_seed"] == 42


def test_ctgan_defaults_are_recorded(create_dataset, user):
    dataset = create_dataset(user, content=SYNTHESIS_CSV)

    synthetic = generate(dataset, mode="generate", model_type="ctgan", config={})

    assert synthetic.generation_config["model"] == {
        "epochs": settings.ASDE_SYNTHESIS_CTGAN_DEFAULT_EPOCHS,
        "batch_size": settings.ASDE_SYNTHESIS_CTGAN_DEFAULT_BATCH_SIZE,
    }


def test_ctgan_uses_the_synthesis_timeout(create_dataset, user, settings):
    settings.ASDE_SYNTHESIS_TIMEOUT_SECONDS = 37
    dataset = create_dataset(user, content=SYNTHESIS_CSV)
    client = RecordingModeClient("generate")

    generate(
        dataset,
        client=client,
        model_type="ctgan",
        config={"epochs": 1, "batch_size": 10},
    )

    assert client.last_timeout == 37


def test_default_name_uses_source_name(create_dataset, user):
    dataset = create_dataset(user, content=SYNTHESIS_CSV, name="Nepal survey")

    synthetic = generate(dataset, mode="generate", name="")

    assert synthetic.name == "Nepal survey synthetic"


# ---------------------------------------------------------------------------
# Service: input validation and integrity
# ---------------------------------------------------------------------------


def test_unvalidated_source_is_rejected(create_dataset, user):
    dataset = create_dataset(user, content=SYNTHESIS_CSV)
    dataset.status = dataset.Status.FAILED
    dataset.save(update_fields=["status"])

    with pytest.raises(SynthesisConflictError, match="validated"):
        generate(dataset)

    assert not SyntheticDataset.objects.exists()


def test_checksum_mismatch_is_rejected_before_worker(create_dataset, user):
    dataset = create_dataset(user, content=SYNTHESIS_CSV)
    dataset.checksum_sha256 = "0" * 64
    dataset.save(update_fields=["checksum_sha256"])

    with pytest.raises(SynthesisConflictError, match="integrity"):
        generate(dataset, mode="generate")

    assert not SyntheticDataset.objects.exists()


def test_missing_source_file_is_rejected(create_dataset, user):
    dataset = create_dataset(user, content=SYNTHESIS_CSV)
    Path(dataset.file.path).unlink()

    with pytest.raises(SynthesisConflictError, match="could not be read"):
        generate(dataset)

    assert not SyntheticDataset.objects.exists()


def test_source_input_limit_is_enforced(create_dataset, user, settings):
    dataset = create_dataset(user, content=SYNTHESIS_CSV)
    settings.ASDE_SYNTHESIS_MAX_INPUT_BYTES = 10

    with pytest.raises(SynthesisConflictError, match="input limit"):
        generate(dataset)

    assert not SyntheticDataset.objects.exists()


def test_ctgan_rejects_single_source_record(create_dataset, user):
    dataset = create_dataset(
        user,
        content=b"customer_id,name\n1,Alice\n",
    )

    with pytest.raises(SynthesisConflictError, match="two source records"):
        generate(dataset, model_type="ctgan")

    assert not SyntheticDataset.objects.exists()


@pytest.mark.parametrize(
    ("model_type", "config"),
    [
        ("gaussian_copula", {"epochs": 10}),
        ("ctgan", {"unknown": 1}),
        ("ctgan", {"epochs": 0}),
        ("ctgan", {"epochs": 301}),
        ("ctgan", {"batch_size": 9}),
        ("ctgan", {"batch_size": 1010}),
    ],
)
def test_invalid_configuration_is_rejected(model_type, config):
    with pytest.raises(SynthesisRequestError):
        normalize_generation_config(model_type, config)


def test_service_rejects_invalid_row_count(create_dataset, user):
    dataset = create_dataset(user, content=SYNTHESIS_CSV)

    for row_count in (0, -1, settings.ASDE_SYNTHESIS_MAX_ROWS + 1):
        with pytest.raises(SynthesisRequestError):
            generate(dataset, row_count=row_count)


# ---------------------------------------------------------------------------
# Service: worker and output failures
# ---------------------------------------------------------------------------


def test_worker_command_error_is_mapped_to_safe_failure(create_dataset, user, caplog):
    dataset = create_dataset(user, content=SYNTHESIS_CSV)
    with caplog.at_level("DEBUG"):
        with pytest.raises(SynthesisFailedError):
            generate(dataset, mode="error")

    assert not SyntheticDataset.objects.exists()
    assert "UNIQUE-SOURCE-VALUE" not in caplog.text


def test_worker_crash_is_mapped_to_safe_failure(create_dataset, user):
    dataset = create_dataset(user, content=SYNTHESIS_CSV)

    with pytest.raises(SynthesisFailedError):
        generate(dataset, mode="exit")

    assert not SyntheticDataset.objects.exists()


def test_worker_protocol_error_is_mapped_to_safe_failure(create_dataset, user):
    dataset = create_dataset(user, content=SYNTHESIS_CSV)

    with pytest.raises(SynthesisFailedError):
        generate(dataset, mode="malformed_json")

    assert not SyntheticDataset.objects.exists()


def test_worker_timeout_is_mapped_and_cleans_partial_output(
    create_dataset, user, settings, tmp_path, monkeypatch
):
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    settings.ASDE_SYNTHESIS_TIMEOUT_SECONDS = 0.5
    dataset = create_dataset(user, content=SYNTHESIS_CSV)

    with pytest.raises(SynthesisTimeoutError):
        generate(dataset, mode="generate_partial_then_timeout")

    assert not SyntheticDataset.objects.exists()
    assert not synthetic_media_files()
    assert not list(tmp_path.glob("asde-synthesis-*"))
    assert not list(tmp_path.glob("asde-ml-*"))


def test_worker_unavailable_is_mapped(create_dataset, user, tmp_path):
    dataset = create_dataset(user, content=SYNTHESIS_CSV)
    client = ModeClient(worker_python=tmp_path / "missing-python.exe")

    with pytest.raises(SynthesisUnavailableError):
        generate(dataset, client=client)

    assert not SyntheticDataset.objects.exists()


@pytest.mark.parametrize(
    "mode",
    [
        "generate_wrong_columns",
        "generate_wrong_rows",
        "generate_nul",
        "generate_invalid_encoding",
        "generate_missing_output",
        "generate_result_mismatch",
        "generate_unsafe_warning",
    ],
)
def test_invalid_worker_output_is_rejected(create_dataset, user, mode):
    dataset = create_dataset(user, content=SYNTHESIS_CSV)

    with pytest.raises(SynthesisFailedError):
        generate(dataset, mode=mode)

    assert not SyntheticDataset.objects.exists()
    assert not synthetic_media_files()


def test_oversized_output_is_rejected(create_dataset, user, settings):
    dataset = create_dataset(user, content=SYNTHESIS_CSV)
    settings.ASDE_SYNTHESIS_MAX_OUTPUT_BYTES = 50

    with pytest.raises(SynthesisFailedError, match="size limit"):
        generate(dataset, mode="generate_oversized_output")

    assert not SyntheticDataset.objects.exists()
    assert not synthetic_media_files()


def test_tampered_private_copy_is_detected(create_dataset, user):
    dataset = create_dataset(user, content=SYNTHESIS_CSV)

    with pytest.raises(SynthesisFailedError, match="changed during generation"):
        generate(dataset, mode="generate_tamper_input")

    assert not SyntheticDataset.objects.exists()
    assert not synthetic_media_files()


def test_temporary_workspace_is_removed_on_failure(
    create_dataset, user, tmp_path, monkeypatch
):
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    dataset = create_dataset(user, content=SYNTHESIS_CSV)

    with pytest.raises(SynthesisFailedError):
        generate(dataset, mode="generate_wrong_rows")

    assert not list(tmp_path.glob("asde-synthesis-*"))
    assert not list(tmp_path.glob("asde-ml-*"))


def test_database_persistence_failure_cleans_stored_file(create_dataset, user):
    dataset = create_dataset(user, content=SYNTHESIS_CSV)

    with patch.object(
        SyntheticDataset,
        "save",
        side_effect=RuntimeError("database unavailable"),
    ):
        with pytest.raises(SynthesisFailedError, match="could not be stored"):
            generate(dataset, mode="generate")

    assert not SyntheticDataset.objects.exists()
    assert not synthetic_media_files()


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------


def _generation_url(dataset_id) -> str:
    return f"/api/v1/datasets/{dataset_id}/synthetic/"


def _patch_successful_generation(monkeypatch, mode: str = "generate") -> None:
    monkeypatch.setattr(
        "apps.synthesis.views.generate_synthetic_dataset",
        lambda **kwargs: generate(client=ModeClient(mode), **kwargs),
    )


def test_generation_requires_authentication(api_client, create_dataset, user):
    dataset = create_dataset(user, content=SYNTHESIS_CSV)

    assert api_client.post(_generation_url(dataset.id), {}, format="json").status_code == 401
    assert api_client.get(_generation_url(dataset.id)).status_code == 401
    assert api_client.get(f"/api/v1/synthetic/{dataset.id}/").status_code == 401


def test_owner_can_generate_list_retrieve_download_and_delete(
    auth_client, create_dataset, user, monkeypatch, django_capture_on_commit_callbacks
):
    _patch_successful_generation(monkeypatch)
    dataset = create_dataset(user, content=SYNTHESIS_CSV)
    url = _generation_url(dataset.id)

    created = auth_client.post(
        url,
        {
            "model_type": "gaussian_copula",
            "row_count": 5,
            "random_seed": 42,
            "name": "Generated sample",
        },
        format="json",
    )
    assert created.status_code == 201
    assert created.data["model_type"] == "gaussian_copula"
    assert created.data["source_dataset"] == dataset.id
    assert created.data["random_seed"] == 42
    assert created.data["row_count"] == 5
    rendered = created.json()
    assert rendered["source_dataset"] == str(dataset.id)
    assert "file" not in rendered
    assert "path" not in json.dumps(rendered).lower()
    synthetic_id = created.data["id"]

    listed = auth_client.get(url)
    assert listed.status_code == 200
    assert len(listed.data) == 1
    assert listed.data[0]["id"] == synthetic_id

    detail = auth_client.get(f"/api/v1/synthetic/{synthetic_id}/")
    assert detail.status_code == 200
    assert detail.data["id"] == synthetic_id

    download = auth_client.get(f"/api/v1/synthetic/{synthetic_id}/download/")
    assert download.status_code == 200
    assert download["Content-Type"].startswith("text/csv")
    assert b"customer_id" in b"".join(download.streaming_content)

    synthetic = SyntheticDataset.objects.get(pk=synthetic_id)
    path = Path(synthetic.file.path)
    assert path.exists()

    with django_capture_on_commit_callbacks(execute=True):
        deleted = auth_client.delete(f"/api/v1/synthetic/{synthetic_id}/")
    assert deleted.status_code == 204
    assert not SyntheticDataset.objects.filter(pk=synthetic_id).exists()
    assert not path.exists()


def test_cross_user_access_is_hidden(
    auth_client, other_auth_client, create_dataset, user, monkeypatch
):
    _patch_successful_generation(monkeypatch)
    dataset = create_dataset(user, content=SYNTHESIS_CSV)
    created = auth_client.post(
        _generation_url(dataset.id),
        {"model_type": "gaussian_copula", "row_count": 5},
        format="json",
    )
    synthetic_id = created.data["id"]

    assert other_auth_client.get(_generation_url(dataset.id)).status_code == 404
    assert other_auth_client.post(_generation_url(dataset.id), {}, format="json").status_code == 404
    assert other_auth_client.get(f"/api/v1/synthetic/{synthetic_id}/").status_code == 404
    assert (
        other_auth_client.get(f"/api/v1/synthetic/{synthetic_id}/download/").status_code
        == 404
    )
    assert other_auth_client.delete(f"/api/v1/synthetic/{synthetic_id}/").status_code == 404


def test_admin_can_access_generated_output(
    admin_client, create_dataset, user, monkeypatch
):
    _patch_successful_generation(monkeypatch)
    dataset = create_dataset(user, content=SYNTHESIS_CSV)
    created = admin_client.post(
        _generation_url(dataset.id),
        {"model_type": "gaussian_copula", "row_count": 5},
        format="json",
    )
    assert created.status_code == 201
    assert admin_client.get(_generation_url(dataset.id)).status_code == 200
    assert admin_client.get(f"/api/v1/synthetic/{created.data['id']}/").status_code == 200


@pytest.mark.parametrize(
    "payload",
    [
        {"model_type": "unknown", "row_count": 5},
        {"model_type": "gaussian_copula", "row_count": 0},
        {"model_type": "gaussian_copula", "row_count": 5, "config": {"epochs": 1}},
        {"model_type": "ctgan", "row_count": 5, "config": {"unknown": 1}},
        {"model_type": "ctgan", "row_count": 5, "config": {"epochs": 0}},
        {"model_type": "ctgan", "row_count": 5, "config": {"batch_size": 9}},
    ],
)
def test_invalid_generation_requests_return_400(
    auth_client, create_dataset, user, payload
):
    dataset = create_dataset(user, content=SYNTHESIS_CSV)
    response = auth_client.post(_generation_url(dataset.id), payload, format="json")
    assert response.status_code == 400


def test_unvalidated_source_returns_409(auth_client, create_dataset, user):
    dataset = create_dataset(user, content=SYNTHESIS_CSV)
    dataset.status = dataset.Status.FAILED
    dataset.save(update_fields=["status"])

    response = auth_client.post(
        _generation_url(dataset.id),
        {"model_type": "gaussian_copula", "row_count": 5},
        format="json",
    )
    assert response.status_code == 409
    assert response.data["code"] == "synthesis_conflict"


def test_worker_unavailable_returns_503(
    auth_client, create_dataset, user, settings, tmp_path
):
    dataset = create_dataset(user, content=SYNTHESIS_CSV)
    settings.ASDE_ML_WORKER_PYTHON = tmp_path / "missing-python.exe"

    response = auth_client.post(
        _generation_url(dataset.id),
        {"model_type": "gaussian_copula", "row_count": 5},
        format="json",
    )
    assert response.status_code == 503
    assert response.data["code"] == "synthesis_worker_unavailable"


def test_generation_failure_returns_safe_500(
    auth_client, create_dataset, user, monkeypatch
):
    _patch_successful_generation(monkeypatch, mode="generate_wrong_rows")
    dataset = create_dataset(user, content=SYNTHESIS_CSV)

    response = auth_client.post(
        _generation_url(dataset.id),
        {"model_type": "gaussian_copula", "row_count": 5},
        format="json",
    )
    assert response.status_code == 500
    assert response.data["code"] == "synthesis_failed"
    assert "customer_id" not in json.dumps(response.data)
    assert UNIQUE_SOURCE_VALUE not in json.dumps(response.data)


def test_download_missing_file_returns_404(
    auth_client, create_dataset, user, monkeypatch
):
    _patch_successful_generation(monkeypatch)
    dataset = create_dataset(user, content=SYNTHESIS_CSV)
    created = auth_client.post(
        _generation_url(dataset.id),
        {"model_type": "gaussian_copula", "row_count": 5},
        format="json",
    )
    synthetic = SyntheticDataset.objects.get(pk=created.data["id"])
    Path(synthetic.file.path).unlink()

    response = auth_client.get(f"/api/v1/synthetic/{synthetic.id}/download/")
    assert response.status_code == 404


def test_schema_documents_synthesis_paths(api_client):
    response = api_client.get("/api/schema/", {"format": "json"})
    assert response.status_code == 200
    paths = json.loads(response.content)["paths"]
    assert "/api/v1/datasets/{dataset_id}/synthetic/" in paths
    assert "/api/v1/synthetic/{id}/" in paths
    assert "/api/v1/synthetic/{id}/download/" in paths


# ---------------------------------------------------------------------------
# Real worker smoke tests
# ---------------------------------------------------------------------------


def _require_real_worker():
    if not REAL_WORKER_PYTHON.is_file():
        pytest.skip("ML worker environment is not installed")


def test_real_worker_gaussian_copula_end_to_end(create_dataset, user):
    _require_real_worker()
    dataset = create_dataset(user, content=SYNTHESIS_CSV, name="Real GC source")

    synthetic = generate_synthetic_dataset(
        dataset=dataset,
        model_type="gaussian_copula",
        row_count=4,
        random_seed=123,
        name="Real GC synthetic",
    )

    assert synthetic.row_count == 4
    assert synthetic.model_type == SyntheticDataset.ModelType.GAUSSIAN_COPULA
    rows = read_csv(Path(synthetic.file.path))
    assert len(rows) == 5
    assert rows[0] == ["customer_id", "name", "age", "city", "active", "email"]
    assert synthetic.generation_metadata["source_row_count"] == 5
    assert synthetic.generation_metadata["engine"]["sdv_version"] == "2.2.0"
    dataset.refresh_from_db()
    assert dataset.status == dataset.Status.VALIDATED


def test_real_worker_ctgan_end_to_end(create_dataset, user, settings):
    _require_real_worker()
    settings.ASDE_SYNTHESIS_TIMEOUT_SECONDS = 300
    dataset = create_dataset(user, content=SYNTHESIS_CSV, name="Real CTGAN source")

    synthetic = generate_synthetic_dataset(
        dataset=dataset,
        model_type="ctgan",
        row_count=3,
        random_seed=321,
        config={"epochs": 1, "batch_size": 10},
        name="Real CTGAN synthetic",
    )

    assert synthetic.row_count == 3
    assert synthetic.model_type == SyntheticDataset.ModelType.CTGAN
    assert synthetic.generation_config["model"] == {"epochs": 1, "batch_size": 10}
    rows = read_csv(Path(synthetic.file.path))
    assert len(rows) == 4
    assert rows[0] == ["customer_id", "name", "age", "city", "active", "email"]
    assert synthetic.generation_metadata["engine"]["ctgan_version"] == "0.13.0"


def test_real_worker_gaussian_copula_handles_all_null_column(create_dataset, user):
    _require_real_worker()
    dataset = create_dataset(
        user,
        content=(
            b"customer_id,name,notes\n"
            b"1,Alice,\n"
            b"2,Bob,\n"
            b"3,Carol,\n"
            b"4,Dave,\n"
        ),
        name="All-null column source",
    )

    synthetic = generate_synthetic_dataset(
        dataset=dataset,
        model_type="gaussian_copula",
        row_count=3,
        random_seed=99,
        name="All-null synthetic",
    )

    rows = read_csv(Path(synthetic.file.path))
    assert rows[0] == ["customer_id", "name", "notes"]
    assert len(rows) == 4
    assert all(row[2] == "" for row in rows[1:])
    assert synthetic.generation_metadata["warnings"].count("all_null_column:notes") == 1

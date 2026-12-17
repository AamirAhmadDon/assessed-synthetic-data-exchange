"""Privacy and utility evaluation tests (Sprint 2 Stage D)."""

from __future__ import annotations

import copy
import hashlib
import json
import math
import sys
import tempfile
from pathlib import Path

import pytest
from django.core.files.base import ContentFile

from apps.evaluation.exceptions import (
    EvaluationConflictError,
    EvaluationFailedError,
    EvaluationRequestError,
    EvaluationTimeoutError,
    EvaluationUnavailableError,
)
from apps.evaluation.models import EvaluationJob
from apps.evaluation.services.evaluation import (
    create_evaluation_job,
    normalize_evaluation_config,
)
from apps.ml_worker import MLWorkerClient
from apps.synthesis.models import SyntheticDataset
from workers.ml.evaluation import _validate_payload, evaluate
from workers.ml.protocol import WorkerError

pytestmark = pytest.mark.django_db

PROJECT_ROOT = Path(__file__).resolve().parent.parent
REAL_WORKER_PYTHON = PROJECT_ROOT / ".venv-ml" / "Scripts" / "python.exe"

EVALUATION_CSV = (
    b"customer_id,name,age,city,active,churn\n"
    b"1,Alice,30,Kathmandu,true,0\n"
    b"2,Bob,25,Pokhara,false,1\n"
    b"3,Carol,41,Lalitpur,true,0\n"
    b"4,Dave,36,Kathmandu,false,1\n"
    b"5,Eve,29,Pokhara,true,0\n"
    b"6,Frank,38,Bhaktapur,false,1\n"
    b"7,Grace,27,Kathmandu,true,0\n"
    b"8,Heidi,45,Pokhara,false,1\n"
)

EVALUATION_CSV_SYNTHETIC = (
    b"customer_id,name,age,city,active,churn\n"
    b"1,Alice,31,Kathmandu,true,0\n"
    b"2,Bob,26,Pokhara,false,1\n"
    b"3,Carol,42,Lalitpur,true,0\n"
    b"4,Dave,37,Kathmandu,false,1\n"
    b"5,Eve,30,Pokhara,true,0\n"
    b"6,Frank,39,Bhaktapur,false,1\n"
    b"7,Grace,28,Kathmandu,true,0\n"
    b"8,Heidi,46,Pokhara,false,1\n"
)

UNIQUE_SOURCE_VALUE = "UNIQUE-SOURCE-VALUE-7431"


class ModeClient:
    """Delegate to the subprocess client while injecting a fake mode."""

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


def create_synthetic(
    dataset,
    *,
    content: bytes = EVALUATION_CSV_SYNTHETIC,
    name: str = "Synthetic evaluation",
    row_count: int = 8,
) -> SyntheticDataset:
    return SyntheticDataset.objects.create(
        source_dataset=dataset,
        name=name,
        model_type=SyntheticDataset.ModelType.GAUSSIAN_COPULA,
        random_seed=42,
        generation_config={},
        generation_metadata={},
        schema=dataset.schema,
        row_count=row_count,
        column_count=len(dataset.schema),
        file=ContentFile(content, name="synthetic.csv"),
        file_size=len(content),
        checksum_sha256=hashlib.sha256(content).hexdigest(),
    )


def run_evaluation(synthetic, *, mode: str | None = None, client=None, **overrides):
    return create_evaluation_job(
        synthetic_dataset=synthetic,
        client=client or ModeClient(mode),
        **overrides,
    )


def evaluation_media_files() -> list[Path]:
    root = Path(tempfile.gettempdir())
    return list(root.glob("asde-evaluation-*"))


# ---------------------------------------------------------------------------
# Service: success paths and persistence
# ---------------------------------------------------------------------------


def test_default_evaluation_persists_completed_aggregate_metrics(create_dataset, user):
    dataset = create_dataset(user, content=EVALUATION_CSV, name="Source data")
    synthetic = create_synthetic(dataset)
    source_checksum = dataset.checksum_sha256
    synthetic_checksum = synthetic.checksum_sha256

    job = run_evaluation(synthetic, mode="evaluate", random_seed=42)

    assert job.status == EvaluationJob.Status.COMPLETED
    assert job.owner_id == user.id
    assert job.source_dataset_id == dataset.id
    assert job.synthetic_dataset_id == synthetic.id
    assert job.failure_code == ""
    assert job.failure_message == ""
    assert job.started_at is not None
    assert job.completed_at is not None
    assert job.duration_ms >= 0
    assert job.configuration["target_column"] is None
    assert job.configuration["task_type"] is None
    assert job.configuration["random_seed"] == 42
    assert job.configuration["limits"]["max_rows"] == 50000

    metrics = job.metrics
    assert metrics["summary"]["column_count"] == 6
    assert metrics["summary"]["source_rows_used"] == 8
    assert metrics["summary"]["synthetic_rows_used"] == 8
    assert metrics["summary"]["target_column"] is None
    assert len(metrics["statistical_utility"]["columns"]) == 6
    assert 0.0 <= metrics["statistical_utility"]["score"] <= 1.0
    assert metrics["tstr"]["status"] == "not_configured"
    assert metrics["tstr"]["metrics"] is None
    assert metrics["mia"]["status"] == "completed"
    assert metrics["mia"]["method"] == "distinguishability_logistic_regression"
    assert metrics["dcr"]["status"] == "completed"
    assert metrics["dcr"]["direction"] == "synthetic_to_source"
    assert metrics["limitations"]
    assert len(metrics["limitations"]) >= 4

    metadata = job.metadata
    assert metadata["engine"]["sklearn_version"] == "1.10.0"
    assert metadata["engine"]["python_version"] == "3.12.0"
    assert metadata["warnings"] == []
    assert metadata["source"]["checksum_sha256"] == source_checksum
    assert metadata["source"]["checksum_verified"] is True
    assert metadata["synthetic"]["checksum_sha256"] == synthetic_checksum
    assert metadata["synthetic"]["checksum_verified"] is True
    assert "path" not in json.dumps(metadata).lower()

    dataset.refresh_from_db()
    synthetic.refresh_from_db()
    assert dataset.checksum_sha256 == source_checksum
    assert synthetic.checksum_sha256 == synthetic_checksum


def test_classification_target_defaults_to_classification(create_dataset, user):
    dataset = create_dataset(user, content=EVALUATION_CSV)
    synthetic = create_synthetic(dataset)

    job = run_evaluation(
        synthetic,
        mode="evaluate",
        target_column="churn",
        random_seed=7,
    )

    assert job.status == EvaluationJob.Status.COMPLETED
    assert job.configuration["target_column"] == "churn"
    assert job.configuration["task_type"] == "classification"
    tstr = job.metrics["tstr"]
    assert tstr["status"] == "completed"
    assert tstr["task_type"] == "classification"
    assert set(tstr["metrics"]) == {
        "accuracy",
        "balanced_accuracy",
        "macro_f1",
        "class_count",
    }
    assert 0.0 <= tstr["metrics"]["accuracy"] <= 1.0


def test_regression_target_runs_regression_tstr(create_dataset, user):
    dataset = create_dataset(user, content=EVALUATION_CSV)
    synthetic = create_synthetic(dataset)

    job = run_evaluation(
        synthetic,
        mode="evaluate",
        target_column="age",
        task_type="regression",
        random_seed=11,
    )

    assert job.status == EvaluationJob.Status.COMPLETED
    assert job.configuration["task_type"] == "regression"
    tstr = job.metrics["tstr"]
    assert tstr["status"] == "completed"
    assert set(tstr["metrics"]) == {"mae", "rmse", "r2"}
    assert tstr["metrics"]["mae"] >= 0.0
    assert tstr["metrics"]["rmse"] >= 0.0


def test_tstr_unavailable_is_recorded_without_failing_evaluation(
    create_dataset, user
):
    dataset = create_dataset(user, content=EVALUATION_CSV)
    synthetic = create_synthetic(dataset)

    job = run_evaluation(
        synthetic,
        mode="evaluate_tstr_unavailable",
        target_column="churn",
        random_seed=3,
    )

    assert job.status == EvaluationJob.Status.COMPLETED
    assert job.metrics["tstr"]["status"] == "unavailable"
    assert job.metrics["tstr"]["reason"] == "insufficient_rows"
    assert job.metrics["tstr"]["metrics"] is None
    assert job.metrics["mia"]["status"] == "completed"
    assert job.metrics["dcr"]["status"] == "completed"


def test_server_generates_seed_when_omitted(create_dataset, user):
    dataset = create_dataset(user, content=EVALUATION_CSV)
    synthetic = create_synthetic(dataset)

    job = run_evaluation(synthetic, mode="evaluate")

    seed = job.configuration["random_seed"]
    assert isinstance(seed, int)
    assert 0 <= seed <= 2**32 - 1


def test_empty_synthetic_file_marks_job_failed(create_dataset, user):
    dataset = create_dataset(user, content=EVALUATION_CSV)
    synthetic = create_synthetic(dataset, content=b"")

    with pytest.raises(EvaluationConflictError, match="empty"):
        run_evaluation(synthetic, mode="evaluate")

    job = EvaluationJob.objects.get()
    assert job.status == EvaluationJob.Status.FAILED
    assert job.failure_code == "evaluation_conflict"


def test_malformed_synthetic_header_marks_job_failed(create_dataset, user):
    dataset = create_dataset(user, content=EVALUATION_CSV)
    synthetic = create_synthetic(
        dataset,
        content=b"wrong_column\nvalue\n",
    )

    with pytest.raises(EvaluationFailedError):
        run_evaluation(synthetic, mode="evaluate")

    job = EvaluationJob.objects.get()
    assert job.status == EvaluationJob.Status.FAILED
    assert job.failure_code == "evaluation_failed"


def test_evaluation_uses_configured_timeout(create_dataset, user, settings):
    settings.ASDE_EVALUATION_TIMEOUT_SECONDS = 37
    dataset = create_dataset(user, content=EVALUATION_CSV)
    synthetic = create_synthetic(dataset)
    client = RecordingModeClient("evaluate")

    run_evaluation(synthetic, client=client, random_seed=42)

    assert client.last_timeout == 37


def test_truncation_and_caps_are_reported_as_warnings(
    create_dataset, user, settings
):
    settings.ASDE_EVALUATION_MAX_ROWS = 4
    settings.ASDE_EVALUATION_TSTR_MAX_ROWS = 4
    settings.ASDE_EVALUATION_MIA_MAX_ROWS = 4
    settings.ASDE_EVALUATION_DCR_MAX_ROWS = 4
    dataset = create_dataset(user, content=EVALUATION_CSV)
    synthetic = create_synthetic(dataset)

    job = run_evaluation(synthetic, mode="evaluate", random_seed=42)

    summary = job.metrics["summary"]
    assert summary["source_rows_truncated"] is True
    assert summary["source_rows_used"] == 4
    assert summary["source_rows_read"] == 5
    assert summary["synthetic_rows_truncated"] is True
    assert "source_rows_truncated" in job.metadata["warnings"]
    assert "synthetic_rows_truncated" in job.metadata["warnings"]
    assert job.metrics["mia"]["member_rows"] == 4
    assert job.metrics["dcr"]["source_reference_rows"] == 4


# ---------------------------------------------------------------------------
# Service: request validation and input integrity
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("kwargs", "match"),
    [
        ({"target_column": "missing_column"}, "does not exist"),
        ({"task_type": "classification"}, "target column is required"),
        ({"target_column": "city", "task_type": "regression"}, "numeric"),
        ({"target_column": "churn", "task_type": "other"}, "unsupported"),
        ({"random_seed": -1}, "range"),
        ({"random_seed": 2**32}, "range"),
        ({"random_seed": True}, "range"),
    ],
)
def test_invalid_configuration_creates_no_job(create_dataset, user, kwargs, match):
    dataset = create_dataset(user, content=EVALUATION_CSV)
    synthetic = create_synthetic(dataset)

    with pytest.raises(EvaluationRequestError, match=match):
        run_evaluation(synthetic, mode="evaluate", **kwargs)

    assert not EvaluationJob.objects.exists()


def test_normalize_config_rejects_invalid_types(create_dataset, user):
    dataset = create_dataset(user, content=EVALUATION_CSV)
    with pytest.raises(EvaluationRequestError):
        normalize_evaluation_config(dataset, target_column=123)  # type: ignore[arg-type]
    with pytest.raises(EvaluationRequestError):
        normalize_evaluation_config(dataset, task_type=42)  # type: ignore[arg-type]


def test_unvalidated_source_creates_no_job(create_dataset, user):
    dataset = create_dataset(user, content=EVALUATION_CSV)
    dataset.status = dataset.Status.FAILED
    dataset.save(update_fields=["status"])
    synthetic = create_synthetic(dataset)

    with pytest.raises(EvaluationConflictError, match="validated"):
        run_evaluation(synthetic, mode="evaluate")

    assert not EvaluationJob.objects.exists()


def test_checksum_mismatch_marks_job_failed(create_dataset, user):
    dataset = create_dataset(user, content=EVALUATION_CSV)
    synthetic = create_synthetic(dataset)
    synthetic.checksum_sha256 = "0" * 64
    synthetic.save(update_fields=["checksum_sha256"])

    with pytest.raises(EvaluationConflictError, match="integrity"):
        run_evaluation(synthetic, mode="evaluate")

    job = EvaluationJob.objects.get()
    assert job.status == EvaluationJob.Status.FAILED
    assert job.failure_code == "evaluation_conflict"
    assert job.failure_message
    assert job.metrics == {}
    assert job.completed_at is not None


def test_missing_source_file_marks_job_failed(create_dataset, user):
    dataset = create_dataset(user, content=EVALUATION_CSV)
    synthetic = create_synthetic(dataset)
    Path(dataset.file.path).unlink()

    with pytest.raises(EvaluationConflictError, match="could not be read"):
        run_evaluation(synthetic, mode="evaluate")

    job = EvaluationJob.objects.get()
    assert job.status == EvaluationJob.Status.FAILED
    assert job.failure_code == "evaluation_conflict"


def test_input_byte_limit_marks_job_failed(create_dataset, user, settings):
    dataset = create_dataset(user, content=EVALUATION_CSV)
    synthetic = create_synthetic(dataset)
    settings.ASDE_EVALUATION_MAX_INPUT_BYTES = 10

    with pytest.raises(EvaluationConflictError, match="input limit"):
        run_evaluation(synthetic, mode="evaluate")

    assert EvaluationJob.objects.get().status == EvaluationJob.Status.FAILED


# ---------------------------------------------------------------------------
# Service: worker failures, timeouts and metric validation
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("mode", "expected_error", "failure_code"),
    [
        ("error", EvaluationFailedError, "evaluation_failed"),
        ("exit", EvaluationFailedError, "evaluation_failed"),
        ("malformed_json", EvaluationFailedError, "evaluation_failed"),
        ("no_response", EvaluationFailedError, "evaluation_failed"),
        ("command_mismatch", EvaluationFailedError, "evaluation_failed"),
    ],
)
def test_worker_failures_are_persisted_as_safe_failures(
    create_dataset, user, mode, expected_error, failure_code, caplog
):
    content = EVALUATION_CSV.replace(b"Alice", UNIQUE_SOURCE_VALUE.encode())
    dataset = create_dataset(user, content=content)
    synthetic = create_synthetic(dataset)

    with caplog.at_level("DEBUG"):
        with pytest.raises(expected_error):
            run_evaluation(synthetic, mode=mode)

    job = EvaluationJob.objects.get()
    assert job.status == EvaluationJob.Status.FAILED
    assert job.failure_code == failure_code
    assert job.failure_message
    assert job.metrics == {}
    assert job.completed_at is not None
    assert UNIQUE_SOURCE_VALUE not in caplog.text
    assert UNIQUE_SOURCE_VALUE not in job.failure_message


def test_worker_unavailable_is_persisted_as_safe_failure(create_dataset, user, tmp_path):
    dataset = create_dataset(user, content=EVALUATION_CSV)
    synthetic = create_synthetic(dataset)
    client = ModeClient(worker_python=tmp_path / "missing-python.exe")

    with pytest.raises(EvaluationUnavailableError):
        run_evaluation(synthetic, client=client)

    job = EvaluationJob.objects.get()
    assert job.status == EvaluationJob.Status.FAILED
    assert job.failure_code == "evaluation_worker_unavailable"


def test_worker_timeout_is_persisted_and_workspace_cleaned(
    create_dataset, user, settings, tmp_path, monkeypatch
):
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    settings.ASDE_EVALUATION_TIMEOUT_SECONDS = 0.5
    dataset = create_dataset(user, content=EVALUATION_CSV)
    synthetic = create_synthetic(dataset)

    with pytest.raises(EvaluationTimeoutError):
        run_evaluation(synthetic, mode="evaluate_timeout")

    job = EvaluationJob.objects.get()
    assert job.status == EvaluationJob.Status.FAILED
    assert job.failure_code == "evaluation_timeout"
    assert not list(tmp_path.glob("asde-evaluation-*"))
    assert not list(tmp_path.glob("asde-ml-*"))


def test_tampered_private_input_copy_is_detected(create_dataset, user):
    dataset = create_dataset(user, content=EVALUATION_CSV)
    synthetic = create_synthetic(dataset)

    with pytest.raises(EvaluationFailedError, match="changed during evaluation"):
        run_evaluation(synthetic, mode="evaluate_tamper_input")

    job = EvaluationJob.objects.get()
    assert job.status == EvaluationJob.Status.FAILED
    assert job.failure_code == "evaluation_failed"


@pytest.mark.parametrize(
    "mode",
    [
        "evaluate_invalid_score",
        "evaluate_missing_section",
        "evaluate_wrong_column",
        "evaluate_wrong_summary_rows",
        "evaluate_wrong_target",
        "evaluate_wrong_dcr_threshold",
        "evaluate_invalid_tstr_metrics",
        "evaluate_nan_metric",
        "evaluate_bad_engine",
    ],
)
def test_invalid_worker_metrics_are_rejected(create_dataset, user, mode):
    dataset = create_dataset(user, content=EVALUATION_CSV)
    synthetic = create_synthetic(dataset)

    with pytest.raises(EvaluationFailedError):
        run_evaluation(
            synthetic,
            mode=mode,
            target_column="churn" if mode == "evaluate_invalid_tstr_metrics" else None,
        )

    job = EvaluationJob.objects.get()
    assert job.status == EvaluationJob.Status.FAILED
    assert job.failure_code == "evaluation_failed"
    assert job.metrics == {}


def test_temporary_workspace_is_removed_on_success(create_dataset, user, tmp_path, monkeypatch):
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    dataset = create_dataset(user, content=EVALUATION_CSV)
    synthetic = create_synthetic(dataset)

    run_evaluation(synthetic, mode="evaluate", random_seed=42)

    assert not list(tmp_path.glob("asde-evaluation-*"))
    assert not list(tmp_path.glob("asde-ml-*"))


# ---------------------------------------------------------------------------
# Service: sensitive-data prevention
# ---------------------------------------------------------------------------


def test_worker_extra_fields_and_source_values_are_not_persisted_or_logged(
    create_dataset, user, caplog
):
    content = EVALUATION_CSV.replace(b"Alice", UNIQUE_SOURCE_VALUE.encode())
    dataset = create_dataset(user, content=content)
    synthetic = create_synthetic(dataset)

    with caplog.at_level("DEBUG"):
        job = run_evaluation(synthetic, mode="evaluate_leak_extra", random_seed=42)

    assert job.status == EvaluationJob.Status.COMPLETED
    serialized_metrics = json.dumps(job.metrics)
    serialized_metadata = json.dumps(job.metadata)
    assert UNIQUE_SOURCE_VALUE not in serialized_metrics
    assert UNIQUE_SOURCE_VALUE not in serialized_metadata
    assert "ALICE-SENSITIVE-VALUE" not in serialized_metrics
    assert "ALICE-SENSITIVE-VALUE" not in serialized_metadata
    assert "raw_rows" not in serialized_metrics
    assert "nearest_record" not in serialized_metrics
    assert "leak" not in serialized_metrics
    assert UNIQUE_SOURCE_VALUE not in caplog.text
    assert "ALICE-SENSITIVE-VALUE" not in caplog.text


def test_bad_engine_metadata_is_not_persisted(create_dataset, user):
    dataset = create_dataset(user, content=EVALUATION_CSV)
    synthetic = create_synthetic(dataset)

    with pytest.raises(EvaluationFailedError):
        run_evaluation(synthetic, mode="evaluate_bad_engine")

    job = EvaluationJob.objects.get()
    assert job.status == EvaluationJob.Status.FAILED
    assert job.metadata == {}


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------


def _synthetic_evaluations_url(synthetic_id) -> str:
    return f"/api/v1/synthetic/{synthetic_id}/evaluations/"


def _patch_successful_evaluation(monkeypatch, mode: str = "evaluate") -> None:
    monkeypatch.setattr(
        "apps.evaluation.views.create_evaluation_job",
        lambda **kwargs: create_evaluation_job(
            client=ModeClient(mode),
            **kwargs,
        ),
    )


def test_evaluation_endpoints_require_authentication(
    api_client, create_dataset, user
):
    dataset = create_dataset(user, content=EVALUATION_CSV)
    synthetic = create_synthetic(dataset)

    assert api_client.get(_synthetic_evaluations_url(synthetic.id)).status_code == 401
    assert (
        api_client.post(_synthetic_evaluations_url(synthetic.id), {}, format="json").status_code
        == 401
    )
    assert api_client.get("/api/v1/evaluations/").status_code == 401
    assert api_client.get(f"/api/v1/evaluations/{synthetic.id}/").status_code == 401
    assert (
        api_client.get(f"/api/v1/evaluations/{synthetic.id}/results/").status_code
        == 401
    )


def test_owner_can_create_list_retrieve_and_get_results(
    auth_client, create_dataset, user
):
    dataset = create_dataset(user, content=EVALUATION_CSV)
    synthetic = create_synthetic(dataset)
    url = _synthetic_evaluations_url(synthetic.id)

    created = auth_client.post(
        url,
        {
            "target_column": "churn",
            "random_seed": 42,
        },
        format="json",
    )
    assert created.status_code == 201
    assert created.data["status"] == EvaluationJob.Status.COMPLETED
    assert created.data["source_dataset"] == dataset.id
    assert created.data["synthetic_dataset"] == synthetic.id
    assert created.data["configuration"]["task_type"] == "classification"
    assert created.data["configuration"]["random_seed"] == 42
    assert "metrics" not in created.data
    rendered = created.json()
    assert "file" not in rendered
    assert "path" not in json.dumps(rendered).lower()
    evaluation_id = created.data["id"]

    per_synthetic = auth_client.get(url)
    assert per_synthetic.status_code == 200
    assert len(per_synthetic.data) == 1
    assert per_synthetic.data[0]["id"] == evaluation_id

    listed = auth_client.get("/api/v1/evaluations/")
    assert listed.status_code == 200
    assert listed.data["count"] == 1
    assert listed.data["results"][0]["id"] == evaluation_id

    detail = auth_client.get(f"/api/v1/evaluations/{evaluation_id}/")
    assert detail.status_code == 200
    assert detail.data["id"] == evaluation_id
    assert detail.data["status_display"] == "Completed"
    assert detail.data["results_url"].endswith(
        f"/api/v1/evaluations/{evaluation_id}/results/"
    )

    results = auth_client.get(f"/api/v1/evaluations/{evaluation_id}/results/")
    assert results.status_code == 200
    assert results.data["id"] == evaluation_id
    assert results.data["status"] == "completed"
    assert results.data["metrics"]["summary"]["column_count"] == 6
    assert results.data["metrics"]["tstr"]["status"] == "completed"
    assert results.data["metrics"]["limitations"]
    rendered = results.json()
    assert UNIQUE_SOURCE_VALUE not in json.dumps(rendered)
    assert "Alice" not in rendered
    assert "Kathmandu" not in rendered


def test_results_for_incomplete_evaluation_return_409(
    auth_client, create_dataset, user
):
    dataset = create_dataset(user, content=EVALUATION_CSV)
    synthetic = create_synthetic(dataset)

    for status_value in (
        EvaluationJob.Status.PENDING,
        EvaluationJob.Status.RUNNING,
        EvaluationJob.Status.FAILED,
    ):
        EvaluationJob.objects.all().delete()
        job = EvaluationJob.objects.create(
            owner=user,
            source_dataset=dataset,
            synthetic_dataset=synthetic,
            status=status_value,
            configuration={},
        )
        response = auth_client.get(f"/api/v1/evaluations/{job.id}/results/")
        assert response.status_code == 409
        assert response.data["code"] == "evaluation_not_completed"
        assert (
            auth_client.get(f"/api/v1/evaluations/{job.id}/").data["status"]
            == status_value
        )


def test_cross_user_evaluation_access_is_hidden(
    auth_client, other_auth_client, create_dataset, user
):
    dataset = create_dataset(user, content=EVALUATION_CSV)
    synthetic = create_synthetic(dataset)
    created = auth_client.post(
        _synthetic_evaluations_url(synthetic.id),
        {"random_seed": 42},
        format="json",
    )
    assert created.status_code == 201
    evaluation_id = created.data["id"]

    assert (
        other_auth_client.get(_synthetic_evaluations_url(synthetic.id)).status_code
        == 404
    )
    assert (
        other_auth_client.post(
            _synthetic_evaluations_url(synthetic.id),
            {"random_seed": 42},
            format="json",
        ).status_code
        == 404
    )
    listed = other_auth_client.get("/api/v1/evaluations/")
    assert listed.status_code == 200
    assert listed.data["count"] == 0
    assert (
        other_auth_client.get(f"/api/v1/evaluations/{evaluation_id}/").status_code
        == 404
    )
    assert (
        other_auth_client.get(
            f"/api/v1/evaluations/{evaluation_id}/results/"
        ).status_code
        == 404
    )


def test_admin_can_access_and_create_evaluations(
    admin_client, auth_client, create_dataset, user
):
    dataset = create_dataset(user, content=EVALUATION_CSV)
    synthetic = create_synthetic(dataset)

    created = admin_client.post(
        _synthetic_evaluations_url(synthetic.id),
        {"random_seed": 42},
        format="json",
    )
    assert created.status_code == 201
    assert created.data["owner_username"] == user.username
    evaluation_id = created.data["id"]

    assert admin_client.get("/api/v1/evaluations/").data["count"] == 1
    assert admin_client.get(f"/api/v1/evaluations/{evaluation_id}/").status_code == 200
    assert (
        admin_client.get(f"/api/v1/evaluations/{evaluation_id}/results/").status_code
        == 200
    )
    # The source owner is still the evaluation owner and can see the job.
    assert auth_client.get(f"/api/v1/evaluations/{evaluation_id}/").status_code == 200


def test_invalid_target_api_returns_400_without_creating_job(
    auth_client, create_dataset, user
):
    dataset = create_dataset(user, content=EVALUATION_CSV)
    synthetic = create_synthetic(dataset)
    url = _synthetic_evaluations_url(synthetic.id)

    response = auth_client.post(
        url,
        {"target_column": "does_not_exist"},
        format="json",
    )
    assert response.status_code == 400
    assert response.data["code"] == "evaluation_invalid_request"

    response = auth_client.post(
        url,
        {"task_type": "classification"},
        format="json",
    )
    assert response.status_code == 400
    assert response.data["code"] == "evaluation_invalid_request"

    assert not EvaluationJob.objects.exists()


@pytest.mark.parametrize(
    "payload",
    [
        {"task_type": "unsupported"},
        {"target_column": "age", "task_type": "regression", "random_seed": -1},
        {"random_seed": 2**32},
        {"target_column": 123},
    ],
)
def test_serializer_invalid_evaluation_requests_return_400(
    auth_client, create_dataset, user, payload
):
    dataset = create_dataset(user, content=EVALUATION_CSV)
    synthetic = create_synthetic(dataset)
    response = auth_client.post(
        _synthetic_evaluations_url(synthetic.id),
        payload,
        format="json",
    )
    assert response.status_code == 400
    assert not EvaluationJob.objects.exists()


def test_unvalidated_source_api_returns_409(auth_client, create_dataset, user):
    dataset = create_dataset(user, content=EVALUATION_CSV)
    dataset.status = dataset.Status.FAILED
    dataset.save(update_fields=["status"])
    synthetic = create_synthetic(dataset)

    response = auth_client.post(
        _synthetic_evaluations_url(synthetic.id),
        {"random_seed": 42},
        format="json",
    )
    assert response.status_code == 409
    assert response.data["code"] == "evaluation_conflict"
    assert not EvaluationJob.objects.exists()


def test_worker_failure_api_returns_safe_500(
    auth_client, create_dataset, user, monkeypatch
):
    _patch_successful_evaluation(monkeypatch, mode="evaluate_invalid_score")
    dataset = create_dataset(user, content=EVALUATION_CSV)
    synthetic = create_synthetic(dataset)

    response = auth_client.post(
        _synthetic_evaluations_url(synthetic.id),
        {"random_seed": 42},
        format="json",
    )
    assert response.status_code == 500
    assert response.data["code"] == "evaluation_failed"
    body = json.dumps(response.data)
    assert "customer_id" not in body
    assert "UNIQUE-SOURCE-VALUE" not in body
    assert "path" not in body.lower()
    job = EvaluationJob.objects.get()
    assert job.status == EvaluationJob.Status.FAILED


def test_error_mapping_to_api_status_codes(
    auth_client, create_dataset, user, monkeypatch
):
    dataset = create_dataset(user, content=EVALUATION_CSV)
    synthetic = create_synthetic(dataset)

    cases = [
        (EvaluationRequestError, 400, "evaluation_invalid_request"),
        (EvaluationConflictError, 409, "evaluation_conflict"),
        (EvaluationUnavailableError, 503, "evaluation_worker_unavailable"),
        (EvaluationTimeoutError, 504, "evaluation_timeout"),
        (EvaluationFailedError, 500, "evaluation_failed"),
    ]
    for exc_type, status_code, code in cases:
        def _raise(**kwargs):
            raise exc_type()

        monkeypatch.setattr("apps.evaluation.views.create_evaluation_job", _raise)
        response = auth_client.post(
            _synthetic_evaluations_url(synthetic.id),
            {"random_seed": 42},
            format="json",
        )
        assert response.status_code == status_code
        assert response.data["code"] == code


def test_unknown_evaluation_returns_404(auth_client):
    assert auth_client.get("/api/v1/evaluations/00000000-0000-0000-0000-000000000000/").status_code == 404
    assert (
        auth_client.get(
            "/api/v1/evaluations/00000000-0000-0000-0000-000000000000/results/"
        ).status_code
        == 404
    )


def test_schema_documents_evaluation_paths(api_client):
    response = api_client.get("/api/schema/", {"format": "json"})
    assert response.status_code == 200
    payload = json.loads(response.content)
    paths = payload["paths"]
    assert "/api/v1/synthetic/{synthetic_id}/evaluations/" in paths
    assert "/api/v1/evaluations/" in paths
    assert "/api/v1/evaluations/{id}/" in paths
    assert "/api/v1/evaluations/{id}/results/" in paths
    tags = {tag["name"] for tag in payload.get("tags", [])}
    assert "evaluation" in tags

    root = api_client.get("/api/v1/")
    assert "evaluations" in root.data


# ---------------------------------------------------------------------------
# Worker payload validation (core environment, no ML imports)
# ---------------------------------------------------------------------------


def _valid_worker_payload() -> dict:
    return {
        "source_path": "/tmp/source.csv",
        "synthetic_path": "/tmp/synthetic.csv",
        "columns": ["age", "city"],
        "schema": [
            {"name": "age", "inferred_type": "integer"},
            {"name": "city", "inferred_type": "categorical"},
        ],
        "configuration": {
            "target_column": None,
            "task_type": None,
            "random_seed": 42,
        },
        "limits": {
            "max_input_bytes": 1024,
            "max_rows": 100,
            "max_columns": 10,
            "tstr_max_rows": 50,
            "mia_max_rows": 50,
            "dcr_max_rows": 50,
            "dcr_near_duplicate_threshold": 0.05,
        },
    }


def test_worker_payload_validation_accepts_valid_payload():
    normalized = _validate_payload(_valid_worker_payload())
    assert normalized["columns"] == ["age", "city"]
    assert normalized["configuration"]["random_seed"] == 42


@pytest.mark.parametrize(
    "mutate",
    [
        lambda p: p.pop("synthetic_path"),
        lambda p: p.__setitem__("extra", True),
        lambda p: p.__setitem__("columns", []),
        lambda p: p.__setitem__("columns", ["age", "age"]),
        lambda p: p.__setitem__(
            "schema",
            [
                {"name": "city", "inferred_type": "categorical"},
                {"name": "age", "inferred_type": "integer"},
            ],
        ),
        lambda p: p["schema"][0].__setitem__("inferred_type", "raw"),
        lambda p: p["configuration"].__setitem__("unknown", 1),
        lambda p: p["configuration"].__setitem__("target_column", "missing"),
        lambda p: p["configuration"].__setitem__("task_type", "classification"),
        lambda p: p["configuration"].update(
            {"target_column": "city", "task_type": "regression"}
        ),
        lambda p: p["configuration"].__setitem__("random_seed", True),
        lambda p: p["configuration"].__setitem__("random_seed", -1),
        lambda p: p["configuration"].__setitem__("random_seed", 2**32),
        lambda p: p["limits"].__setitem__("tstr_max_rows", 101),
        lambda p: p["limits"].__setitem__("dcr_near_duplicate_threshold", 0.0),
        lambda p: p["limits"].__setitem__("max_columns", 1),
    ],
)
def test_worker_payload_validation_rejects_invalid_requests(mutate):
    payload = copy.deepcopy(_valid_worker_payload())
    mutate(payload)
    with pytest.raises(WorkerError):
        _validate_payload(payload)


def test_worker_payload_validation_rejects_target_regression_type():
    payload = _valid_worker_payload()
    payload["configuration"] = {
        "target_column": "city",
        "task_type": "regression",
        "random_seed": 42,
    }
    with pytest.raises(WorkerError):
        _validate_payload(payload)


def test_worker_evaluate_rejects_missing_or_identical_paths(tmp_path):
    source = tmp_path / "source.csv"
    source.write_text("age\n1\n2\n", encoding="utf-8")

    payload = _valid_worker_payload()
    payload["columns"] = ["age"]
    payload["schema"] = [{"name": "age", "inferred_type": "integer"}]
    payload["source_path"] = str(source)
    payload["synthetic_path"] = str(source)
    with pytest.raises(WorkerError):
        evaluate(payload)

    payload["synthetic_path"] = str(tmp_path / "missing.csv")
    with pytest.raises(WorkerError):
        evaluate(payload)


@pytest.mark.parametrize(
    ("content", "max_input_bytes", "expected_code"),
    [
        (b"", 1024, "invalid_input"),
        (b"age\n", 1024, "invalid_input"),
        (b"wrong_column\n1\n2\n", 1024, "schema_mismatch"),
        (b"age\n1\n2\n", 3, "input_too_large"),
        (b"age\n\xff\xfe\n", 1024, "invalid_input"),
    ],
)
def test_worker_evaluate_rejects_empty_or_malformed_csv(
    tmp_path, content, max_input_bytes, expected_code
):
    source = tmp_path / "source.csv"
    synthetic = tmp_path / "synthetic.csv"
    source.write_text("age\n1\n2\n", encoding="utf-8")
    synthetic.write_bytes(content)

    payload = _valid_worker_payload()
    payload["columns"] = ["age"]
    payload["schema"] = [{"name": "age", "inferred_type": "integer"}]
    payload["source_path"] = str(source)
    payload["synthetic_path"] = str(synthetic)
    payload["limits"]["max_input_bytes"] = max_input_bytes
    with pytest.raises(WorkerError) as exc_info:
        evaluate(payload)
    assert exc_info.value.code == expected_code


# ---------------------------------------------------------------------------
# Real worker smoke tests
# ---------------------------------------------------------------------------


def _require_real_worker():
    if not REAL_WORKER_PYTHON.is_file():
        pytest.skip("ML worker environment is not installed")


def _real_worker_client() -> MLWorkerClient:
    return MLWorkerClient(
        worker_python=REAL_WORKER_PYTHON,
        timeout=120,
    )


def test_real_worker_statistical_utility_tstr_mia_dcr_identical(
    create_dataset, user
):
    _require_real_worker()
    dataset = create_dataset(user, content=EVALUATION_CSV, name="Real eval source")
    synthetic = create_synthetic(
        dataset,
        content=EVALUATION_CSV,
        name="Identical synthetic",
        row_count=8,
    )

    job = run_evaluation(
        synthetic,
        client=_real_worker_client(),
        target_column="churn",
        random_seed=42,
    )

    assert job.status == EvaluationJob.Status.COMPLETED
    metrics = job.metrics
    assert metrics["statistical_utility"]["score"] == 1.0
    assert metrics["statistical_utility"]["mean_missing_rate_difference"] == 0.0
    by_column = {
        entry["column"]: entry
        for entry in metrics["statistical_utility"]["columns"]
    }
    assert by_column["age"]["column_type"] == "numeric"
    assert by_column["age"]["numeric"]["mean_difference"] == 0.0
    assert by_column["age"]["numeric"]["similarity"] == 1.0
    assert by_column["city"]["column_type"] == "categorical"
    assert by_column["city"]["categorical"]["total_variation_distance"] == 0.0
    assert by_column["city"]["categorical"]["category_coverage"] == 1.0

    tstr = metrics["tstr"]
    assert tstr["status"] == "completed"
    assert tstr["task_type"] == "classification"
    assert tstr["metrics"]["class_count"] == 2
    assert 0.0 <= tstr["metrics"]["accuracy"] <= 1.0
    assert 0.0 <= tstr["metrics"]["balanced_accuracy"] <= 1.0
    assert 0.0 <= tstr["metrics"]["macro_f1"] <= 1.0

    mia = metrics["mia"]
    assert mia["status"] == "completed"
    assert mia["member_rows"] == 8
    assert mia["non_member_rows"] == 8
    assert 0.0 <= mia["attack_auc"] <= 1.0
    assert 0.0 <= mia["attack_accuracy"] <= 1.0
    assert 0.0 <= mia["balanced_accuracy"] <= 1.0

    dcr = metrics["dcr"]
    assert dcr["status"] == "completed"
    assert dcr["source_reference_rows"] == 8
    assert dcr["synthetic_query_rows"] == 8
    assert dcr["exact_match_count"] == 8
    assert dcr["exact_match_rate"] == 1.0
    assert dcr["near_duplicate_count"] == 8
    assert dcr["near_duplicate_rate"] == 1.0
    assert dcr["mean_distance"] == 0.0
    assert dcr["median_distance"] == 0.0

    engine = job.metadata["engine"]
    assert engine["sklearn_version"]
    assert engine["pandas_version"]
    assert engine["numpy_version"]
    assert engine["python_version"].startswith("3.12")
    assert job.metadata["warnings"] == []
    serialized_metrics = json.dumps(job.metrics)
    assert "Kathmandu" not in serialized_metrics
    assert "Alice" not in serialized_metrics


def test_real_worker_regression_tstr(create_dataset, user):
    _require_real_worker()
    dataset = create_dataset(user, content=EVALUATION_CSV, name="Regression source")
    synthetic = create_synthetic(dataset, content=EVALUATION_CSV_SYNTHETIC)

    job = run_evaluation(
        synthetic,
        client=_real_worker_client(),
        target_column="age",
        task_type="regression",
        random_seed=17,
    )

    assert job.status == EvaluationJob.Status.COMPLETED
    tstr = job.metrics["tstr"]
    assert tstr["status"] == "completed"
    assert tstr["task_type"] == "regression"
    assert tstr["metrics"]["mae"] >= 0.0
    assert tstr["metrics"]["rmse"] >= 0.0
    assert tstr["metrics"]["r2"] is not None
    assert math.isfinite(tstr["metrics"]["r2"])
    assert job.metrics["mia"]["status"] == "completed"
    assert job.metrics["dcr"]["status"] == "completed"


def test_real_worker_handles_missing_and_all_null_columns(create_dataset, user):
    _require_real_worker()
    content = (
        b"id,age,city,notes\n"
        b"1,30,Kathmandu,\n"
        b"2,,Pokhara,\n"
        b"3,41,,\n"
        b"4,36,Bhaktapur,\n"
        b"5,29,Kathmandu,\n"
        b"6,38,Pokhara,\n"
    )
    dataset = create_dataset(user, content=content, name="Missing values source")
    synthetic = create_synthetic(
        dataset,
        content=content.replace(b"Kathmandu", b"Lalitpur"),
        name="Missing values synthetic",
        row_count=6,
    )

    job = run_evaluation(
        synthetic,
        client=_real_worker_client(),
        random_seed=99,
    )

    assert job.status == EvaluationJob.Status.COMPLETED
    by_column = {
        entry["column"]: entry
        for entry in job.metrics["statistical_utility"]["columns"]
    }
    assert by_column["notes"]["column_type"] == "categorical"
    assert by_column["notes"]["missing_rate_source"] == 1.0
    assert by_column["notes"]["missing_rate_synthetic"] == 1.0
    assert by_column["age"]["column_type"] == "numeric"
    assert by_column["age"]["missing_rate_source"] > 0.0
    assert job.metrics["tstr"]["status"] == "not_configured"
    assert job.metrics["mia"]["status"] in {"completed", "unavailable"}
    assert job.metrics["dcr"]["status"] in {"completed", "unavailable"}

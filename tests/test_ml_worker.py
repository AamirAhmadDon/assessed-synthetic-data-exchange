"""Tests for the isolated ML/NLP worker protocol and subprocess client."""

from __future__ import annotations

import sys
import tempfile
import time
from pathlib import Path

import pytest

from apps.ml_worker import (
    MLWorkerClient,
    MLWorkerCommandError,
    MLWorkerFailed,
    MLWorkerProtocolError,
    MLWorkerTimeout,
    MLWorkerUnavailable,
)
from workers.ml.generation import _validate_config
from workers.ml.protocol import WorkerError

PROJECT_ROOT = Path(__file__).resolve().parent.parent
REAL_WORKER_PYTHON = PROJECT_ROOT / ".venv-ml" / "Scripts" / "python.exe"


def fake_client(**overrides) -> MLWorkerClient:
    options = {
        "worker_python": sys.executable,
        "worker_module": "tests.fake_ml_worker",
        "timeout": 10,
    }
    options.update(overrides)
    return MLWorkerClient(**options)


def test_successful_round_trip_returns_result_and_metadata():
    response = fake_client().run(
        "capabilities",
        {"mode": "echo", "value": "hello"},
        request_id="req-123",
    )

    assert response.command == "capabilities"
    assert response.request_id == "req-123"
    assert response.result["command"] == "capabilities"
    assert response.result["payload"]["value"] == "hello"
    assert response.result["protocol_version"] == 1
    assert response.meta == {"fake": True}


def test_missing_worker_python_raises_unavailable(tmp_path):
    client = fake_client(worker_python=tmp_path / "missing-python.exe")

    with pytest.raises(MLWorkerUnavailable) as exc_info:
        client.capabilities()

    assert exc_info.value.code == "ml_worker_unavailable"
    assert "missing-python.exe" in exc_info.value.details["worker_python"]


def test_configured_worker_python_setting_is_used(settings, tmp_path):
    settings.ASDE_ML_WORKER_PYTHON = tmp_path / "missing-python.exe"

    with pytest.raises(MLWorkerUnavailable):
        MLWorkerClient().capabilities()


def test_timeout_raises_structured_error_and_cleans_temp_files(monkeypatch, tmp_path):
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    started = time.perf_counter()

    with pytest.raises(MLWorkerTimeout) as exc_info:
        fake_client(timeout=0.5).run(
            "capabilities",
            {"mode": "sleep", "seconds": 5},
            request_id="slow-request",
        )

    elapsed = time.perf_counter() - started
    assert elapsed < 4
    assert exc_info.value.code == "ml_worker_timeout"
    assert exc_info.value.details["request_id"] == "slow-request"
    assert not list(tmp_path.glob("asde-ml-*"))


def test_nonzero_exit_raises_failed_without_leaking_payload():
    secret = "ALICE-SENSITIVE-VALUE"
    with pytest.raises(MLWorkerFailed) as exc_info:
        fake_client().run(
            "capabilities",
            {"mode": "exit", "code": 7, "value": secret},
            request_id="exit-request",
        )

    assert exc_info.value.code == "ml_worker_failed"
    assert exc_info.value.details["returncode"] == 7
    assert secret not in str(exc_info.value)
    assert secret not in repr(exc_info.value.details)


def test_worker_error_envelope_raises_command_error():
    with pytest.raises(MLWorkerCommandError) as exc_info:
        fake_client().run(
            "generate",
            {"mode": "error", "code": "not_implemented", "message": "Not yet available."},
        )

    assert exc_info.value.code == "ml_worker_command_error"
    assert exc_info.value.worker_code == "not_implemented"
    assert "Not yet available." in exc_info.value.message


@pytest.mark.parametrize(
    "mode",
    ["malformed_json", "no_response", "bad_protocol_version", "command_mismatch"],
)
def test_invalid_worker_responses_raise_protocol_error(mode):
    with pytest.raises(MLWorkerProtocolError) as exc_info:
        fake_client().run("capabilities", {"mode": mode})

    assert exc_info.value.code == "ml_worker_protocol_error"


def test_oversized_response_is_rejected():
    with pytest.raises(MLWorkerProtocolError) as exc_info:
        fake_client(max_response_bytes=64).run(
            "capabilities",
            {"mode": "oversized_response"},
        )

    assert "size limit" in exc_info.value.message


def test_request_size_limit_and_json_validation_happen_before_worker_start():
    client = fake_client(max_request_bytes=16)
    with pytest.raises(MLWorkerProtocolError) as exc_info:
        client.run("capabilities", {"data": "x" * 100})
    assert "size limit" in exc_info.value.message

    with pytest.raises(MLWorkerProtocolError) as exc_info:
        fake_client().run("capabilities", {"bad": {1, 2, 3}})
    assert "JSON-serializable" in exc_info.value.message


def test_worker_receives_minimal_environment_and_paths_not_payload(monkeypatch):
    monkeypatch.setenv("DJANGO_SECRET_KEY", "super-secret-django-key")
    monkeypatch.setenv("POSTGRES_PASSWORD", "super-secret-db-password")
    secret_payload = "PII-VALUE-SHOULD-NOT-APPEAR-IN-ARGV"

    response = fake_client().run(
        "capabilities",
        {"mode": "inspect_env", "value": secret_payload},
    )

    env = response.result["env"]
    assert "DJANGO_SECRET_KEY" not in env
    assert "POSTGRES_PASSWORD" not in env
    assert env["PYTHONUTF8"] == "1"
    assert env["PYTHONNOUSERSITE"] == "1"
    assert env["PYTHONDONTWRITEBYTECODE"] == "1"
    argv = response.result["argv"]
    assert all(secret_payload not in arg for arg in argv)
    assert argv[0].endswith("fake_ml_worker.py")
    assert "--request" in argv and "--response" in argv
    assert argv[argv.index("--request") + 1].endswith("request.json")


def test_real_worker_capabilities_when_ml_environment_is_present():
    if not REAL_WORKER_PYTHON.is_file():
        pytest.skip("ML worker environment is not installed")

    client = MLWorkerClient(
        worker_python=REAL_WORKER_PYTHON,
        timeout=30,
    )
    response = client.capabilities()

    packages = response.result["packages"]
    assert response.result["python_version"].startswith("3.12")
    assert response.result["commands"] == ["capabilities", "evaluate", "generate", "pii"]
    assert packages["sdv"] == "2.2.0"
    assert packages["ctgan"] == "0.13.0"
    assert packages["presidio-analyzer"] == "2.2.366"
    assert packages["spacy"] == "3.8.21"
    assert packages["phonenumbers"] == "9.0.45"
    assert response.meta["worker_version"]
    assert response.meta["protocol_version"] == 1
    assert response.meta["duration_ms"] >= 0


def test_worker_generation_config_enforces_payload_limits():
    limits = {
        "max_epochs": 10,
        "min_batch_size": 10,
        "max_batch_size": 100,
    }
    assert _validate_config(
        "ctgan",
        {"epochs": 10, "batch_size": 100},
        **limits,
    ) == {"epochs": 10, "batch_size": 100}

    for config in (
        {"epochs": 11},
        {"epochs": 0},
        {"batch_size": 9},
        {"batch_size": 110},
        {"batch_size": 15},
        {"unknown": 1},
    ):
        with pytest.raises(WorkerError):
            _validate_config("ctgan", config, **limits)

    with pytest.raises(WorkerError):
        _validate_config("gaussian_copula", {"epochs": 1}, **limits)
    assert _validate_config("gaussian_copula", {}, **limits) == {}

"""Subprocess client for the isolated Python 3.12 ML/NLP worker.

Communication uses a server-created temporary directory containing a JSON
request file and a JSON response file. Command-line arguments contain only
those temporary paths, so sensitive tabular values never appear in process
arguments. The worker receives a minimal whitelisted environment, excluding
Django secrets and database credentials.
"""

from __future__ import annotations

import json
import logging
import os
import subprocess
import tempfile
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from django.conf import settings

from apps.ml_worker.exceptions import (
    MLWorkerCommandError,
    MLWorkerFailed,
    MLWorkerProtocolError,
    MLWorkerTimeout,
    MLWorkerUnavailable,
)
from workers.ml import PROTOCOL_VERSION

logger = logging.getLogger(__name__)

_ENV_WHITELIST = (
    "SYSTEMROOT",
    "WINDIR",
    "COMSPEC",
    "PATHEXT",
    "TEMP",
    "TMP",
    "TMPDIR",
    "USERPROFILE",
    "HOMEDRIVE",
    "HOMEPATH",
    "LOCALAPPDATA",
    "APPDATA",
    "PROGRAMDATA",
    "PROGRAMFILES",
    "PROGRAMFILES(X86)",
    "COMMONPROGRAMFILES",
    "NUMBER_OF_PROCESSORS",
    "PROCESSOR_ARCHITECTURE",
    "OS",
)


@dataclass(frozen=True)
class MLWorkerResponse:
    """Validated successful response envelope from the worker."""

    command: str
    result: dict[str, Any]
    meta: dict[str, Any]
    request_id: str | None = None


def _worker_environment() -> dict[str, str]:
    """Build a minimal environment that excludes application secrets."""
    env = {
        key: value
        for key, value in os.environ.items()
        if key in _ENV_WHITELIST and value
    }
    env.update(
        {
            "PYTHONUTF8": "1",
            "PYTHONIOENCODING": "utf-8",
            "PYTHONNOUSERSITE": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
        }
    )
    return env


class MLWorkerClient:
    """Run structured commands in the isolated ML/NLP worker process."""

    def __init__(
        self,
        *,
        worker_python: str | Path | None = None,
        worker_module: str = "workers.ml",
        timeout: float | None = None,
        project_root: str | Path | None = None,
        max_request_bytes: int | None = None,
        max_response_bytes: int | None = None,
    ) -> None:
        self._worker_python = (
            Path(worker_python)
            if worker_python is not None
            else None
        )
        self.worker_module = worker_module
        self._timeout = timeout
        self._project_root = Path(project_root) if project_root is not None else None
        self._max_request_bytes = max_request_bytes
        self._max_response_bytes = max_response_bytes

    @property
    def worker_python(self) -> Path:
        if self._worker_python is not None:
            return self._worker_python
        return Path(settings.ASDE_ML_WORKER_PYTHON)

    @property
    def timeout(self) -> float:
        return float(
            self._timeout
            if self._timeout is not None
            else settings.ASDE_ML_WORKER_TIMEOUT_SECONDS
        )

    @property
    def project_root(self) -> Path:
        return self._project_root or Path(settings.BASE_DIR)

    @property
    def max_request_bytes(self) -> int:
        return int(
            self._max_request_bytes
            if self._max_request_bytes is not None
            else settings.ASDE_ML_WORKER_MAX_REQUEST_BYTES
        )

    @property
    def max_response_bytes(self) -> int:
        return int(
            self._max_response_bytes
            if self._max_response_bytes is not None
            else settings.ASDE_ML_WORKER_MAX_RESPONSE_BYTES
        )

    def run(
        self,
        command: str,
        payload: dict[str, Any] | None = None,
        *,
        timeout: float | None = None,
        request_id: str | None = None,
    ) -> MLWorkerResponse:
        """Execute one worker command and validate its response envelope."""
        if not isinstance(command, str) or not command.strip():
            raise MLWorkerProtocolError("Worker command must be a non-empty string.")
        if payload is not None and not isinstance(payload, dict):
            raise MLWorkerProtocolError("Worker payload must be a JSON object.")

        command = command.strip()
        payload = payload or {}
        request_id = request_id or uuid.uuid4().hex
        effective_timeout = float(timeout if timeout is not None else self.timeout)
        if effective_timeout <= 0:
            raise MLWorkerProtocolError("Worker timeout must be greater than zero.")

        envelope = {
            "protocol_version": PROTOCOL_VERSION,
            "request_id": request_id,
            "command": command,
            "payload": payload,
        }
        try:
            request_text = json.dumps(
                envelope,
                ensure_ascii=False,
                allow_nan=False,
                separators=(",", ":"),
            )
        except (TypeError, ValueError) as exc:
            raise MLWorkerProtocolError(
                "Worker request payload must be JSON-serializable."
            ) from exc

        request_bytes = request_text.encode("utf-8")
        if len(request_bytes) > self.max_request_bytes:
            raise MLWorkerProtocolError(
                "Worker request exceeds the configured size limit."
            )

        worker_python = self.worker_python
        if not worker_python.is_file():
            raise MLWorkerUnavailable(
                "ML/NLP worker environment is not available.",
                details={"worker_python": str(worker_python)},
            )

        with tempfile.TemporaryDirectory(prefix="asde-ml-") as temp_dir:
            temp_path = Path(temp_dir)
            request_path = temp_path / "request.json"
            response_path = temp_path / "response.json"
            request_path.write_bytes(request_bytes)

            argv = [
                str(worker_python),
                "-m",
                self.worker_module,
                "--request",
                str(request_path),
                "--response",
                str(response_path),
            ]
            started = time.perf_counter()
            try:
                completed = subprocess.run(
                    argv,
                    cwd=str(self.project_root),
                    env=_worker_environment(),
                    capture_output=True,
                    text=False,
                    timeout=effective_timeout,
                    check=False,
                    shell=False,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            except subprocess.TimeoutExpired as exc:
                logger.warning(
                    "ML worker timed out after %.2fs (command=%s, request_id=%s).",
                    effective_timeout,
                    command,
                    request_id,
                )
                raise MLWorkerTimeout(
                    "ML/NLP worker timed out.",
                    details={
                        "request_id": request_id,
                        "timeout_seconds": effective_timeout,
                        "duration_ms": round(
                            (time.perf_counter() - started) * 1000, 2
                        ),
                    },
                ) from exc
            except OSError as exc:
                logger.error(
                    "ML worker could not be started (command=%s, request_id=%s, error=%s).",
                    command,
                    request_id,
                    exc.__class__.__name__,
                )
                raise MLWorkerUnavailable(
                    "ML/NLP worker environment could not be started.",
                    details={"worker_python": str(worker_python)},
                ) from exc

            if completed.returncode != 0:
                logger.error(
                    "ML worker exited with code %s (command=%s, request_id=%s, stderr_bytes=%s).",
                    completed.returncode,
                    command,
                    request_id,
                    len(completed.stderr or b""),
                )
                raise MLWorkerFailed(
                    "ML/NLP worker process failed.",
                    details={
                        "request_id": request_id,
                        "returncode": completed.returncode,
                    },
                )

            if not response_path.is_file():
                raise MLWorkerProtocolError(
                    "ML/NLP worker did not return a response.",
                    details={"request_id": request_id},
                )
            response_size = response_path.stat().st_size
            if response_size > self.max_response_bytes:
                raise MLWorkerProtocolError(
                    "ML/NLP worker response exceeds the configured size limit.",
                    details={
                        "request_id": request_id,
                        "response_bytes": response_size,
                    },
                )
            try:
                response = json.loads(response_path.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise MLWorkerProtocolError(
                    "ML/NLP worker returned an invalid response.",
                    details={"request_id": request_id},
                ) from exc

        return self._validate_response(
            response,
            command=command,
            request_id=request_id,
        )

    def _validate_response(
        self,
        response: Any,
        *,
        command: str,
        request_id: str,
    ) -> MLWorkerResponse:
        if not isinstance(response, dict):
            raise MLWorkerProtocolError(
                "ML/NLP worker response must be a JSON object.",
                details={"request_id": request_id},
            )
        if response.get("protocol_version") != PROTOCOL_VERSION:
            raise MLWorkerProtocolError(
                "ML/NLP worker response uses an unsupported protocol version.",
                details={"request_id": request_id},
            )
        response_command = response.get("command")
        if response_command is not None and response_command != command:
            raise MLWorkerProtocolError(
                "ML/NLP worker response command does not match the request.",
                details={"request_id": request_id},
            )
        response_request_id = response.get("request_id")
        if response_request_id is not None and response_request_id != request_id:
            raise MLWorkerProtocolError(
                "ML/NLP worker response request_id does not match the request.",
                details={"request_id": request_id},
            )

        ok = response.get("ok")
        if ok is True:
            result = response.get("result")
            meta = response.get("meta", {})
            if not isinstance(result, dict) or not isinstance(meta, dict):
                raise MLWorkerProtocolError(
                    "ML/NLP worker success response is malformed.",
                    details={"request_id": request_id},
                )
            return MLWorkerResponse(
                command=command,
                result=result,
                meta=meta,
                request_id=response_request_id,
            )
        if ok is False:
            error = response.get("error")
            if not isinstance(error, dict):
                raise MLWorkerProtocolError(
                    "ML/NLP worker error response is malformed.",
                    details={"request_id": request_id},
                )
            worker_code = error.get("code")
            message = error.get("message")
            if not isinstance(worker_code, str) or not isinstance(message, str):
                raise MLWorkerProtocolError(
                    "ML/NLP worker error response is malformed.",
                    details={"request_id": request_id},
                )
            raise MLWorkerCommandError(
                message or "Worker command failed.",
                worker_code=worker_code,
                details={"request_id": request_id},
            )
        raise MLWorkerProtocolError(
            "ML/NLP worker response is missing a boolean ok field.",
            details={"request_id": request_id},
        )

    def capabilities(self, *, timeout: float | None = None) -> MLWorkerResponse:
        """Return installed worker packages and versions."""
        return self.run("capabilities", {}, timeout=timeout)

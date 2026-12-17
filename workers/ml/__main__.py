"""Command-line entry point for the ML/NLP subprocess worker.

The Django core communicates through server-controlled JSON request/response
files to keep potentially sensitive values out of command-line arguments,
stdout and logs. Only the standard library is imported eagerly so the worker
can always return a structured error envelope even if optional packages fail.
"""

from __future__ import annotations

import argparse
import json
import platform
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from workers.ml import PROTOCOL_VERSION, WORKER_VERSION
from workers.ml.capabilities import collect_capabilities
from workers.ml.protocol import (
    WorkerError,
    WorkerRequest,
    error_response,
    success_response,
)


def _generate(payload: dict[str, Any]) -> dict[str, Any]:
    # Import lazily so capabilities and error handling stay fast even when the
    # SDV stack is missing or broken.
    from workers.ml.generation import generate

    return generate(payload)


def _analyze_pii(payload: dict[str, Any]) -> dict[str, Any]:
    # Import lazily so capabilities and error handling stay fast even when the
    # Presidio/spaCy stack is missing or broken.
    from workers.ml.pii import analyze_pii

    return analyze_pii(payload)


def _evaluate(payload: dict[str, Any]) -> dict[str, Any]:
    # Import lazily so capabilities and error handling stay fast even when the
    # scikit-learn stack is missing or broken.
    from workers.ml.evaluation import evaluate

    return evaluate(payload)


_COMMANDS = {
    "capabilities": lambda payload: collect_capabilities(),
    "evaluate": _evaluate,
    "generate": _generate,
    "pii": _analyze_pii,
}


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _meta(started_at: str, started_perf: float) -> dict[str, Any]:
    return {
        "worker_version": WORKER_VERSION,
        "protocol_version": PROTOCOL_VERSION,
        "python_version": platform.python_version(),
        "duration_ms": round((time.perf_counter() - started_perf) * 1000, 2),
        "started_at": started_at,
    }


def _parse_request(raw: Any) -> WorkerRequest:
    if not isinstance(raw, dict):
        raise WorkerError("invalid_request", "Request body must be a JSON object.")
    protocol_version = raw.get("protocol_version")
    if protocol_version != PROTOCOL_VERSION:
        raise WorkerError(
            "unsupported_protocol_version",
            f"Unsupported protocol_version: {protocol_version!r}.",
        )
    command = raw.get("command")
    if not isinstance(command, str) or not command.strip():
        raise WorkerError("invalid_request", "Request command must be a non-empty string.")
    payload = raw.get("payload", {})
    if not isinstance(payload, dict):
        raise WorkerError("invalid_request", "Request payload must be a JSON object.")
    request_id = raw.get("request_id")
    if request_id is not None and not isinstance(request_id, str):
        raise WorkerError("invalid_request", "Request request_id must be a string or null.")
    return WorkerRequest(
        command=command.strip(),
        payload=payload,
        request_id=request_id,
        protocol_version=protocol_version,
    )


def handle_request(raw: Any, started_at: str, started_perf: float) -> dict[str, Any]:
    """Dispatch a raw request object and always return a response envelope."""
    command: str | None = None
    request_id: str | None = None
    try:
        if isinstance(raw, dict):
            if isinstance(raw.get("command"), str):
                command = raw["command"]
            if isinstance(raw.get("request_id"), str):
                request_id = raw["request_id"]
        request = _parse_request(raw)
        command = request.command
        request_id = request.request_id
        handler = _COMMANDS.get(request.command)
        if handler is None:
            raise WorkerError(
                "unsupported_command",
                f"Unsupported worker command: {request.command!r}.",
            )
        result = handler(request.payload)
        if not isinstance(result, dict):
            raise WorkerError(
                "invalid_worker_result",
                "Worker command returned a non-object result.",
            )
        return success_response(
            command=request.command,
            request_id=request.request_id,
            result=result,
            meta=_meta(started_at, started_perf),
        )
    except WorkerError as exc:
        return error_response(
            command=command,
            request_id=request_id,
            code=exc.code,
            message=exc.message,
            meta=_meta(started_at, started_perf),
        )
    except Exception as exc:  # pragma: no cover - defensive crash guard
        return error_response(
            command=command,
            request_id=request_id,
            code="worker_internal_error",
            message=f"Worker failed while handling the request ({exc.__class__.__name__}).",
            meta=_meta(started_at, started_perf),
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ASDE ML/NLP JSON worker")
    parser.add_argument("--request", required=True, help="Path to the request JSON file")
    parser.add_argument("--response", required=True, help="Path to the response JSON file")
    args = parser.parse_args(argv)

    started_at = _utc_now()
    started_perf = time.perf_counter()
    response_path = Path(args.response)

    try:
        raw = json.loads(Path(args.request).read_text(encoding="utf-8"))
    except Exception as exc:
        payload = error_response(
            command=None,
            request_id=None,
            code="invalid_request_file",
            message=f"Could not read request JSON ({exc.__class__.__name__}).",
            meta=_meta(started_at, started_perf),
        )
    else:
        payload = handle_request(raw, started_at, started_perf)

    try:
        response_path.write_text(
            json.dumps(payload, ensure_ascii=False, allow_nan=False),
            encoding="utf-8",
        )
    except Exception:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

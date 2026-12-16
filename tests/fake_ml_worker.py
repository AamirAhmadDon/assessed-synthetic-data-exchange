"""Test double implementing the ML worker JSON file protocol."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

from workers.ml import PROTOCOL_VERSION


def _write(path: Path, payload: dict) -> None:
    path.write_text(json.dumps(payload), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--request", required=True)
    parser.add_argument("--response", required=True)
    args = parser.parse_args()

    request = json.loads(Path(args.request).read_text(encoding="utf-8"))
    response_path = Path(args.response)
    command = request.get("command")
    request_id = request.get("request_id")
    payload = request.get("payload") or {}
    mode = payload.get("mode")

    if mode == "sleep":
        time.sleep(float(payload.get("seconds", 5)))
        _write(
            response_path,
            {
                "protocol_version": PROTOCOL_VERSION,
                "request_id": request_id,
                "ok": True,
                "command": command,
                "result": {"slept": True},
                "meta": {},
            },
        )
        return 0
    if mode == "exit":
        print("fake worker crash", file=sys.stderr)
        return int(payload.get("code", 3))
    if mode == "no_response":
        return 0
    if mode == "malformed_json":
        response_path.write_text("{not valid json", encoding="utf-8")
        return 0
    if mode == "error":
        _write(
            response_path,
            {
                "protocol_version": PROTOCOL_VERSION,
                "request_id": request_id,
                "ok": False,
                "command": command,
                "error": {
                    "code": payload.get("code", "fake_error"),
                    "message": payload.get("message", "Fake worker error."),
                },
                "meta": {},
            },
        )
        return 0
    if mode == "bad_protocol_version":
        _write(
            response_path,
            {
                "protocol_version": 999,
                "request_id": request_id,
                "ok": True,
                "command": command,
                "result": {},
                "meta": {},
            },
        )
        return 0
    if mode == "command_mismatch":
        _write(
            response_path,
            {
                "protocol_version": PROTOCOL_VERSION,
                "request_id": request_id,
                "ok": True,
                "command": "some_other_command",
                "result": {},
                "meta": {},
            },
        )
        return 0
    if mode == "oversized_response":
        _write(
            response_path,
            {
                "protocol_version": PROTOCOL_VERSION,
                "request_id": request_id,
                "ok": True,
                "command": command,
                "result": {"padding": "x" * int(payload.get("size", 2048))},
                "meta": {},
            },
        )
        return 0

    result = {
        "command": command,
        "payload": payload,
        "protocol_version": request.get("protocol_version"),
    }
    if mode == "inspect_env":
        result["argv"] = sys.argv
        result["env"] = dict(os.environ)
        result["env_keys"] = sorted(os.environ)
    _write(
        response_path,
        {
            "protocol_version": PROTOCOL_VERSION,
            "request_id": request_id,
            "ok": True,
            "command": command,
            "result": result,
            "meta": {"fake": True},
        },
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

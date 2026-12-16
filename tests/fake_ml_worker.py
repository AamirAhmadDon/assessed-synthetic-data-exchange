"""Test double implementing the ML worker JSON file protocol."""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
from pathlib import Path

from workers.ml import PROTOCOL_VERSION


def _write(path: Path, payload: dict) -> None:
    path.write_text(json.dumps(payload), encoding="utf-8")


def _generate_input_info(input_path: Path) -> tuple[list[str], int]:
    with input_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle, delimiter=",", strict=True)
        header = next(reader)
        rows = sum(1 for _ in reader)
    return header, rows


def _write_generated_rows(
    output_path: Path,
    header: list[str],
    rows: int,
    *,
    extra_column: bool = False,
) -> None:
    output_header = header + (["unexpected_extra_column"] if extra_column else [])
    with output_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(output_header)
        for index in range(rows):
            writer.writerow([f"fake-{column}-{index}" for column in output_header])


def _handle_generate(payload: dict, response_path: Path, command: str, request_id) -> int:
    input_path = Path(payload["input_path"])
    output_path = Path(payload["output_path"])
    header, source_rows = _generate_input_info(input_path)
    row_count = int(payload["row_count"])
    mode = payload.get("mode")
    training_limit = int(payload.get("training_row_limit", source_rows))
    training_rows = min(source_rows, training_limit)

    if mode == "generate_missing_output":
        pass
    elif mode == "generate_tamper_input":
        with input_path.open("ab") as handle:
            handle.write(b"tampered\n")
        _write_generated_rows(output_path, header, row_count)
    elif mode == "generate_wrong_columns":
        _write_generated_rows(output_path, header, row_count, extra_column=True)
    elif mode == "generate_wrong_rows":
        _write_generated_rows(output_path, header, row_count + 1)
    elif mode == "generate_nul":
        output_path.write_text(",".join(header) + "\n\x00\n", encoding="utf-8")
    elif mode == "generate_invalid_encoding":
        output_path.write_bytes(b"\xff\xfeinvalid")
    elif mode == "generate_oversized_output":
        output_path.write_bytes(b"x" * int(payload.get("size", 100_000)))
    elif mode == "generate_partial_then_timeout":
        _write_generated_rows(output_path, header, max(1, row_count // 2))
        time.sleep(float(payload.get("seconds", 5)))
    else:
        _write_generated_rows(output_path, header, row_count)

    result = {
        "model_type": payload.get("model_type"),
        "random_seed": payload.get("random_seed"),
        "row_count": row_count,
        "column_count": len(header),
        "columns": header,
        "column_sdtypes": {column: "categorical" for column in header},
        "source_row_count": source_rows,
        "training_row_count": training_rows,
        "warnings": ["training_rows_capped"] if source_rows > training_limit else [],
        "engine": {
            "sdv_version": "2.2.0",
            "ctgan_version": "0.13.0",
            "pandas_version": "2.3.3",
            "python_version": "3.12.0",
        },
    }
    if mode == "generate_result_mismatch":
        result["row_count"] = row_count + 1
    if mode == "generate_unsafe_warning":
        result["warnings"] = ["leaked-source-value-ALICE"]
    if mode == "generate_metadata_value":
        result["column_sdtypes"] = {column: "categorical" for column in header}
        result["source_row_count"] = source_rows
        result["leak"] = "ALICE-SENSITIVE-VALUE"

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
    if command == "generate":
        return _handle_generate(payload, response_path, command, request_id)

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

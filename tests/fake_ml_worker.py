"""Test double implementing the ML worker JSON file protocol."""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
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


_PAN_NUMBER_RE = re.compile(r"(?<!\d)\d{9}(?!\d)")
_PAN_TEXT_CONTEXT_RE = re.compile(
    r"\b(?:pan|permanent|tax|taxpayer|ird|inland|revenue|vat)\b",
    re.IGNORECASE,
)
_PHONE_VALUES = {
    "9841234567",
    "+977-9841234567",
    "+977 1 4412345",
    "01-4412345",
    "014412345",
    "061-512345",
    "9779841234567",
    "009779841234567",
    "+977-01-4412345",
}


def _fake_pii_detections(column: dict) -> list[dict]:
    values = column.get("values") or []
    context = {str(item).casefold() for item in (column.get("context") or [])}
    pan_context = bool(
        context
        & {
            "pan",
            "pan number",
            "pan no",
            "pan card",
            "pan_number",
            "pan_no",
            "permanent",
            "tax",
            "taxpayer",
            "ird",
            "inland",
            "revenue",
            "vat",
        }
    )
    counts: dict[str, int] = {}
    for value in values:
        text = str(value)
        seen = set()
        if "@" in text:
            seen.add("EMAIL_ADDRESS")
        if "Alice" in text or "Ram Bahadur" in text:
            seen.add("PERSON")
        if _PAN_NUMBER_RE.search(text) and (
            pan_context or _PAN_TEXT_CONTEXT_RE.search(text)
        ):
            seen.add("NP_PAN")
        if text.strip() in _PHONE_VALUES:
            seen.add("PHONE_NUMBER")
        for entity_type in seen:
            counts[entity_type] = counts.get(entity_type, 0) + 1
    return [
        {"entity_type": entity_type, "match_count": count}
        for entity_type, count in sorted(counts.items())
        if count > 0
    ]


def _handle_pii(payload: dict, response_path: Path, command: str, request_id) -> int:
    mode = payload.get("mode")
    columns_result = []
    for raw_column in payload.get("columns") or []:
        values = raw_column.get("values") or []
        detections = (
            [] if mode == "pii_empty" else _fake_pii_detections(raw_column)
        )
        columns_result.append(
            {
                "column_index": raw_column.get("column_index"),
                "sample_size": len(values),
                "detections": detections,
            }
        )

    engine = {
        "presidio_version": "2.2.366",
        "spacy_version": "3.8.21",
        "spacy_model": payload.get("spacy_model", "en_core_web_sm"),
        "spacy_model_version": "3.8.0",
        "phonenumbers_version": "9.0.45",
        "python_version": "3.12.0",
    }

    if mode == "pii_wrong_column_index" and columns_result:
        columns_result[0]["column_index"] = 999
    elif mode == "pii_missing_column" and columns_result:
        columns_result.pop()
    elif mode == "pii_duplicate_column" and columns_result:
        columns_result.append(dict(columns_result[0]))
    elif mode == "pii_wrong_sample_size" and columns_result:
        columns_result[0]["sample_size"] = int(columns_result[0]["sample_size"]) + 1
    elif mode == "pii_count_exceeds_sample" and columns_result:
        sample_size = int(columns_result[0]["sample_size"])
        columns_result[0]["detections"] = [
            {"entity_type": "PERSON", "match_count": sample_size + 1}
        ]
    elif mode == "pii_unknown_entity" and columns_result:
        columns_result[0]["detections"] = [
            {"entity_type": "RAW_VALUE_LEAK", "match_count": 1}
        ]
    elif mode == "pii_negative_count" and columns_result:
        columns_result[0]["detections"] = [
            {"entity_type": "PERSON", "match_count": -1}
        ]
    elif mode == "pii_bad_detection_shape" and columns_result:
        columns_result[0]["detections"] = {"PERSON": 1}
    elif mode == "pii_leak_entity" and columns_result:
        columns_result[0]["detections"] = [
            {"entity_type": "ALICE-SENSITIVE-VALUE", "match_count": 1}
        ]
    elif mode == "pii_leak_engine":
        engine["presidio_version"] = "ALICE-SENSITIVE-VALUE"
    elif mode == "pii_leak_extra" and columns_result:
        columns_result[0]["raw_values"] = ["ALICE-SENSITIVE-VALUE"]
        if columns_result[0]["detections"]:
            columns_result[0]["detections"][0]["value"] = "ALICE-SENSITIVE-VALUE"
        else:
            columns_result[0]["detections"] = [
                {
                    "entity_type": "PERSON",
                    "match_count": 1,
                    "value": "ALICE-SENSITIVE-VALUE",
                }
            ]

    result = {
        "columns": columns_result,
        "column_count": len(columns_result),
        "value_count": sum(int(item["sample_size"]) for item in columns_result),
        "detected_entity_types": sorted(
            {
                detection["entity_type"]
                for item in columns_result
                for detection in item.get("detections", [])
                if isinstance(detection, dict)
                and isinstance(detection.get("entity_type"), str)
            }
        ),
        "engine": engine,
    }
    if mode == "pii_leak_extra":
        result["leak"] = "ALICE-SENSITIVE-VALUE"
    elif mode == "pii_wrong_column_count":
        result["column_count"] = int(result["column_count"]) + 1
    elif mode == "pii_wrong_value_count":
        result["value_count"] = int(result["value_count"]) + 1
    elif mode == "pii_wrong_entity_summary":
        result["detected_entity_types"] = ["RAW_VALUE_LEAK"]
    elif mode == "pii_duplicate_zero_detection" and columns_result:
        columns_result[0]["detections"] = [
            {"entity_type": "PERSON", "match_count": 0},
            {"entity_type": "PERSON", "match_count": 1},
        ]
    elif mode == "pii_bool_column_count":
        result["column_count"] = True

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


def _read_evaluation_csv(path: Path) -> tuple[list[str], int]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle, delimiter=",", strict=True)
        header = next(reader)
        rows = sum(1 for _ in reader)
    return header, rows


def _handle_evaluate(
    payload: dict, response_path: Path, command: str, request_id
) -> int:
    mode = payload.get("mode")
    source_path = Path(payload["source_path"])
    synthetic_path = Path(payload["synthetic_path"])
    columns = list(payload.get("columns") or [])
    schema = list(payload.get("schema") or [])
    configuration = dict(payload.get("configuration") or {})
    limits = dict(payload.get("limits") or {})
    schema_by_name = {
        entry.get("name"): entry.get("inferred_type")
        for entry in schema
        if isinstance(entry, dict)
    }

    if mode == "evaluate_timeout":
        time.sleep(float(payload.get("seconds", 2.5)))

    source_header, source_rows = _read_evaluation_csv(source_path)
    synthetic_header, synthetic_rows = _read_evaluation_csv(synthetic_path)
    assert source_header == columns
    assert synthetic_header == columns

    if mode == "evaluate_tamper_input":
        with source_path.open("ab") as handle:
            handle.write(b"tampered\n")

    max_rows = int(limits.get("max_rows", 50_000))
    source_used = min(source_rows, max_rows)
    synthetic_used = min(synthetic_rows, max_rows)
    source_truncated = source_rows > max_rows
    synthetic_truncated = synthetic_rows > max_rows
    source_read = source_used + 1 if source_truncated else source_rows
    synthetic_read = synthetic_used + 1 if synthetic_truncated else synthetic_rows

    statistical_columns = []
    for column in columns:
        kind = (
            "numeric"
            if schema_by_name.get(column) in {"integer", "float"}
            else "categorical"
        )
        entry = {
            "column": column,
            "column_type": kind,
            "missing_rate_source": 0.0,
            "missing_rate_synthetic": 0.0,
            "missing_rate_difference": 0.0,
            "similarity": 0.9,
        }
        if kind == "numeric":
            entry["numeric"] = {
                "source_mean": 10.0,
                "synthetic_mean": 10.5,
                "mean_difference": 0.5,
                "source_std": 2.0,
                "synthetic_std": 2.1,
                "std_difference": 0.1,
                "similarity": 0.9,
            }
            entry["categorical"] = None
        else:
            entry["numeric"] = None
            entry["categorical"] = {
                "total_variation_distance": 0.1,
                "category_coverage": 1.0,
                "similarity": 0.9,
            }
        statistical_columns.append(entry)

    target_column = configuration.get("target_column")
    task_type = configuration.get("task_type")
    tstr_max_rows = int(limits.get("tstr_max_rows", 10_000))
    if target_column is None:
        tstr = {
            "status": "not_configured",
            "reason": None,
            "target_column": None,
            "task_type": None,
            "train_rows": 0,
            "test_rows": 0,
            "metrics": None,
        }
    elif mode == "evaluate_tstr_unavailable":
        tstr = {
            "status": "unavailable",
            "reason": "insufficient_rows",
            "target_column": target_column,
            "task_type": task_type,
            "train_rows": 0,
            "test_rows": 0,
            "metrics": None,
        }
    else:
        tstr_train = max(1, min(synthetic_used, tstr_max_rows))
        tstr_test = max(
            1,
            min(source_used, max(1, int(round(source_used * 0.25)))),
        )
        if task_type == "regression":
            metrics = {"mae": 1.0, "rmse": 1.2, "r2": 0.8}
        else:
            metrics = {
                "accuracy": 0.8,
                "balanced_accuracy": 0.75,
                "macro_f1": 0.74,
                "class_count": 2,
            }
        tstr = {
            "status": "completed",
            "reason": None,
            "target_column": target_column,
            "task_type": task_type,
            "train_rows": tstr_train,
            "test_rows": tstr_test,
            "metrics": metrics,
        }

    mia_max_rows = int(limits.get("mia_max_rows", 5_000))
    member_rows = min(source_rows, mia_max_rows)
    non_member_rows = min(synthetic_rows, mia_max_rows)
    if member_rows < 2 or non_member_rows < 2:
        mia = {
            "status": "unavailable",
            "reason": "insufficient_rows",
            "method": None,
            "attack_auc": None,
            "attack_accuracy": None,
            "balanced_accuracy": None,
            "member_rows": member_rows,
            "non_member_rows": non_member_rows,
            "train_rows": 0,
            "test_rows": 0,
        }
    else:
        source_test = max(1, min(member_rows - 1, int(round(member_rows * 0.25))))
        synthetic_test = max(
            1,
            min(non_member_rows - 1, int(round(non_member_rows * 0.25))),
        )
        mia = {
            "status": "completed",
            "reason": None,
            "method": "distinguishability_logistic_regression",
            "attack_auc": 0.55,
            "attack_accuracy": 0.52,
            "balanced_accuracy": 0.51,
            "member_rows": member_rows,
            "non_member_rows": non_member_rows,
            "train_rows": member_rows - source_test + non_member_rows - synthetic_test,
            "test_rows": source_test + synthetic_test,
        }

    dcr_max_rows = int(limits.get("dcr_max_rows", 1_000))
    source_reference_rows = min(source_rows, dcr_max_rows)
    synthetic_query_rows = min(synthetic_rows, dcr_max_rows)
    threshold = float(limits.get("dcr_near_duplicate_threshold", 0.05))
    dcr = {
        "status": "completed",
        "reason": None,
        "method": "euclidean_scaled",
        "direction": "synthetic_to_source",
        "source_reference_rows": source_reference_rows,
        "synthetic_query_rows": synthetic_query_rows,
        "mean_distance": 0.42,
        "median_distance": 0.4,
        "min_distance": 0.1,
        "p05_distance": 0.15,
        "p95_distance": 0.8,
        "exact_match_count": 0,
        "exact_match_rate": 0.0,
        "near_duplicate_threshold": threshold,
        "near_duplicate_count": 0,
        "near_duplicate_rate": 0.0,
    }

    warnings: list[str] = []
    if source_truncated:
        warnings.append("source_rows_truncated")
    if synthetic_truncated:
        warnings.append("synthetic_rows_truncated")
    if source_rows > int(limits.get("mia_max_rows", 5_000)) or synthetic_rows > int(
        limits.get("mia_max_rows", 5_000)
    ):
        warnings.append("mia_rows_capped")
    if source_rows > dcr_max_rows or synthetic_rows > dcr_max_rows:
        warnings.append("dcr_rows_capped")

    result = {
        "summary": {
            "columns": columns,
            "column_count": len(columns),
            "source_rows_read": source_read,
            "synthetic_rows_read": synthetic_read,
            "source_rows_used": source_used,
            "synthetic_rows_used": synthetic_used,
            "source_rows_truncated": source_truncated,
            "synthetic_rows_truncated": synthetic_truncated,
            "target_column": target_column,
            "task_type": task_type,
        },
        "statistical_utility": {
            "score": 0.9,
            "mean_missing_rate_difference": 0.0,
            "columns": statistical_columns,
        },
        "tstr": tstr,
        "mia": mia,
        "dcr": dcr,
        "engine": {
            "sklearn_version": "1.10.0",
            "pandas_version": "2.3.3",
            "numpy_version": "2.4.6",
            "python_version": "3.12.0",
        },
        "warnings": warnings,
    }

    if mode == "evaluate_leak_extra":
        result["leak"] = "ALICE-SENSITIVE-VALUE"
        result["raw_rows"] = ["UNIQUE-SOURCE-VALUE-7431"]
        result["dcr"]["nearest_record"] = "ALICE-SENSITIVE-VALUE"
    elif mode == "evaluate_invalid_score":
        result["statistical_utility"]["score"] = 2.0
    elif mode == "evaluate_missing_section":
        result.pop("dcr")
    elif mode == "evaluate_wrong_column":
        result["summary"]["columns"] = list(reversed(columns))
    elif mode == "evaluate_wrong_summary_rows":
        result["summary"]["source_rows_used"] = max(1, source_used + 1)
    elif mode == "evaluate_wrong_target":
        result["summary"]["target_column"] = "other"
    elif mode == "evaluate_wrong_dcr_threshold":
        result["dcr"]["near_duplicate_threshold"] = 0.5
    elif mode == "evaluate_invalid_tstr_metrics":
        result["tstr"]["status"] = "completed"
        result["tstr"]["metrics"] = {"accuracy": 2.0}
    elif mode == "evaluate_nan_metric":
        result["statistical_utility"]["score"] = float("nan")
    elif mode == "evaluate_bad_engine":
        result["engine"]["python_version"] = "ALICE-SENSITIVE-VALUE"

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
    if command == "evaluate":
        return _handle_evaluate(payload, response_path, command, request_id)
    if command == "generate":
        return _handle_generate(payload, response_path, command, request_id)
    if command == "pii":
        return _handle_pii(payload, response_path, command, request_id)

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

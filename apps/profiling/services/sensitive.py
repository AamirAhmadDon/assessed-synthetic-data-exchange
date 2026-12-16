"""Heuristic sensitive-data identification.

Two concerns are deliberately kept separate:

* **detected entities** — value-level matches from regex rules and, when the
  isolated PII worker is available, Microsoft Presidio plus reviewed
  Nepal-specific recognizers;
* **inferred column classifications** — column-name heuristics for identifiers,
  quasi-identifiers and sensitive attributes.

The worker receives sampled values through a private JSON request file and
returns aggregate entity counts only. Raw values are never logged, returned by
the worker or stored in the profiling report.

Neither mechanism guarantees anonymisation or prevents re-identification. All
results require human review.
"""

from __future__ import annotations

import logging
import re
from collections import defaultdict
from typing import Any

import pandas as pd
from django.conf import settings

from apps.ml_worker.client import MLWorkerClient
from apps.ml_worker.exceptions import (
    MLWorkerCommandError,
    MLWorkerFailed,
    MLWorkerProtocolError,
    MLWorkerTimeout,
    MLWorkerUnavailable,
)

logger = logging.getLogger(__name__)

_EMAIL_RE = re.compile(r"(?<![\w.+-])[\w.+-]+@[\w-]+(?:\.[\w-]+)+", re.IGNORECASE)
_PHONE_RE = re.compile(r"^\+?[0-9][0-9\s().-]{6,24}$")
_US_SSN_RE = re.compile(r"^\d{3}-\d{2}-\d{4}$")
_UK_NI_RE = re.compile(
    r"^(?!BG|GB|NK|KN|TN|NT|ZZ)[A-CEGHJ-PR-TW-Z]{2}\s?\d{2}\s?\d{2}\s?\d{2}\s?[A-D]$",
    re.IGNORECASE,
)
_US_PASSPORT_RE = re.compile(r"^[A-Z]\d{8}$")
_DATE_LIKE_RE = re.compile(r"^\d{4}[-/]\d{1,2}[-/]\d{1,2}$")

_REGEX_PATTERNS: dict[str, re.Pattern] = {
    "EMAIL_ADDRESS": _EMAIL_RE,
    "PHONE_NUMBER": _PHONE_RE,
    "US_SSN": _US_SSN_RE,
    "UK_NI_NUMBER": _UK_NI_RE,
    "US_PASSPORT": _US_PASSPORT_RE,
}

# Entities requested from the worker. These are the only entity names the core
# service will accept back from the worker.
_PRESIDIO_ENTITIES = [
    "PERSON",
    "ORGANIZATION",
    "LOCATION",
    "EMAIL_ADDRESS",
    "PHONE_NUMBER",
    "US_SSN",
    "UK_NHS",
    "US_PASSPORT",
    "US_DRIVER_LICENSE",
    "CREDIT_CARD",
    "IBAN_CODE",
    "IP_ADDRESS",
    "NP_PAN",
]
_PRESIDIO_ENTITY_SET = frozenset(_PRESIDIO_ENTITIES)

_REDACT_ENTITY_TYPES = {
    "PERSON",
    "EMAIL_ADDRESS",
    "PHONE_NUMBER",
    "US_SSN",
    "UK_NI_NUMBER",
    "UK_NHS",
    "US_PASSPORT",
    "US_DRIVER_LICENSE",
    "CREDIT_CARD",
    "IBAN_CODE",
    "IP_ADDRESS",
    "NP_PAN",
}

_WORKER_ERROR_STATUSES = frozenset(
    {
        "unavailable",
        "timeout",
        "command_error",
        "failed",
        "protocol_error",
        "invalid_result",
    }
)
_PII_ENGINE_KEYS = (
    "presidio_version",
    "spacy_version",
    "spacy_model",
    "spacy_model_version",
    "phonenumbers_version",
    "python_version",
)
_VERSION_RE = re.compile(r"^\d+(?:\.\d+){1,5}(?:[A-Za-z0-9.+-]{0,20})?$")
_MODEL_NAME_RE = re.compile(r"^[A-Za-z0-9_.-]{1,100}$")
_WORKER_CODE_RE = re.compile(r"^[a-z0-9_]{1,50}$")
_MAX_WORKER_TEXT_LENGTH = 10_000

_DISCLAIMER = (
    "These are heuristic candidates for manual review, not proof that a column "
    "contains sensitive information. Detection is sampled, and passing this "
    "check does not guarantee anonymisation or prevent re-identification."
)
DISCLAIMER = _DISCLAIMER

_LIMITATIONS = [
    "Column-name rules are configurable heuristics and may over- or under-flag columns.",
    "Value detection is sampled and may miss rare or obfuscated identifiers.",
    "Worker PII detection is bounded by per-column and total value caps; coverage is incomplete.",
    "Presidio uses the English-only spaCy model; Devanagari/Nepali-script values are not analysed as text PII.",
    "Nepal citizenship numbers have no dedicated value recognizer and are unsupported by default.",
    "Nepal PAN detection is context-gated (nine digits plus PAN/tax context) and has no checksum validation.",
    "Presidio is optional; with fallback enabled, worker/model unavailability leaves only regex and column-name heuristics.",
    "No detection result is a guarantee of anonymity or non-identifiability.",
]


class SensitiveAnalysisUnavailable(Exception):
    """Raised when worker failure is fatal because regex fallback is disabled."""


class _InvalidWorkerResult(Exception):
    """Internal validation failure for malformed worker aggregate metadata."""


def empty_sensitive_method(error: bool = False) -> dict[str, Any]:
    """Return method metadata for a profiling run without sensitive analysis."""
    return {
        "presidio_enabled": bool(settings.ASDE_ENABLE_PRESIDIO),
        "presidio_available": False,
        "presidio_error": error,
        "regex_fallback": bool(settings.ASDE_PII_FALLBACK_TO_REGEX),
        "regex_patterns": sorted(_REGEX_PATTERNS),
        "value_sample_limit": max(1, int(settings.ASDE_SENSITIVE_VALUE_SAMPLE_SIZE)),
        "presidio_value_sample_limit": max(
            1, int(settings.ASDE_PII_WORKER_COLUMN_SAMPLE_SIZE)
        ),
        "pii_worker_status": "analysis_error" if error else "skipped",
        "pii_worker_error_code": None,
        "pii_worker_value_cap": max(1, int(settings.ASDE_PII_WORKER_MAX_VALUES)),
        "pii_worker_engine": {},
        "sampling": {
            "strategy": "first_non_null_values_round_robin",
            "regex_value_sample_limit": max(
                1, int(settings.ASDE_SENSITIVE_VALUE_SAMPLE_SIZE)
            ),
            "worker_per_column_sample_limit": max(
                1, int(settings.ASDE_PII_WORKER_COLUMN_SAMPLE_SIZE)
            ),
            "worker_value_cap": max(1, int(settings.ASDE_PII_WORKER_MAX_VALUES)),
            "worker_columns_submitted": 0,
            "worker_values_submitted": 0,
            "worker_values_omitted_by_cap": 0,
            "worker_incomplete_coverage": False,
            "dataset_value_coverage_incomplete": False,
        },
    }


def _normalize_column_name(name: str) -> str:
    spaced = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", str(name))
    return re.sub(r"[^a-z0-9]+", " ", spaced.casefold()).strip()


def _rule_matches_column(normalized_name: str, term: str) -> bool:
    normalized_term = re.sub(r"[^a-z0-9]+", " ", str(term).casefold()).strip()
    if not normalized_term:
        return False
    pattern = rf"(?<![a-z0-9]){re.escape(normalized_term)}(?![a-z0-9])"
    return re.search(pattern, normalized_name) is not None


def _classify_column_name(column: str) -> tuple[list[str], list[dict[str, str]]]:
    normalized = _normalize_column_name(column)
    classifications: list[str] = []
    matched_rules: list[dict[str, str]] = []
    rules = settings.ASDE_SENSITIVE_COLUMN_RULES
    for category, terms in rules.items():
        for term in terms:
            if _rule_matches_column(normalized, term):
                if category not in classifications:
                    classifications.append(category)
                matched_rules.append({"category": category, "term": str(term)})
    return classifications, matched_rules


def _worker_column_context(column: str) -> list[str]:
    """Build safe context terms from a column name for context-gated recognizers."""
    normalized = _normalize_column_name(column)
    context: list[str] = []
    if normalized:
        context.append(normalized[:100])
        for token in normalized.split()[:10]:
            if token and token not in context:
                context.append(token[:100])
    return context[:20]


def _phone_like(value: str) -> bool:
    stripped = value.strip()
    if not _PHONE_RE.fullmatch(stripped):
        return False
    if _DATE_LIKE_RE.fullmatch(stripped):
        return False
    digits = re.sub(r"\D", "", stripped)
    return 7 <= len(digits) <= 15


def _regex_detect(value: str) -> set[str]:
    matches: set[str] = set()
    stripped = value.strip()
    if _EMAIL_RE.search(stripped):
        matches.add("EMAIL_ADDRESS")
    if _phone_like(stripped):
        matches.add("PHONE_NUMBER")
    if _US_SSN_RE.fullmatch(stripped):
        matches.add("US_SSN")
    if _UK_NI_RE.fullmatch(stripped):
        matches.add("UK_NI_NUMBER")
    if _US_PASSPORT_RE.fullmatch(stripped):
        matches.add("US_PASSPORT")
    return matches


def _safe_worker_code(code: Any) -> str:
    if isinstance(code, str) and _WORKER_CODE_RE.fullmatch(code):
        return code
    return "worker_error"


def _validate_worker_engine(raw_engine: Any, *, expected_model: str) -> dict[str, str]:
    if not isinstance(raw_engine, dict):
        raise _InvalidWorkerResult
    engine: dict[str, str] = {}
    for key in _PII_ENGINE_KEYS:
        value = raw_engine.get(key)
        if value is None:
            continue
        if not isinstance(value, str) or len(value) > 100 or "\x00" in value:
            raise _InvalidWorkerResult
        if key == "spacy_model":
            if value != expected_model or not _MODEL_NAME_RE.fullmatch(value):
                raise _InvalidWorkerResult
        elif key in {
            "presidio_version",
            "spacy_version",
            "spacy_model_version",
            "phonenumbers_version",
            "python_version",
        }:
            if not _VERSION_RE.fullmatch(value):
                raise _InvalidWorkerResult
        engine[key] = value
    if engine.get("spacy_model") != expected_model:
        raise _InvalidWorkerResult
    return engine


def _validate_worker_result(
    result: Any,
    *,
    selections: dict[int, list[str]],
    expected_model: str,
) -> tuple[dict[int, dict[str, int]], dict[str, str]]:
    if not isinstance(result, dict):
        raise _InvalidWorkerResult
    raw_columns = result.get("columns")
    if not isinstance(raw_columns, list):
        raise _InvalidWorkerResult
    expected = {position: len(values) for position, values in selections.items()}
    parsed: dict[int, dict[str, int]] = {}
    seen_indices: set[int] = set()

    for raw_column in raw_columns:
        if not isinstance(raw_column, dict):
            raise _InvalidWorkerResult
        column_index = raw_column.get("column_index")
        if (
            isinstance(column_index, bool)
            or not isinstance(column_index, int)
            or column_index not in expected
            or column_index in seen_indices
        ):
            raise _InvalidWorkerResult
        seen_indices.add(column_index)
        sample_size = raw_column.get("sample_size")
        if (
            isinstance(sample_size, bool)
            or not isinstance(sample_size, int)
            or sample_size != expected[column_index]
        ):
            raise _InvalidWorkerResult

        raw_detections = raw_column.get("detections")
        if not isinstance(raw_detections, list):
            raise _InvalidWorkerResult
        counts: dict[str, int] = {}
        seen_entities: set[str] = set()
        for raw_detection in raw_detections:
            if not isinstance(raw_detection, dict):
                raise _InvalidWorkerResult
            entity_type = raw_detection.get("entity_type")
            match_count = raw_detection.get("match_count")
            if (
                not isinstance(entity_type, str)
                or entity_type not in _PRESIDIO_ENTITY_SET
                or entity_type in seen_entities
            ):
                raise _InvalidWorkerResult
            seen_entities.add(entity_type)
            if (
                isinstance(match_count, bool)
                or not isinstance(match_count, int)
                or not 0 <= match_count <= sample_size
            ):
                raise _InvalidWorkerResult
            if match_count:
                counts[entity_type] = match_count
        parsed[column_index] = counts

    if seen_indices != set(expected):
        raise _InvalidWorkerResult
    column_count = result.get("column_count")
    value_count = result.get("value_count")
    if (
        isinstance(column_count, bool)
        or not isinstance(column_count, int)
        or column_count != len(expected)
    ):
        raise _InvalidWorkerResult
    if (
        isinstance(value_count, bool)
        or not isinstance(value_count, int)
        or value_count != sum(expected.values())
    ):
        raise _InvalidWorkerResult
    computed_entity_types = sorted(
        {
            entity_type
            for counts in parsed.values()
            for entity_type in counts
        }
    )
    reported_entity_types = result.get("detected_entity_types")
    if (
        not isinstance(reported_entity_types, list)
        or any(not isinstance(item, str) for item in reported_entity_types)
        or len(set(reported_entity_types)) != len(reported_entity_types)
        or sorted(reported_entity_types) != computed_entity_types
    ):
        raise _InvalidWorkerResult
    engine = _validate_worker_engine(
        result.get("engine"),
        expected_model=expected_model,
    )
    return parsed, engine


def _run_pii_worker(
    *,
    selections: dict[int, list[str]],
    contexts: dict[int, list[str]],
    model_name: str,
    max_text_length: int,
    client: MLWorkerClient | None,
) -> tuple[dict[int, dict[str, int]], dict[str, str], str, str | None]:
    max_values = max(1, int(settings.ASDE_PII_WORKER_MAX_VALUES))
    max_columns = max(1, int(settings.ASDE_MAX_DATASET_COLUMNS))
    timeout = float(settings.ASDE_PII_WORKER_TIMEOUT_SECONDS)
    payload = {
        "columns": [
            {
                "column_index": position,
                "context": contexts.get(position, []),
                "values": values,
            }
            for position, values in sorted(selections.items())
        ],
        "entities": list(_PRESIDIO_ENTITIES),
        "max_values": max_values,
        "max_columns": max_columns,
        "max_text_length": max_text_length,
        "spacy_model": model_name,
        "language": "en",
    }
    try:
        worker = client or MLWorkerClient()
        response = worker.run("pii", payload, timeout=timeout)
    except MLWorkerUnavailable as exc:
        logger.warning(
            "PII worker is unavailable; continuing without worker detections (%s).",
            exc.__class__.__name__,
        )
        return {}, {}, "unavailable", None
    except MLWorkerTimeout as exc:
        logger.warning(
            "PII worker timed out after %.2fs; continuing without worker detections.",
            timeout,
        )
        return {}, {}, "timeout", None
    except MLWorkerCommandError as exc:
        code = _safe_worker_code(exc.worker_code)
        logger.warning(
            "PII worker rejected the request (worker_code=%s); continuing without worker detections.",
            code,
        )
        return {}, {}, "command_error", code
    except MLWorkerProtocolError as exc:
        logger.warning(
            "PII worker returned a malformed protocol response (%s); continuing without worker detections.",
            exc.__class__.__name__,
        )
        return {}, {}, "protocol_error", None
    except MLWorkerFailed as exc:
        logger.warning(
            "PII worker failed (%s); continuing without worker detections.",
            exc.__class__.__name__,
        )
        return {}, {}, "failed", None
    except Exception as exc:
        logger.warning(
            "PII worker call failed unexpectedly (%s); continuing without worker detections.",
            exc.__class__.__name__,
        )
        return {}, {}, "failed", None

    try:
        counts, engine = _validate_worker_result(
            response.result,
            selections=selections,
            expected_model=model_name,
        )
    except _InvalidWorkerResult:
        logger.warning(
            "PII worker returned invalid aggregate metadata; continuing without worker detections."
        )
        return {}, {}, "invalid_result", None
    return counts, engine, "ok", None


def analyze_sensitive_data(
    df: pd.DataFrame,
    *,
    client: MLWorkerClient | None = None,
) -> dict[str, Any]:
    """Return JSON-safe sensitive-data candidates for a DataFrame.

    At most ``ASDE_SENSITIVE_VALUE_SAMPLE_SIZE`` non-null values per column are
    examined by the regex layer. Worker PII analysis uses the first
    ``ASDE_PII_WORKER_COLUMN_SAMPLE_SIZE`` values of each column in round-robin
    order, capped at ``ASDE_PII_WORKER_MAX_VALUES`` across the profiling run.
    No matched values are stored in the result.
    """
    sample_limit = max(1, int(settings.ASDE_SENSITIVE_VALUE_SAMPLE_SIZE))
    worker_enabled = bool(settings.ASDE_ENABLE_PRESIDIO)
    per_column_limit = max(1, int(settings.ASDE_PII_WORKER_COLUMN_SAMPLE_SIZE))
    worker_value_cap = max(1, int(settings.ASDE_PII_WORKER_MAX_VALUES))
    max_text_length = min(
        max(1, int(settings.ASDE_PII_WORKER_MAX_TEXT_LENGTH)),
        _MAX_WORKER_TEXT_LENGTH,
    )
    model_name = (
        str(getattr(settings, "ASDE_PRESIDIO_SPACY_MODEL", "en_core_web_sm") or "").strip()
        or "en_core_web_sm"
    )

    analyses: list[dict[str, Any]] = []
    for position, column in enumerate(df.columns):
        series = df[column].dropna()
        non_null_count = int(series.shape[0])
        sample_size = min(non_null_count, sample_limit)
        values = [
            str(value)[:max_text_length]
            for value in series.head(sample_limit).tolist()
        ]
        classifications, matched_rules = _classify_column_name(str(column))
        regex_counts: dict[str, int] = defaultdict(int)
        for value in values:
            for entity_type in _regex_detect(value):
                regex_counts[entity_type] += 1
        analyses.append(
            {
                "position": position,
                "column": str(column),
                "non_null_count": non_null_count,
                "sample_size": sample_size,
                "values": values,
                "regex_counts": dict(regex_counts),
                "classifications": classifications,
                "matched_rules": matched_rules,
            }
        )

    selections: dict[int, list[str]] = {}
    contexts: dict[int, list[str]] = {}
    potential_worker_values = 0
    total_selected = 0
    if worker_enabled:
        queues = {
            item["position"]: item["values"][:per_column_limit] for item in analyses
        }
        potential_worker_values = sum(len(queue) for queue in queues.values())
        selected: dict[int, list[str]] = {
            position: [] for position, queue in queues.items() if queue
        }
        capped = False
        for level in range(per_column_limit):
            for item in analyses:
                position = item["position"]
                queue = queues[position]
                if level >= len(queue):
                    continue
                if total_selected >= worker_value_cap:
                    capped = True
                    break
                selected[position].append(queue[level])
                total_selected += 1
            if capped:
                break
        selections = {
            position: values for position, values in selected.items() if values
        }
        contexts = {
            item["position"]: _worker_column_context(item["column"])
            for item in analyses
            if item["position"] in selections
        }

    worker_status = "disabled"
    worker_error_code: str | None = None
    worker_counts: dict[int, dict[str, int]] = {}
    worker_engine: dict[str, str] = {}
    if worker_enabled and selections:
        worker_counts, worker_engine, worker_status, worker_error_code = _run_pii_worker(
            selections=selections,
            contexts=contexts,
            model_name=model_name,
            max_text_length=max_text_length,
            client=client,
        )
        if (
            worker_status in _WORKER_ERROR_STATUSES
            and not bool(settings.ASDE_PII_FALLBACK_TO_REGEX)
        ):
            raise SensitiveAnalysisUnavailable(
                "PII worker analysis was unavailable and regex fallback is disabled."
            )
    elif worker_enabled:
        worker_status = "skipped"

    worker_complete = worker_status == "ok"
    omitted_by_cap = max(0, potential_worker_values - total_selected)
    sampling_metadata = {
        "strategy": "first_non_null_values_round_robin",
        "regex_value_sample_limit": sample_limit,
        "worker_per_column_sample_limit": per_column_limit,
        "worker_value_cap": worker_value_cap,
        "worker_columns_submitted": len(selections) if worker_enabled else 0,
        "worker_values_submitted": total_selected if worker_enabled else 0,
        "worker_values_omitted_by_cap": omitted_by_cap if worker_enabled else 0,
        "worker_incomplete_coverage": bool(
            worker_enabled
            and (
                omitted_by_cap > 0
                or any(item["sample_size"] > per_column_limit for item in analyses)
            )
        ),
        "dataset_value_coverage_incomplete": any(
            item["non_null_count"] > sample_limit for item in analyses
        ),
    }

    columns: list[dict[str, Any]] = []
    all_entity_types: set[str] = set()
    for item in analyses:
        detected_entities: list[dict[str, Any]] = []
        if item["regex_counts"] and item["sample_size"]:
            for entity_type, count in sorted(item["regex_counts"].items()):
                detected_entities.append(
                    {
                        "entity_type": entity_type,
                        "source": "regex",
                        "match_count": count,
                        "sample_size": item["sample_size"],
                        "match_ratio": round(count / item["sample_size"], 4),
                    }
                )

        worker_column_counts = worker_counts.get(item["position"], {})
        worker_sample_size = len(selections.get(item["position"], []))
        if worker_complete and worker_column_counts and worker_sample_size:
            for entity_type, count in sorted(worker_column_counts.items()):
                detected_entities.append(
                    {
                        "entity_type": entity_type,
                        "source": "presidio",
                        "match_count": count,
                        "sample_size": worker_sample_size,
                        "match_ratio": round(count / worker_sample_size, 4),
                    }
                )

        detected_types = {entry["entity_type"] for entry in detected_entities}
        all_entity_types.update(detected_types)
        requires_review = bool(item["classifications"] or detected_entities)
        redact_values = (
            "direct_identifier" in item["classifications"]
            or bool(detected_types & _REDACT_ENTITY_TYPES)
        )

        if requires_review:
            columns.append(
                {
                    "column": item["column"],
                    "inferred_classifications": item["classifications"],
                    "matched_rules": item["matched_rules"],
                    "detected_entities": detected_entities,
                    "requires_manual_review": True,
                    "values_redacted_in_profile": redact_values,
                }
            )

    return {
        "method": {
            "presidio_enabled": worker_enabled,
            "presidio_available": worker_complete,
            "presidio_error": worker_status in _WORKER_ERROR_STATUSES,
            "regex_fallback": bool(settings.ASDE_PII_FALLBACK_TO_REGEX),
            "regex_patterns": sorted(_REGEX_PATTERNS),
            "value_sample_limit": sample_limit,
            "presidio_value_sample_limit": per_column_limit,
            "pii_worker_status": worker_status,
            "pii_worker_error_code": worker_error_code,
            "pii_worker_value_cap": worker_value_cap,
            "pii_worker_engine": worker_engine if worker_complete else {},
            "sampling": sampling_metadata,
        },
        "columns": columns,
        "manual_review_columns": [item["column"] for item in columns],
        "detected_entity_types": sorted(all_entity_types),
        "disclaimer": _DISCLAIMER,
        "limitations": list(_LIMITATIONS),
    }


def sensitive_columns_by_name(analysis: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Index sensitive-data results by column for the profiling engine."""
    return {item["column"]: item for item in analysis.get("columns", [])}

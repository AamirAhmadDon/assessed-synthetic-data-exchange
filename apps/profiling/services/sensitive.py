"""Heuristic sensitive-data identification.

Two concerns are deliberately kept separate:

* **detected entities** — value-level matches from regex rules and, when
  available, Microsoft Presidio;
* **inferred column classifications** — column-name heuristics for identifiers,
  quasi-identifiers and sensitive attributes.

Neither mechanism guarantees anonymisation or prevents re-identification. All
results require human review.
"""

from __future__ import annotations

import logging
import re
from collections import defaultdict
from functools import lru_cache
from typing import Any

import pandas as pd
from django.conf import settings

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

_PRESIDIO_ENTITIES = [
    "PERSON",
    "EMAIL_ADDRESS",
    "PHONE_NUMBER",
    "US_SSN",
    "UK_NHS",
    "US_PASSPORT",
    "US_DRIVER_LICENSE",
    "CREDIT_CARD",
    "IBAN_CODE",
    "IP_ADDRESS",
    "LOCATION",
]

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
}

_DISCLAIMER = (
    "These are heuristic candidates for manual review, not proof that a column "
    "contains sensitive information. Detection is sampled, and passing this "
    "check does not guarantee anonymisation or prevent re-identification."
)
DISCLAIMER = _DISCLAIMER


@lru_cache(maxsize=1)
def _presidio_engine():
    """Load Presidio lazily, returning ``None`` when it is unavailable."""
    if not settings.ASDE_ENABLE_PRESIDIO:
        return None
    try:
        from presidio_analyzer import AnalyzerEngine
    except Exception as exc:  # pragma: no cover - depends on optional install
        logger.warning(
            "Presidio is not available; falling back to regex column/value "
            "detection (%s).",
            exc.__class__.__name__,
        )
        return None
    try:
        return AnalyzerEngine()
    except Exception as exc:  # pragma: no cover - depends on optional models
        logger.warning(
            "Presidio could not initialise (missing NLP model?); using regex "
            "fallback (%s).",
            exc.__class__.__name__,
        )
        return None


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


def _presidio_detect(values: list[str], provider) -> tuple[dict[str, int], bool]:
    counts: dict[str, int] = defaultdict(int)
    if provider is None:
        return {}, False
    try:
        for value in values:
            results = provider.analyze(
                text=value[:1000],
                language="en",
                entities=_PRESIDIO_ENTITIES,
                score_threshold=0.5,
            )
            seen: set[str] = set()
            for result in results:
                entity_type = getattr(result, "entity_type", None)
                if entity_type and entity_type not in seen:
                    seen.add(entity_type)
                    counts[entity_type] += 1
    except Exception as exc:  # pragma: no cover - optional runtime dependency
        logger.warning("Presidio analysis failed; keeping regex results (%s).", exc)
        return {}, True
    return dict(counts), False


def analyze_sensitive_data(df: pd.DataFrame) -> dict[str, Any]:
    """Return JSON-safe sensitive-data candidates for a DataFrame.

    At most ``ASDE_SENSITIVE_VALUE_SAMPLE_SIZE`` values per column are examined.
    Presidio, when installed, examines a smaller subset to keep profiling
    responsive. No matched values are stored in the result.
    """
    provider = _presidio_engine()
    sample_limit = max(1, settings.ASDE_SENSITIVE_VALUE_SAMPLE_SIZE)
    columns: list[dict[str, Any]] = []
    all_entity_types: set[str] = set()
    presidio_error = False

    for column in df.columns:
        series = df[column].dropna()
        sample_size = min(int(series.shape[0]), sample_limit)
        values = [str(value)[:1000] for value in series.head(sample_limit).tolist()]

        classifications, matched_rules = _classify_column_name(str(column))

        regex_counts: dict[str, int] = defaultdict(int)
        for value in values:
            for entity_type in _regex_detect(value):
                regex_counts[entity_type] += 1

        presidio_values = values[: min(len(values), 20)]
        presidio_counts, failed = _presidio_detect(presidio_values, provider)
        presidio_error = presidio_error or failed

        detected_entities: list[dict[str, Any]] = []
        if regex_counts and sample_size:
            for entity_type, count in sorted(regex_counts.items()):
                detected_entities.append(
                    {
                        "entity_type": entity_type,
                        "source": "regex",
                        "match_count": count,
                        "sample_size": sample_size,
                        "match_ratio": round(count / sample_size, 4),
                    }
                )
        if presidio_counts and presidio_values:
            for entity_type, count in sorted(presidio_counts.items()):
                detected_entities.append(
                    {
                        "entity_type": entity_type,
                        "source": "presidio",
                        "match_count": count,
                        "sample_size": len(presidio_values),
                        "match_ratio": round(count / len(presidio_values), 4),
                    }
                )

        detected_types = {item["entity_type"] for item in detected_entities}
        all_entity_types.update(detected_types)
        requires_review = bool(classifications or detected_entities)
        redact_values = (
            "direct_identifier" in classifications
            or bool(detected_types & _REDACT_ENTITY_TYPES)
        )

        if requires_review:
            columns.append(
                {
                    "column": str(column),
                    "inferred_classifications": classifications,
                    "matched_rules": matched_rules,
                    "detected_entities": detected_entities,
                    "requires_manual_review": True,
                    "values_redacted_in_profile": redact_values,
                }
            )

    return {
        "method": {
            "presidio_enabled": bool(settings.ASDE_ENABLE_PRESIDIO),
            "presidio_available": provider is not None,
            "presidio_error": presidio_error,
            "regex_fallback": True,
            "regex_patterns": sorted(_REGEX_PATTERNS),
            "value_sample_limit": sample_limit,
            "presidio_value_sample_limit": 20,
        },
        "columns": columns,
        "manual_review_columns": [item["column"] for item in columns],
        "detected_entity_types": sorted(all_entity_types),
        "disclaimer": _DISCLAIMER,
        "limitations": [
            "Column-name rules are configurable heuristics and may over- or under-flag columns.",
            "Value detection is sampled and may miss rare or obfuscated identifiers.",
            "Presidio is optional; without its NLP model, person/location detection is limited.",
            "No detection result is a guarantee of anonymity or non-identifiability.",
        ],
    }


def sensitive_columns_by_name(analysis: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Index sensitive-data results by column for the profiling engine."""
    return {item["column"]: item for item in analysis.get("columns", [])}

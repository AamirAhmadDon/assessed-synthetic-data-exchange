"""Presidio-backed PII analysis command for the isolated Python 3.12 worker.

Only the standard library is imported eagerly. Presidio, spaCy and
``phonenumbers`` are loaded inside :func:`analyze_pii` so that unrelated worker
commands (for example ``capabilities`` and ``generate``) do not pay the NLP
import cost.

Raw cell values arrive in the server-controlled request JSON file. The worker
returns aggregate per-column entity counts only: never the submitted values,
matched spans or raw text. Exception messages are reduced to exception class
names because third-party analyzers can include input text in their errors.
"""

from __future__ import annotations

import importlib.metadata as package_metadata
import platform
import re
from collections import defaultdict
from functools import lru_cache
from typing import Any

from workers.ml.protocol import WorkerError

SUPPORTED_ENTITIES = (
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
)
_ALLOWED_ENTITIES = frozenset(SUPPORTED_ENTITIES)

_MAX_COLUMNS_HARD_LIMIT = 1_000
_MAX_VALUES_HARD_LIMIT = 10_000
_MAX_TEXT_HARD_LIMIT = 10_000
_MAX_CONTEXT_ITEMS = 20
_MAX_CONTEXT_LENGTH = 100
_MODEL_NAME_RE = re.compile(r"^[A-Za-z0-9_.-]{1,100}$")
_SCORE_THRESHOLD = 0.5

# PAN is a bare nine-digit number with no checksum. To avoid flagging arbitrary
# numeric identifiers, the base pattern score is below the analysis threshold
# and is only boosted by Presidio's context enhancer when a context word appears
# in the value or in the column-name context supplied by the core service.
_PAN_CONTEXT_WORDS = (
    "pan",
    "pan number",
    "pan no",
    "pan no.",
    "pan card",
    "pan_number",
    "pan_no",
    "permanent",
    "permanent account",
    "permanent account number",
    "tax",
    "taxpayer",
    "tax payer",
    "ird",
    "inland",
    "revenue",
    "vat",
)


def _package_version(name: str) -> str | None:
    try:
        return package_metadata.version(name)
    except package_metadata.PackageNotFoundError:
        return None


def _require_mapping(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise WorkerError("invalid_request", "PII payload must be a JSON object.")
    return payload


def _require_int(
    payload: dict[str, Any],
    key: str,
    *,
    minimum: int,
    maximum: int,
) -> int:
    value = payload.get(key)
    if isinstance(value, bool) or not isinstance(value, int):
        raise WorkerError("invalid_request", f"'{key}' must be an integer.")
    if value < minimum or value > maximum:
        raise WorkerError("invalid_request", f"'{key}' is outside the supported range.")
    return value


def _validate_context(raw_context: Any) -> list[str]:
    if raw_context is None:
        return []
    if not isinstance(raw_context, list) or len(raw_context) > _MAX_CONTEXT_ITEMS:
        raise WorkerError("invalid_request", "'context' must be a bounded list of strings.")
    context: list[str] = []
    for item in raw_context:
        if not isinstance(item, str):
            raise WorkerError("invalid_request", "'context' entries must be strings.")
        cleaned = item.strip()
        if not cleaned:
            continue
        if len(cleaned) > _MAX_CONTEXT_LENGTH or "\x00" in cleaned:
            raise WorkerError("invalid_request", "A context entry exceeds the limit.")
        context.append(cleaned)
    return context


def _validate_payload(payload: Any) -> dict[str, Any]:
    """Validate the request and return a normalized payload.

    The core service also enforces these limits; the worker repeats validation
    so a direct or malformed request cannot bypass them.
    """
    payload = _require_mapping(payload)

    max_columns = _require_int(
        payload, "max_columns", minimum=1, maximum=_MAX_COLUMNS_HARD_LIMIT
    )
    max_values = _require_int(
        payload, "max_values", minimum=1, maximum=_MAX_VALUES_HARD_LIMIT
    )
    max_text_length = _require_int(
        payload, "max_text_length", minimum=1, maximum=_MAX_TEXT_HARD_LIMIT
    )

    spacy_model = payload.get("spacy_model")
    if not isinstance(spacy_model, str) or not _MODEL_NAME_RE.fullmatch(spacy_model):
        raise WorkerError("invalid_request", "'spacy_model' is not a valid model name.")

    language = payload.get("language", "en")
    if language != "en":
        raise WorkerError("unsupported_language", "Only English ('en') is supported.")

    raw_entities = payload.get("entities")
    if not isinstance(raw_entities, list) or not raw_entities:
        raise WorkerError("invalid_request", "'entities' must be a non-empty list.")
    entities: list[str] = []
    for entity in raw_entities:
        if not isinstance(entity, str) or entity not in _ALLOWED_ENTITIES:
            raise WorkerError("invalid_request", "'entities' contains an unsupported entity.")
        if entity in entities:
            raise WorkerError("invalid_request", "'entities' must not contain duplicates.")
        entities.append(entity)
    entity_set = set(entities)

    raw_columns = payload.get("columns")
    if not isinstance(raw_columns, list) or not raw_columns:
        raise WorkerError("invalid_request", "'columns' must be a non-empty list.")
    if len(raw_columns) > max_columns:
        raise WorkerError("invalid_request", "'columns' exceeds the configured limit.")

    columns: list[dict[str, Any]] = []
    seen_indices: set[int] = set()
    total_values = 0
    for raw_column in raw_columns:
        if not isinstance(raw_column, dict):
            raise WorkerError("invalid_request", "Each column entry must be an object.")
        column_index = raw_column.get("column_index")
        if (
            isinstance(column_index, bool)
            or not isinstance(column_index, int)
            or not 0 <= column_index < max_columns
        ):
            raise WorkerError("invalid_request", "'column_index' is outside the supported range.")
        if column_index in seen_indices:
            raise WorkerError("invalid_request", "Duplicate 'column_index' value.")
        seen_indices.add(column_index)

        raw_values = raw_column.get("values")
        if not isinstance(raw_values, list) or not raw_values:
            raise WorkerError("invalid_request", "Each column requires a non-empty 'values' list.")
        total_values += len(raw_values)
        if total_values > max_values:
            raise WorkerError("invalid_request", "The PII payload exceeds the value limit.")
        values: list[str] = []
        for value in raw_values:
            if not isinstance(value, str):
                raise WorkerError("invalid_request", "PII values must be strings.")
            if len(value) > max_text_length:
                raise WorkerError("invalid_request", "A PII value exceeds the text length limit.")
            if "\x00" in value:
                raise WorkerError("invalid_request", "PII values must not contain NUL bytes.")
            values.append(value)

        columns.append(
            {
                "column_index": column_index,
                "context": _validate_context(raw_column.get("context")),
                "values": values,
            }
        )

    return {
        "max_columns": max_columns,
        "max_values": max_values,
        "max_text_length": max_text_length,
        "spacy_model": spacy_model,
        "language": language,
        "entities": entities,
        "entity_set": entity_set,
        "columns": columns,
    }


@lru_cache(maxsize=2)
def _create_analyzer(model_name: str):
    """Create the Presidio analyzer with explicit spaCy and Nepal recognizers."""
    try:
        import phonenumbers
        from presidio_analyzer import (
            AnalyzerEngine,
            EntityRecognizer,
            Pattern,
            PatternRecognizer,
            RecognizerRegistry,
            RecognizerResult,
        )
        from presidio_analyzer.context_aware_enhancers import LemmaContextAwareEnhancer
        from presidio_analyzer.nlp_engine import NlpEngineProvider
    except Exception as exc:
        raise WorkerError(
            "pii_engine_unavailable",
            "The PII analysis dependencies could not be imported "
            f"({exc.__class__.__name__}).",
        ) from exc

    class _NepalPhoneRecognizer(EntityRecognizer):
        """Validate Nepal phone candidates with libphonenumber's NP rules."""

        def __init__(self) -> None:
            super().__init__(
                supported_entities=["PHONE_NUMBER"],
                name="NepalPhoneRecognizer",
                supported_language="en",
                context=[],
            )

        def analyze(
            self,
            text: str,
            entities: list[str],
            nlp_artifacts: Any = None,
            regex_flags: int | None = None,
        ) -> list[Any]:
            if "PHONE_NUMBER" not in entities:
                return []
            results = []
            try:
                matches = phonenumbers.PhoneNumberMatcher(text, "NP")
                for match in matches:
                    if not phonenumbers.is_valid_number(match.number):
                        continue
                    if phonenumbers.region_code_for_number(match.number) != "NP":
                        continue
                    results.append(
                        RecognizerResult(
                            entity_type="PHONE_NUMBER",
                            start=match.start,
                            end=match.end,
                            score=0.9,
                        )
                    )
            except Exception:
                # A single malformed value must not leak or crash the run.
                return []
            return results

    class _NepalPanRecognizer(PatternRecognizer):
        """Context-gated nine-digit Nepal PAN recognizer (no checksum exists)."""

        def __init__(self) -> None:
            super().__init__(
                supported_entity="NP_PAN",
                name="NepalPanRecognizer",
                supported_language="en",
                patterns=[
                    Pattern(
                        name="nepal_pan_9_digits",
                        regex=r"(?<!\d)\d{9}(?!\d)",
                        score=0.4,
                    )
                ],
                context=list(_PAN_CONTEXT_WORDS),
            )

    nlp_configuration = {
        "nlp_engine_name": "spacy",
        "models": [{"lang_code": "en", "model_name": model_name}],
        "ner_model_configuration": {
            "model_to_presidio_entity_mapping": {
                "PER": "PERSON",
                "PERSON": "PERSON",
                "NORP": "NRP",
                "FAC": "LOCATION",
                "LOC": "LOCATION",
                "LOCATION": "LOCATION",
                "GPE": "LOCATION",
                "ORG": "ORGANIZATION",
                "ORGANIZATION": "ORGANIZATION",
                "DATE": "DATE_TIME",
                "TIME": "DATE_TIME",
            },
            "low_confidence_score_multiplier": 0.4,
            "low_score_entity_names": [],
            "labels_to_ignore": [
                "CARDINAL",
                "EVENT",
                "LANGUAGE",
                "LAW",
                "MONEY",
                "ORDINAL",
                "PERCENT",
                "PRODUCT",
                "QUANTITY",
                "WORK_OF_ART",
                "DATE_TIME",
                "NRP",
            ],
        },
    }

    try:
        nlp_engine = NlpEngineProvider(
            nlp_configuration=nlp_configuration
        ).create_engine()
        registry = RecognizerRegistry(supported_languages=["en"])
        registry.load_predefined_recognizers(languages=["en"], nlp_engine=nlp_engine)
        # Presidio's default PhoneRecognizer targets US/GB/etc. and accepts
        # generic ten-digit strings such as 1234567890. Replace it with the
        # reviewed Nepal recognizer so phone results are region-validated.
        registry.remove_recognizer("PhoneRecognizer")
        registry.add_recognizer(_NepalPhoneRecognizer())
        registry.add_recognizer(_NepalPanRecognizer())
        return AnalyzerEngine(
            registry=registry,
            nlp_engine=nlp_engine,
            supported_languages=["en"],
            context_aware_enhancer=LemmaContextAwareEnhancer(
                context_matching_mode="whole_word",
                context_prefix_count=5,
                context_suffix_count=2,
            ),
        )
    except Exception as exc:
        raise WorkerError(
            "pii_engine_unavailable",
            "The PII analysis engine could not be loaded "
            f"({exc.__class__.__name__}).",
        ) from exc


def _version_summary(model_name: str) -> dict[str, str | None]:
    model_package = model_name.replace("_", "-")
    return {
        "presidio_version": _package_version("presidio-analyzer"),
        "spacy_version": _package_version("spacy"),
        "spacy_model": model_name,
        "spacy_model_version": _package_version(model_package),
        "phonenumbers_version": _package_version("phonenumbers"),
        "python_version": platform.python_version(),
    }


def analyze_pii(payload: dict[str, Any]) -> dict[str, Any]:
    """Analyze submitted values and return aggregate entity counts per column."""
    normalized = _validate_payload(payload)
    analyzer = _create_analyzer(normalized["spacy_model"])
    entities = normalized["entities"]
    entity_set = normalized["entity_set"]
    columns_result: list[dict[str, Any]] = []
    detected_entity_types: set[str] = set()
    total_values = 0

    for column in normalized["columns"]:
        counts: dict[str, int] = defaultdict(int)
        context = column["context"] or None
        values = column["values"]
        total_values += len(values)
        for value in values:
            try:
                results = analyzer.analyze(
                    text=value,
                    language=normalized["language"],
                    entities=entities,
                    score_threshold=_SCORE_THRESHOLD,
                    context=context,
                )
            except Exception as exc:
                # Presidio/spaCy exception messages may include source text.
                raise WorkerError(
                    "pii_analysis_failed",
                    f"PII analysis failed ({exc.__class__.__name__}).",
                ) from exc
            seen: set[str] = set()
            for result in results or []:
                entity_type = getattr(result, "entity_type", None)
                if (
                    isinstance(entity_type, str)
                    and entity_type in entity_set
                    and entity_type not in seen
                ):
                    seen.add(entity_type)
                    counts[entity_type] += 1
        detections = [
            {"entity_type": entity_type, "match_count": count}
            for entity_type, count in sorted(counts.items())
            if count > 0
        ]
        detected_entity_types.update(item["entity_type"] for item in detections)
        columns_result.append(
            {
                "column_index": column["column_index"],
                "sample_size": len(values),
                "detections": detections,
            }
        )

    return {
        "columns": columns_result,
        "column_count": len(columns_result),
        "value_count": total_values,
        "detected_entity_types": sorted(detected_entity_types),
        "engine": _version_summary(normalized["spacy_model"]),
    }

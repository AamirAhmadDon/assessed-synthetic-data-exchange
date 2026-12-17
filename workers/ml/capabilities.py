"""Report installed worker packages without importing heavy dependencies."""

from __future__ import annotations

import importlib.metadata as metadata
import platform
import sys
from typing import Any

_PACKAGE_NAMES = (
    "numpy",
    "pandas",
    "scipy",
    "scikit-learn",
    "torch",
    "sdv",
    "ctgan",
    "copulas",
    "rdt",
    "sdmetrics",
    "presidio-analyzer",
    "spacy",
    "phonenumbers",
    "en-core-web-sm",
    "en-core-web-lg",
)

_SPACY_MODEL_PACKAGES = {
    "en_core_web_sm": "en-core-web-sm",
    "en_core_web_lg": "en-core-web-lg",
}


def _distribution_version(name: str) -> str | None:
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:
        return None


def collect_capabilities() -> dict[str, Any]:
    """Return installed package versions and supported worker commands."""
    packages = {name: _distribution_version(name) for name in _PACKAGE_NAMES}
    spacy_models = {
        model: _distribution_version(distribution)
        for model, distribution in _SPACY_MODEL_PACKAGES.items()
    }
    return {
        "python_version": platform.python_version(),
        "python_implementation": platform.python_implementation(),
        "platform": platform.platform(),
        "executable": sys.executable,
        "protocol_version": 1,
        "commands": ["capabilities", "evaluate", "generate", "pii"],
        "packages": packages,
        "spacy_models": spacy_models,
    }

"""
Django settings for the ASDE backend.

Configuration is loaded from environment variables. A local ``.env`` file is
supported for development, but it is never committed. See ``.env.example`` for
the available settings.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def env_bool(name: str, default: bool = False) -> bool:
    """Read a boolean environment variable using common truthy values."""
    raw = os.getenv(name)
    if raw is None:
        return default
    value = raw.strip().lower()
    if value in {"1", "true", "yes", "on"}:
        return True
    if value in {"0", "false", "no", "off"}:
        return False
    raise ImproperlyConfigured(f"{name} must be a boolean value, got {raw!r}.")


def env_int(name: str, default: int) -> int:
    """Read an integer environment variable with a clear error message."""
    raw = os.getenv(name)
    if raw is None:
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise ImproperlyConfigured(f"{name} must be an integer, got {raw!r}.") from exc


def env_list(name: str, default: str = "") -> list[str]:
    """Read a comma-separated environment variable."""
    raw = os.getenv(name, default)
    return [item.strip() for item in raw.split(",") if item.strip()]


def env_path(name: str, default: Path) -> Path:
    """Read a filesystem path, resolving relative values against the project root."""
    raw = os.getenv(name)
    if not raw:
        return default
    path = Path(raw).expanduser()
    if not path.is_absolute():
        path = BASE_DIR / path
    return path.resolve()


SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "").strip()
if not SECRET_KEY:
    raise ImproperlyConfigured(
        "DJANGO_SECRET_KEY is not set. Copy .env.example to .env and provide a "
        "long random value, or set the variable in the environment."
    )

DEBUG = env_bool("DJANGO_DEBUG", False)
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,testserver")
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS")

# ---------------------------------------------------------------------------
# Applications
# ---------------------------------------------------------------------------
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "rest_framework.authtoken",
    "drf_spectacular",
    "apps.accounts",
    "apps.datasets",
    "apps.evaluation",
    "apps.exchange",
    "apps.profiling",
    "apps.synthesis",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

# ---------------------------------------------------------------------------
# Database (PostgreSQL with Psycopg 3)
# ---------------------------------------------------------------------------
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.getenv("POSTGRES_DB", "asde"),
        "USER": os.getenv("POSTGRES_USER", "asde"),
        "PASSWORD": os.getenv("POSTGRES_PASSWORD", ""),
        "HOST": os.getenv("POSTGRES_HOST", "localhost"),
        "PORT": os.getenv("POSTGRES_PORT", "5432"),
        "CONN_MAX_AGE": env_int("POSTGRES_CONN_MAX_AGE", 60),
        "OPTIONS": {
            "connect_timeout": env_int("POSTGRES_CONNECT_TIMEOUT", 5),
        },
    }
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# ---------------------------------------------------------------------------
# REST framework and OpenAPI
# ---------------------------------------------------------------------------
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.TokenAuthentication",
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_PAGINATION_CLASS": "config.pagination.StandardResultsSetPagination",
    "PAGE_SIZE": 20,
    "DEFAULT_PARSER_CLASSES": [
        "rest_framework.parsers.JSONParser",
        "rest_framework.parsers.FormParser",
        "rest_framework.parsers.MultiPartParser",
    ],
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
    ]
    + (["rest_framework.renderers.BrowsableAPIRenderer"] if DEBUG else []),
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "TEST_REQUEST_DEFAULT_FORMAT": "json",
}

SPECTACULAR_SETTINGS = {
    "TITLE": "ASDE API",
    "DESCRIPTION": (
        "Assessed Synthetic Data Exchange — Sprint 1–3B backend. "
        "Upload, validate and profile tabular CSV datasets, generate synthetic "
        "tabular data through the isolated ML worker, evaluate privacy and "
        "utility, and manage a controlled synthetic-dataset exchange workflow "
        "with secure delivery, persistent audit history and evaluation report "
        "retrieval. Authentication uses DRF token authentication (preferred "
        "for API clients) or session authentication with CSRF protection."
    ),
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "SERVE_PERMISSIONS": ["rest_framework.permissions.AllowAny"],
    "COMPONENT_SPLIT_REQUEST": True,
    "SCHEMA_PATH_PREFIX": r"/api/v1",
    "TAGS": [
        {"name": "accounts", "description": "Registration, login and user profile."},
        {"name": "datasets", "description": "CSV upload and dataset metadata."},
        {"name": "profiling", "description": "Statistical and sensitive-data profiling."},
        {
            "name": "synthesis",
            "description": "Synthetic tabular data generation through the isolated ML worker.",
        },
        {
            "name": "evaluation",
            "description": "Privacy and utility evaluation of synthetic datasets.",
        },
        {
            "name": "exchange",
            "description": (
                "Exchange requests, secure approved download delivery, "
                "persistent audit history and authorized evaluation reports."
            ),
        },
    ],
}

# ---------------------------------------------------------------------------
# Internationalisation and static files
# ---------------------------------------------------------------------------
LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

MEDIA_URL = "/media/"
MEDIA_ROOT = env_path("DJANGO_MEDIA_ROOT", BASE_DIR / "media")

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}

# ---------------------------------------------------------------------------
# Upload and profiling limits
# ---------------------------------------------------------------------------
FILE_UPLOAD_MAX_MEMORY_SIZE = env_int("DJANGO_FILE_UPLOAD_MAX_MEMORY_SIZE", 2_621_440)
DATA_UPLOAD_MAX_MEMORY_SIZE = env_int("DJANGO_DATA_UPLOAD_MAX_MEMORY_SIZE", 2_621_440)
DATA_UPLOAD_MAX_NUMBER_FILES = env_int("DJANGO_DATA_UPLOAD_MAX_NUMBER_FILES", 1)

ASDE_MAX_UPLOAD_SIZE_BYTES = env_int("ASDE_MAX_UPLOAD_SIZE_BYTES", 25 * 1024 * 1024)
ASDE_MAX_DATASET_RECORDS = env_int("ASDE_MAX_DATASET_RECORDS", 250_000)
ASDE_MAX_DATASET_COLUMNS = env_int("ASDE_MAX_DATASET_COLUMNS", 200)
ASDE_MAX_DATASET_CELLS = env_int("ASDE_MAX_DATASET_CELLS", 10_000_000)
ASDE_SCHEMA_SAMPLE_ROWS = env_int("ASDE_SCHEMA_SAMPLE_ROWS", 10_000)
ASDE_PROFILE_TOP_VALUES = env_int("ASDE_PROFILE_TOP_VALUES", 5)
ASDE_SENSITIVE_VALUE_SAMPLE_SIZE = env_int("ASDE_SENSITIVE_VALUE_SAMPLE_SIZE", 100)
ASDE_ENABLE_PRESIDIO = env_bool("ASDE_ENABLE_PRESIDIO", True)
# Worker-based PII detection. Values are analysed in one bounded batch per
# profiling run; the regex and column-name layers remain available as fallback.
ASDE_PII_WORKER_TIMEOUT_SECONDS = env_int("ASDE_PII_WORKER_TIMEOUT_SECONDS", 120)
ASDE_PII_WORKER_MAX_VALUES = env_int("ASDE_PII_WORKER_MAX_VALUES", 2_000)
ASDE_PII_WORKER_COLUMN_SAMPLE_SIZE = env_int(
    "ASDE_PII_WORKER_COLUMN_SAMPLE_SIZE", 20
)
ASDE_PII_WORKER_MAX_TEXT_LENGTH = env_int("ASDE_PII_WORKER_MAX_TEXT_LENGTH", 1_000)
ASDE_PII_FALLBACK_TO_REGEX = env_bool("ASDE_PII_FALLBACK_TO_REGEX", True)

# Synthetic generation limits. CTGAN is intentionally bounded for synchronous
# execution; larger jobs belong to a later asynchronous workflow.
ASDE_SYNTHESIS_TIMEOUT_SECONDS = env_int("ASDE_SYNTHESIS_TIMEOUT_SECONDS", 600)
ASDE_SYNTHESIS_MAX_ROWS = env_int("ASDE_SYNTHESIS_MAX_ROWS", 50_000)
ASDE_SYNTHESIS_MAX_TRAINING_ROWS = env_int(
    "ASDE_SYNTHESIS_MAX_TRAINING_ROWS", 10_000
)
ASDE_SYNTHESIS_MAX_INPUT_BYTES = env_int(
    "ASDE_SYNTHESIS_MAX_INPUT_BYTES", 25 * 1024 * 1024
)
ASDE_SYNTHESIS_MAX_OUTPUT_BYTES = env_int(
    "ASDE_SYNTHESIS_MAX_OUTPUT_BYTES", 50 * 1024 * 1024
)
ASDE_SYNTHESIS_CTGAN_DEFAULT_EPOCHS = env_int(
    "ASDE_SYNTHESIS_CTGAN_DEFAULT_EPOCHS", 100
)
ASDE_SYNTHESIS_CTGAN_MAX_EPOCHS = env_int("ASDE_SYNTHESIS_CTGAN_MAX_EPOCHS", 300)
ASDE_SYNTHESIS_CTGAN_DEFAULT_BATCH_SIZE = env_int(
    "ASDE_SYNTHESIS_CTGAN_DEFAULT_BATCH_SIZE", 500
)
ASDE_SYNTHESIS_CTGAN_MIN_BATCH_SIZE = env_int(
    "ASDE_SYNTHESIS_CTGAN_MIN_BATCH_SIZE", 10
)
ASDE_SYNTHESIS_CTGAN_MAX_BATCH_SIZE = env_int(
    "ASDE_SYNTHESIS_CTGAN_MAX_BATCH_SIZE", 1_000
)
ASDE_SYNTHESIS_MIN_CTGAN_ROWS = env_int("ASDE_SYNTHESIS_MIN_CTGAN_ROWS", 2)

# Privacy and utility evaluation limits. Evaluation is synchronous and bounded;
# larger datasets are truncated/subsampled with recorded warnings.
ASDE_EVALUATION_TIMEOUT_SECONDS = env_int(
    "ASDE_EVALUATION_TIMEOUT_SECONDS", 300
)
ASDE_EVALUATION_MAX_INPUT_BYTES = env_int(
    "ASDE_EVALUATION_MAX_INPUT_BYTES", 25 * 1024 * 1024
)
ASDE_EVALUATION_MAX_ROWS = env_int("ASDE_EVALUATION_MAX_ROWS", 50_000)
ASDE_EVALUATION_TSTR_MAX_ROWS = env_int(
    "ASDE_EVALUATION_TSTR_MAX_ROWS", 10_000
)
ASDE_EVALUATION_MIA_MAX_ROWS = env_int("ASDE_EVALUATION_MIA_MAX_ROWS", 5_000)
ASDE_EVALUATION_DCR_MAX_ROWS = env_int("ASDE_EVALUATION_DCR_MAX_ROWS", 1_000)

# Isolated Python 3.12 ML/NLP worker environment. SDV and Presidio cannot be
# installed into the Python 3.15 core `.venv`; see requirements-ml.txt.
ASDE_ML_WORKER_PYTHON = env_path(
    "ASDE_ML_WORKER_PYTHON",
    BASE_DIR / ".venv-ml" / "Scripts" / "python.exe",
)
ASDE_ML_WORKER_TIMEOUT_SECONDS = env_int("ASDE_ML_WORKER_TIMEOUT_SECONDS", 120)
ASDE_ML_WORKER_MAX_REQUEST_BYTES = env_int(
    "ASDE_ML_WORKER_MAX_REQUEST_BYTES", 10 * 1024 * 1024
)
ASDE_ML_WORKER_MAX_RESPONSE_BYTES = env_int(
    "ASDE_ML_WORKER_MAX_RESPONSE_BYTES", 10 * 1024 * 1024
)
ASDE_PRESIDIO_SPACY_MODEL = (
    os.getenv("ASDE_PRESIDIO_SPACY_MODEL", "en_core_web_sm").strip()
    or "en_core_web_sm"
)

# Column classification rules. These are intentionally configurable: they
# are heuristics for manual review, not a guarantee of anonymity.
DEFAULT_SENSITIVE_COLUMN_RULES = {
    "direct_identifier": [
        "name",
        "full name",
        "fullname",
        "first name",
        "last name",
        "surname",
        "email",
        "e-mail",
        "phone",
        "telephone",
        "mobile",
        "ssn",
        "social security",
        "passport",
        "national id",
        "driver license",
        "driving licence",
        "address",
        "street",
        "postcode",
        "zip",
        "ip address",
        "customer id",
        "patient id",
        "user id",
        "account number",
        "credit card",
    ],
    "quasi_identifier": [
        "age",
        "date of birth",
        "dob",
        "birth date",
        "gender",
        "sex",
        "race",
        "ethnicity",
        "marital status",
        "city",
        "state",
        "country",
        "region",
        "occupation",
        "education",
        "employment",
        "workclass",
        "relationship",
        "hours per week",
    ],
    "sensitive_attribute": [
        "income",
        "salary",
        "wage",
        "diagnosis",
        "medical",
        "health",
        "religion",
        "political",
        "sexual",
        "criminal",
    ],
}

_rules_json = os.getenv("ASDE_SENSITIVE_COLUMN_RULES_JSON")
if _rules_json:
    try:
        parsed_rules = json.loads(_rules_json)
    except json.JSONDecodeError as exc:
        raise ImproperlyConfigured(
            "ASDE_SENSITIVE_COLUMN_RULES_JSON must contain valid JSON."
        ) from exc
    if not isinstance(parsed_rules, dict) or not all(
        isinstance(value, list) for value in parsed_rules.values()
    ):
        raise ImproperlyConfigured(
            "ASDE_SENSITIVE_COLUMN_RULES_JSON must be an object whose values are arrays."
        )
    ASDE_SENSITIVE_COLUMN_RULES = {
        key: [str(item) for item in values] for key, values in parsed_rules.items()
    }
else:
    ASDE_SENSITIVE_COLUMN_RULES = DEFAULT_SENSITIVE_COLUMN_RULES

# ---------------------------------------------------------------------------
# Security settings
# ---------------------------------------------------------------------------
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
# DRF session clients must be able to read the CSRF token from the cookie.
CSRF_COOKIE_HTTPONLY = False

# These are opt-in so that a fresh local checkout works over plain HTTP. Enable
# them when the backend is served through HTTPS.
SECURE_SSL_REDIRECT = env_bool("DJANGO_SECURE_SSL_REDIRECT", False)
SESSION_COOKIE_SECURE = env_bool("DJANGO_SESSION_COOKIE_SECURE", False)
CSRF_COOKIE_SECURE = env_bool("DJANGO_CSRF_COOKIE_SECURE", False)
SECURE_HSTS_SECONDS = env_int("DJANGO_SECURE_HSTS_SECONDS", 0)
SECURE_HSTS_INCLUDE_SUBDOMAINS = env_bool("DJANGO_SECURE_HSTS_INCLUDE_SUBDOMAINS", False)
SECURE_HSTS_PRELOAD = env_bool("DJANGO_SECURE_HSTS_PRELOAD", False)
if env_bool("DJANGO_TRUST_PROXY_SSL_HEADER", False):
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# CORS is intentionally not enabled: Sprint 1 has no browser frontend. When a
# frontend is introduced, add django-cors-headers with an explicit allow-list.

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "verbose": {
            "format": "{levelname} {asctime} {name} {message}",
            "style": "{",
        }
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "verbose",
        }
    },
    "root": {
        "handlers": ["console"],
        "level": os.getenv("DJANGO_LOG_LEVEL", "INFO"),
    },
    "loggers": {
        "django.request": {
            "handlers": ["console"],
            "level": "WARNING",
            "propagate": False,
        },
        "apps": {
            "handlers": ["console"],
            "level": os.getenv("ASDE_LOG_LEVEL", "INFO"),
            "propagate": False,
        },
    },
}

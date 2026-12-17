"""Shared helpers for Sprint 3B exchange delivery and audit tests."""

from __future__ import annotations

import hashlib

from django.core.files.base import ContentFile
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from apps.datasets.models import Dataset
from apps.evaluation.models import EvaluationJob
from apps.exchange.models import ExchangeRequest
from apps.exchange.services.requests import (
    approve_exchange_request,
    create_exchange_request,
)
from apps.synthesis.models import SyntheticDataset
from tests.conftest import VALID_CSV

BASE_URL = "/api/v1/exchange/requests/"
HISTORY_URL = "/api/v1/exchange/history/"
AUDIT_URL = "/api/v1/exchange/audit-events/"


def client_for(user) -> APIClient:
    client = APIClient()
    token, _ = Token.objects.get_or_create(user=user)
    client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
    return client


def request_url(request_id) -> str:
    return f"{BASE_URL}{request_id}/"


def action_url(request_id, action: str) -> str:
    return f"{BASE_URL}{request_id}/{action}/"


def create_synthetic(
    dataset,
    *,
    name: str = "Synthetic exchange dataset",
    content: bytes = VALID_CSV,
    row_count: int = 2,
    column_count: int | None = None,
) -> SyntheticDataset:
    return SyntheticDataset.objects.create(
        source_dataset=dataset,
        name=name,
        model_type=SyntheticDataset.ModelType.GAUSSIAN_COPULA,
        random_seed=42,
        generation_config={},
        generation_metadata={},
        schema=dataset.schema,
        row_count=row_count,
        column_count=column_count if column_count is not None else len(dataset.schema),
        file=ContentFile(content, name="synthetic.csv"),
        file_size=len(content),
        checksum_sha256=hashlib.sha256(content).hexdigest(),
    )


def create_pending(
    requester,
    synthetic: SyntheticDataset,
    *,
    justification: str = "Research use",
) -> ExchangeRequest:
    return create_exchange_request(
        requester=requester,
        synthetic_dataset_id=synthetic.id,
        justification=justification,
    )


def create_approved(requester, synthetic, *, approver, justification="Research use"):
    exchange = create_pending(requester, synthetic, justification=justification)
    return approve_exchange_request(request_id=exchange.id, actor=approver)


def create_valid_dataset(
    owner,
    *,
    name: str = "Source",
    content: bytes = VALID_CSV,
) -> Dataset:
    return Dataset.objects.create(
        owner=owner,
        name=name,
        original_filename="source.csv",
        file=ContentFile(content, name="source.csv"),
        file_size=len(content),
        checksum_sha256=hashlib.sha256(content).hexdigest(),
        record_count=2,
        column_count=3,
        schema=[
            {"name": "name", "position": 0, "inferred_type": "categorical", "nullable": False},
            {"name": "age", "position": 1, "inferred_type": "integer", "nullable": False},
            {"name": "city", "position": 2, "inferred_type": "categorical", "nullable": False},
        ],
        status=Dataset.Status.VALIDATED,
    )


def create_evaluation(
    synthetic: SyntheticDataset,
    *,
    status: str = EvaluationJob.Status.COMPLETED,
    completed_at=None,
    duration_ms: int = 321,
    marker: str = "evaluation-one",
    metrics: dict | None = None,
    configuration: dict | None = None,
    metadata: dict | None = None,
    failure_message: str = "",
) -> EvaluationJob:
    if status == EvaluationJob.Status.COMPLETED and completed_at is None:
        completed_at = timezone.now()
    if metrics is None:
        metrics = {
            "summary": {
                "column_count": synthetic.column_count,
                "marker": marker,
            },
            "statistical_utility": {"score": 0.91, "mean_missing_rate_difference": 0.0},
            "tstr": {"status": "not_configured", "reason": "not_configured", "metrics": None},
            "mia": {
                "status": "completed",
                "method": "distinguishability_logistic_regression",
                "attack_auc": 0.52,
            },
            "dcr": {
                "status": "completed",
                "method": "euclidean_scaled",
                "mean_distance": 0.25,
            },
            "limitations": ["Empirical baseline only, not a formal anonymity guarantee."],
        }
    if configuration is None:
        configuration = {
            "target_column": None,
            "task_type": None,
            "random_seed": 42,
            "limits": {"max_rows": 1000},
        }
    if metadata is None:
        metadata = {
            "worker": {"version": "0.4.0", "protocol_version": 1, "duration_ms": 100},
            "engine": {
                "python_version": "3.12.10",
                "pandas_version": "1.5.3",
                "numpy_version": "1.26.4",
                "sklearn_version": "1.3.2",
            },
            "warnings": [],
            "source": {
                "checksum_sha256": "a" * 64,
                "checksum_configured": True,
                "checksum_verified": True,
                "size_bytes": 100,
            },
            "synthetic": {
                "checksum_sha256": "b" * 64,
                "checksum_configured": True,
                "checksum_verified": True,
                "size_bytes": 100,
            },
        }
    return EvaluationJob.objects.create(
        owner=synthetic.source_dataset.owner,
        source_dataset=synthetic.source_dataset,
        synthetic_dataset=synthetic,
        status=status,
        configuration=configuration,
        metrics=metrics if status == EvaluationJob.Status.COMPLETED else {},
        metadata=metadata if status == EvaluationJob.Status.COMPLETED else {},
        failure_code="evaluation_failed" if status == EvaluationJob.Status.FAILED else "",
        failure_message=failure_message if status == EvaluationJob.Status.FAILED else "",
        completed_at=completed_at,
        duration_ms=duration_ms,
    )

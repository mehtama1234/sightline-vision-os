"""Offline tests for trusted, fail-closed GPU job budget preflight."""

from decimal import Decimal
from uuid import UUID

import pytest
from pydantic import ValidationError

from packages.workers.job_contract import (
    GpuCostQuote,
    GpuJobSpec,
    TrustedTenantBudget,
    evaluate_gpu_admission,
)


def _job(tenant: str = "tenant-from-trusted-principal") -> GpuJobSpec:
    return GpuJobSpec(
        job_id=UUID("45a65aa0-c52a-4f6d-b210-c891bbfc44b9"),
        idempotency_key="capture-" + "a" * 32,
        tenant_principal_id=tenant,
        pool="geometry",
        input_sha256="a" * 64,
        model_version="geometry-v3",
        params_sha256="b" * 64,
        max_attempts=2,
    )


def _quote(cost: str = "0.24") -> GpuCostQuote:
    return GpuCostQuote(
        rate_card_version="gpu-rates-2026-12",
        rate_card_sha256="c" * 64,
        estimated_gpu_seconds=Decimal("12.5"),
        estimated_cost_usd=Decimal(cost),
    )


def _budget(**overrides: object) -> TrustedTenantBudget:
    values: dict[str, object] = {
        "tenant_principal_id": "tenant-from-trusted-principal",
        "policy_revision": "tenant-budget-v7",
        "per_job_limit_usd": Decimal("1.00"),
        "daily_remaining_usd": Decimal("5.00"),
        "max_active_jobs": 3,
        "active_jobs": 1,
    }
    values.update(overrides)
    return TrustedTenantBudget.model_validate(values)


def test_gpu_admission_accepts_within_server_budget_and_records_rate_revisions() -> None:
    decision = evaluate_gpu_admission(_job(), _quote(), _budget())

    assert decision.accepted is True
    assert decision.reason == "accepted"
    assert decision.estimated_cost_usd == Decimal("0.24")
    assert decision.estimated_gpu_seconds == Decimal("12.5")
    assert decision.rate_card_version == "gpu-rates-2026-12"
    assert decision.budget_policy_revision == "tenant-budget-v7"


@pytest.mark.parametrize(
    ("quote", "budget", "reason"),
    [
        (_quote(), _budget(tenant_principal_id="other-tenant"), "tenant_mismatch"),
        (_quote("1.01"), _budget(), "per_job_limit_exceeded"),
        (
            _quote("5.01"),
            _budget(
                per_job_limit_usd=Decimal("10.00"),
                daily_remaining_usd=Decimal("5.00"),
            ),
            "daily_budget_exceeded",
        ),
        (_quote(), _budget(active_jobs=3, max_active_jobs=3), "concurrency_limit_reached"),
    ],
)
def test_gpu_admission_rejects_each_exhausted_or_mismatched_limit(
    quote: GpuCostQuote,
    budget: TrustedTenantBudget,
    reason: str,
) -> None:
    decision = evaluate_gpu_admission(_job(), quote, budget)

    assert decision.accepted is False
    assert decision.reason == reason


def test_gpu_job_contract_rejects_invalid_digest_and_unbounded_retry_policy() -> None:
    with pytest.raises(ValidationError):
        GpuJobSpec(
            job_id=UUID("45a65aa0-c52a-4f6d-b210-c891bbfc44b9"),
            idempotency_key="capture-1",
            tenant_principal_id="tenant-from-trusted-principal",
            pool="geometry",
            input_sha256="not-a-digest",
            model_version="geometry-v3",
            params_sha256="b" * 64,
            max_attempts=4,
        )

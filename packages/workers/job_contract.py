"""Typed, deterministic preflight contract for a future durable GPU job queue.

These models are internal control-plane values. ``tenant_principal_id``, the budget
snapshot, and the rate-card quote must come from trusted server-side identity and
pricing components; none may be accepted from an untrusted request body.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from packages.core.models import SHA256Str, WorkerPool


class GpuJobSpec(BaseModel):
    """Immutable, content-addressed description of one requested GPU job."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    job_id: UUID
    idempotency_key: str = Field(min_length=1, max_length=128)
    tenant_principal_id: str = Field(min_length=1, max_length=128)
    pool: WorkerPool
    input_sha256: SHA256Str
    model_version: str = Field(min_length=2, max_length=128)
    params_sha256: SHA256Str
    max_attempts: int = Field(ge=1, le=3)


class GpuCostQuote(BaseModel):
    """Server-priced estimate tied to an immutable rate-card revision."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    rate_card_version: str = Field(min_length=1, max_length=128)
    rate_card_sha256: SHA256Str
    estimated_gpu_seconds: Decimal = Field(gt=0, max_digits=18, decimal_places=6)
    estimated_cost_usd: Decimal = Field(ge=0, max_digits=18, decimal_places=8)


class TrustedTenantBudget(BaseModel):
    """Server-resolved budget snapshot, never a client-selected tenant policy."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    tenant_principal_id: str = Field(min_length=1, max_length=128)
    policy_revision: str = Field(min_length=1, max_length=128)
    per_job_limit_usd: Decimal = Field(ge=0, max_digits=18, decimal_places=8)
    daily_remaining_usd: Decimal = Field(ge=0, max_digits=18, decimal_places=8)
    max_active_jobs: int = Field(ge=1, le=100_000)
    active_jobs: int = Field(ge=0, le=100_000)


AdmissionReason = Literal[
    "accepted",
    "tenant_mismatch",
    "per_job_limit_exceeded",
    "daily_budget_exceeded",
    "concurrency_limit_reached",
]


class GpuAdmissionDecision(BaseModel):
    """Auditable preflight outcome; it does not enqueue or spend budget."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    job_id: UUID
    accepted: bool
    reason: AdmissionReason
    estimated_gpu_seconds: Decimal
    estimated_cost_usd: Decimal
    rate_card_version: str
    rate_card_sha256: SHA256Str
    budget_policy_revision: str


def evaluate_gpu_admission(
    job: GpuJobSpec,
    quote: GpuCostQuote,
    budget: TrustedTenantBudget,
) -> GpuAdmissionDecision:
    """Evaluate quota and price limits without dispatching or mutating state.

    This pure preflight can be shared by later Modal/Ray adapters. Queue durability,
    authenticated tenant resolution, reservations, settlement, cancellation, and
    telemetry remain responsibilities of the not-yet-implemented control plane.
    """

    reason: AdmissionReason = "accepted"
    if job.tenant_principal_id != budget.tenant_principal_id:
        reason = "tenant_mismatch"
    elif quote.estimated_cost_usd > budget.per_job_limit_usd:
        reason = "per_job_limit_exceeded"
    elif quote.estimated_cost_usd > budget.daily_remaining_usd:
        reason = "daily_budget_exceeded"
    elif budget.active_jobs >= budget.max_active_jobs:
        reason = "concurrency_limit_reached"

    return GpuAdmissionDecision(
        job_id=job.job_id,
        accepted=reason == "accepted",
        reason=reason,
        estimated_gpu_seconds=quote.estimated_gpu_seconds,
        estimated_cost_usd=quote.estimated_cost_usd,
        rate_card_version=quote.rate_card_version,
        rate_card_sha256=quote.rate_card_sha256,
        budget_policy_revision=budget.policy_revision,
    )

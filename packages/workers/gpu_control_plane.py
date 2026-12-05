"""Server-configured admission and job operations for the GPU control plane.

No endpoint in this module dispatches provider work. GPU jobs remain inert durable
records until an independently reviewed worker adapter is attached.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import os
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from math import ceil
from typing import Literal
from uuid import NAMESPACE_URL, UUID, uuid5

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from packages.core.models import SHA256Str, WorkerPool
from packages.core.service_identity import ServicePrincipalRegistry, VerifiedServicePrincipal
from packages.workers.cost_settlement import (
    GpuCostSettlementReceipt,
    GpuCostSettlementRecord,
    verify_provider_settlement,
)
from packages.workers.job_contract import GpuCostQuote, GpuJobSpec
from packages.workers.postgres_job_ledger import PostgresGpuJobLedger
from packages.workers.sqlite_job_ledger import (
    GpuJobEvent,
    GpuJobReservation,
    SqliteGpuJobLedger,
    TenantBudgetPolicy,
)

GPU_SUBMIT_CAPABILITIES = frozenset(
    {"gpu:jobs:submit", "gpu:jobs:read", "gpu:jobs:cancel"}
)
GPU_WORK_CAPABILITY = "gpu:jobs:work"


class GpuJobSubmissionRequest(BaseModel):
    """Caller-controlled workload description, with identity and price excluded."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    pool: WorkerPool
    input_sha256: SHA256Str
    model_version: str = Field(min_length=2, max_length=128)
    params_sha256: SHA256Str
    max_attempts: int = Field(default=2, ge=1, le=3)


class GpuLeaseClaimRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    lease_seconds: int = Field(default=60, ge=1, le=3600)


class GpuAttemptFinishRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    lease_token: UUID
    succeeded: bool


class GpuLeaseCheckRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    lease_token: UUID


class GpuLeaseCheckResponse(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    active: bool


class GpuJobPageCursor(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    created_at: datetime
    job_id: UUID
    tenant_principal_id: str = Field(min_length=1, max_length=128)

    @field_validator("created_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("GPU job cursor timestamp must include a timezone.")
        return value


class GpuJobPage(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    jobs: tuple[GpuJobReservation, ...]
    next_cursor: str | None


class GpuJobTelemetry(BaseModel):
    """Tenant-scoped operational summary over the newest bounded job sample."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["gpu-job-telemetry.v1"]
    tenant_principal_id: str = Field(min_length=1, max_length=128)
    sampled_at: datetime
    sample_limit: int = Field(ge=1, le=100)
    jobs_sampled: int = Field(ge=0)
    queued_jobs: int = Field(ge=0)
    rejected_jobs: int = Field(ge=0)
    leased_jobs: int = Field(ge=0)
    succeeded_jobs: int = Field(ge=0)
    failed_jobs: int = Field(ge=0)
    cancelled_jobs: int = Field(ge=0)
    attempts_started: int = Field(ge=0)
    retries: int = Field(ge=0)
    estimated_reserved_cost_usd: Decimal = Field(ge=0, max_digits=18, decimal_places=8)
    provider_settled_attempts: int = Field(ge=0)
    provider_reported_actual_cost_usd: Decimal = Field(ge=0, max_digits=18, decimal_places=8)
    first_queue_wait_p50_seconds: float | None = Field(default=None, ge=0)
    first_queue_wait_p95_seconds: float | None = Field(default=None, ge=0)
    first_attempt_p50_seconds: float | None = Field(default=None, ge=0)
    first_attempt_p95_seconds: float | None = Field(default=None, ge=0)


class GpuProviderKeyNotConfigured(RuntimeError):
    """No trusted provider signing key is provisioned for settlement verification."""


class GpuModelRate(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    pool: WorkerPool
    estimated_gpu_seconds: Decimal = Field(gt=0, max_digits=18, decimal_places=6)
    estimated_cost_usd: Decimal = Field(ge=0, max_digits=18, decimal_places=8)


class GpuRateCard(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    version: str = Field(min_length=1, max_length=128)
    sha256: SHA256Str
    models: dict[str, GpuModelRate] = Field(min_length=1)

    @field_validator("models")
    @classmethod
    def validate_model_keys(cls, value: dict[str, GpuModelRate]) -> dict[str, GpuModelRate]:
        if any(not key or len(key) > 128 or key.strip() != key for key in value):
            raise ValueError("Rate-card model keys must be stable version strings.")
        return value

    def verify_digest(self) -> None:
        material = {
            "version": self.version,
            "models": {key: value.model_dump(mode="json") for key, value in self.models.items()},
        }
        canonical = json.dumps(material, sort_keys=True, separators=(",", ":"))
        expected = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        if self.sha256 != expected:
            raise ValueError("GPU rate-card digest does not match its canonical contents.")


@dataclass(frozen=True)
class GpuControlPlaneConfiguration:
    registry: ServicePrincipalRegistry
    budgets: tuple[TenantBudgetPolicy, ...]
    rate_card: GpuRateCard
    provider_public_keys: dict[tuple[str, str], bytes] = field(default_factory=dict)


def load_gpu_control_plane_configuration() -> GpuControlPlaneConfiguration | None:
    """Parse complete server configuration, returning None when fully disabled."""
    env_names = (
        "SIGHTLINE_GPU_SERVICE_CREDENTIALS",
        "SIGHTLINE_GPU_TENANT_BUDGETS",
        "SIGHTLINE_GPU_RATE_CARD",
    )
    raw = {name: os.environ.get(name, "").strip() for name in env_names}
    if not any(raw.values()):
        return None
    if any(not value for value in raw.values()):
        missing = [name for name, value in raw.items() if not value]
        raise RuntimeError("GPU control plane requires complete server config: " + ", ".join(missing))
    try:
        registry = ServicePrincipalRegistry.from_json(raw[env_names[0]])
        budget_json = json.loads(raw[env_names[1]])
        if not isinstance(budget_json, list) or not budget_json:
            raise ValueError("GPU tenant budgets must be a non-empty JSON array.")
        budgets = tuple(TenantBudgetPolicy.model_validate(row) for row in budget_json)
        rate_card = GpuRateCard.model_validate_json(raw[env_names[2]])
        rate_card.verify_digest()
    except (ValueError, json.JSONDecodeError) as exc:
        raise RuntimeError("GPU control-plane server configuration is invalid.") from exc

    budget_ids = [policy.tenant_principal_id for policy in budgets]
    if len(set(budget_ids)) != len(budget_ids):
        raise RuntimeError("GPU control-plane tenant budget principals must be unique.")
    budget_set = set(budget_ids)
    has_submitter = False
    has_worker = False
    for binding in registry.bindings:
        capabilities = binding.capabilities
        has_submit_capability = bool(capabilities & GPU_SUBMIT_CAPABILITIES)
        if has_submit_capability and (
            not GPU_SUBMIT_CAPABILITIES.issubset(capabilities)
            or binding.tenant_principal_id not in budget_set
        ):
            raise RuntimeError("GPU submitter must have submit/read/cancel scopes and a configured tenant budget.")
        if GPU_WORK_CAPABILITY in capabilities:
            if (
                has_submit_capability
                or binding.tenant_principal_id is not None
                or not binding.worker_pools
            ):
                raise RuntimeError(
                    "GPU worker credentials must be pool-scoped and separate from tenant submitter identities."
                )
            has_worker = True
        elif binding.worker_pools:
            raise RuntimeError("Only GPU worker credentials may declare worker pools.")
        if has_submit_capability:
            has_submitter = True
        unknown = capabilities - GPU_SUBMIT_CAPABILITIES - {GPU_WORK_CAPABILITY}
        if unknown:
            raise RuntimeError("GPU service bindings include unsupported capabilities.")
    if not has_submitter or not has_worker:
        raise RuntimeError("GPU control plane requires at least one tenant submitter and one worker identity.")
    configured_tenants = {
        binding.tenant_principal_id
        for binding in registry.bindings
        if binding.capabilities & GPU_SUBMIT_CAPABILITIES
    }
    if configured_tenants != budget_set:
        raise RuntimeError("GPU budget policies must exactly match configured submitter tenants.")
    configured_worker_pools = {
        pool
        for binding in registry.bindings
        if GPU_WORK_CAPABILITY in binding.capabilities
        for pool in binding.worker_pools
    }
    rate_card_pools = {model.pool for model in rate_card.models.values()}
    if not rate_card_pools.issubset(configured_worker_pools):
        raise RuntimeError("Every rate-card worker pool must have at least one authorized worker.")
    provider_keys: dict[tuple[str, str], bytes] = {}
    raw_provider_keys = os.environ.get("SIGHTLINE_GPU_PROVIDER_PUBLIC_KEYS", "").strip()
    if raw_provider_keys:
        try:
            provider_key_rows = json.loads(raw_provider_keys)
            if not isinstance(provider_key_rows, list):
                raise ValueError("Provider public keys must be a JSON array.")
            for row in provider_key_rows:
                if not isinstance(row, dict) or set(row) != {
                    "provider_id", "key_id", "public_key_base64"
                }:
                    raise ValueError("Provider public key entries have an invalid shape.")
                provider_id = row["provider_id"]
                key_id = row["key_id"]
                encoded_key = row["public_key_base64"]
                if (
                    not isinstance(provider_id, str) or not provider_id.strip()
                    or not isinstance(key_id, str) or not key_id.strip()
                    or not isinstance(encoded_key, str)
                ):
                    raise ValueError("Provider public key identity or value is invalid.")
                key = base64.b64decode(encoded_key, validate=True)
                identity = (provider_id, key_id)
                if len(key) != 32 or identity in provider_keys:
                    raise ValueError("Provider public keys must be unique 32-byte Ed25519 keys.")
                provider_keys[identity] = key
        except (ValueError, binascii.Error, json.JSONDecodeError) as exc:
            raise RuntimeError("GPU provider public-key configuration is invalid.") from exc
    return GpuControlPlaneConfiguration(registry, budgets, rate_card, provider_keys)


def create_gpu_job_ledger(
    database_url: str,
) -> SqliteGpuJobLedger | PostgresGpuJobLedger:
    """Use the platform database so job durability follows platform restore policy."""
    if database_url.startswith(("postgresql://", "postgres://")):
        return PostgresGpuJobLedger(database_url)
    if database_url.startswith("sqlite:"):
        from packages.storage.repository import _parse_sqlite_path

        target, is_memory = _parse_sqlite_path(database_url)
        if is_memory:
            raise RuntimeError("GPU control plane requires a persistent SQLite or PostgreSQL database.")
        return SqliteGpuJobLedger(target)
    raise RuntimeError("GPU control plane requires the configured SQLite or PostgreSQL database.")


class GpuControlPlane:
    """Identity-bound admission and queue operations; never dispatches GPU work."""

    def __init__(self, config: GpuControlPlaneConfiguration, database_url: str) -> None:
        self._config = config
        self._ledger = create_gpu_job_ledger(database_url)
        for budget in config.budgets:
            self._ledger.set_budget_policy(
                trusted_principal_id=budget.tenant_principal_id,
                policy=budget,
            )

    @property
    def credential_tokens(self) -> tuple[str, ...]:
        return self._config.registry.configured_tokens

    @staticmethod
    def _resolve(
        authorization: str | None,
        *,
        capability: str,
        registry: ServicePrincipalRegistry,
    ) -> VerifiedServicePrincipal:
        return registry.resolve_bearer(authorization, required_capability=capability)

    def submit(
        self,
        *,
        authorization: str | None,
        idempotency_key: str,
        request: GpuJobSubmissionRequest,
    ) -> GpuJobReservation:
        if not idempotency_key or len(idempotency_key) > 128 or idempotency_key.strip() != idempotency_key:
            raise ValueError("Idempotency-Key must be a non-empty string of at most 128 characters.")
        principal = self._resolve(
            authorization,
            capability="gpu:jobs:submit",
            registry=self._config.registry,
        )
        tenant_id = principal.tenant_principal_id
        if not tenant_id:
            raise PermissionError("Verified principal has no tenant binding.")
        rate = self._config.rate_card.models.get(request.model_version)
        if rate is None or rate.pool != request.pool:
            raise ValueError("Requested model and worker pool are not present in the server rate card.")
        job_id = uuid5(NAMESPACE_URL, f"sightline-gpu:{tenant_id}:{idempotency_key}")
        job = GpuJobSpec(
            job_id=job_id,
            idempotency_key=idempotency_key,
            tenant_principal_id=tenant_id,
            pool=request.pool,
            input_sha256=request.input_sha256,
            model_version=request.model_version,
            params_sha256=request.params_sha256,
            max_attempts=request.max_attempts,
        )
        quote = GpuCostQuote(
            rate_card_version=self._config.rate_card.version,
            rate_card_sha256=self._config.rate_card.sha256,
            estimated_gpu_seconds=rate.estimated_gpu_seconds,
            estimated_cost_usd=rate.estimated_cost_usd,
        )
        return self._ledger.reserve(principal=principal, job=job, quote=quote)

    def get(
        self, *, authorization: str | None, job_id: UUID
    ) -> GpuJobReservation | None:
        principal = self._resolve(
            authorization,
            capability="gpu:jobs:read",
            registry=self._config.registry,
        )
        return self._ledger.get(principal=principal, job_id=job_id)

    def list_events(
        self, *, authorization: str | None, job_id: UUID
    ) -> tuple[GpuJobEvent, ...]:
        principal = self._resolve(
            authorization,
            capability="gpu:jobs:read",
            registry=self._config.registry,
        )
        return self._ledger.list_events(principal=principal, job_id=job_id)

    @staticmethod
    def _percentile(values: list[float], percentile: float) -> float | None:
        if not values:
            return None
        ordered = sorted(values)
        return ordered[max(0, ceil(percentile * len(ordered)) - 1)]

    def telemetry(
        self, *, authorization: str | None, sample_limit: int = 100
    ) -> GpuJobTelemetry:
        """Summarize recent immutable lifecycle records for the verified tenant."""
        principal = self._resolve(
            authorization,
            capability="gpu:jobs:read",
            registry=self._config.registry,
        )
        tenant_id = principal.tenant_principal_id
        if not tenant_id:
            raise PermissionError("Verified principal has no tenant binding.")
        if not 1 <= sample_limit <= 100:
            raise ValueError("GPU telemetry sample size must be between 1 and 100.")
        jobs = self._ledger.list_for_tenant(principal=principal, limit=sample_limit)
        queue_waits: list[float] = []
        attempt_durations: list[float] = []
        attempts = 0
        retries = 0
        reserved_cost = Decimal("0")
        for job in jobs:
            if job.status in {"queued", "leased", "succeeded", "failed"} or (
                job.status == "cancelled" and job.attempt_count > 0
            ):
                reserved_cost += job.decision.estimated_cost_usd
            attempts += job.attempt_count
            retries += max(0, job.attempt_count - 1)
            events = self._ledger.list_events(
                principal=principal, job_id=job.job.job_id
            )
            first_claim = next(
                (event for event in events if event.event_type == "lease_claimed"), None
            )
            if first_claim is None:
                continue
            first_submit = next(
                (event for event in events if event.event_type == "submitted"), None
            )
            if first_submit is not None:
                wait = (first_claim.created_at - first_submit.created_at).total_seconds()
                if wait >= 0:
                    queue_waits.append(wait)
            first_outcome = next(
                (
                    event
                    for event in events
                    if event.attempt_count == first_claim.attempt_count
                    and event.event_type
                    in {"attempt_succeeded", "attempt_failed", "cancellation_acknowledged"}
                ),
                None,
            )
            if first_outcome is not None:
                duration = (first_outcome.created_at - first_claim.created_at).total_seconds()
                if duration >= 0:
                    attempt_durations.append(duration)
        settled_attempts, actual_cost = self._ledger.cost_settlement_totals(
            principal=principal,
            job_ids=tuple(job.job.job_id for job in jobs),
        )
        status_counts = {
            status: sum(job.status == status for job in jobs)
            for status in ("queued", "rejected", "leased", "succeeded", "failed", "cancelled")
        }
        return GpuJobTelemetry(
            schema_version="gpu-job-telemetry.v1",
            tenant_principal_id=tenant_id,
            sampled_at=datetime.now(UTC),
            sample_limit=sample_limit,
            jobs_sampled=len(jobs),
            queued_jobs=status_counts["queued"],
            rejected_jobs=status_counts["rejected"],
            leased_jobs=status_counts["leased"],
            succeeded_jobs=status_counts["succeeded"],
            failed_jobs=status_counts["failed"],
            cancelled_jobs=status_counts["cancelled"],
            attempts_started=attempts,
            retries=retries,
            estimated_reserved_cost_usd=reserved_cost,
            provider_settled_attempts=settled_attempts,
            provider_reported_actual_cost_usd=actual_cost,
            first_queue_wait_p50_seconds=self._percentile(queue_waits, 0.50),
            first_queue_wait_p95_seconds=self._percentile(queue_waits, 0.95),
            first_attempt_p50_seconds=self._percentile(attempt_durations, 0.50),
            first_attempt_p95_seconds=self._percentile(attempt_durations, 0.95),
        )

    @staticmethod
    def _encode_cursor(job: GpuJobReservation, tenant_principal_id: str) -> str:
        payload = json.dumps(
            {
                "created_at": job.created_at.isoformat(),
                "job_id": str(job.job.job_id),
                "tenant_principal_id": tenant_principal_id,
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
        return base64.urlsafe_b64encode(payload).decode("ascii").rstrip("=")

    @staticmethod
    def _decode_cursor(
        cursor: str | None, tenant_principal_id: str
    ) -> tuple[datetime, UUID] | None:
        if cursor is None:
            return None
        if not cursor or len(cursor) > 512:
            raise ValueError("GPU job cursor is invalid.")
        try:
            padded = cursor + "=" * (-len(cursor) % 4)
            payload = base64.b64decode(padded, altchars=b"-_", validate=True)
            parsed = GpuJobPageCursor.model_validate_json(payload)
        except (binascii.Error, UnicodeDecodeError, ValidationError, ValueError) as exc:
            raise ValueError("GPU job cursor is invalid.") from exc
        if parsed.tenant_principal_id != tenant_principal_id:
            raise ValueError("GPU job cursor does not belong to the authenticated tenant.")
        return parsed.created_at, parsed.job_id

    def list_jobs(
        self,
        *,
        authorization: str | None,
        limit: int,
        cursor: str | None = None,
    ) -> GpuJobPage:
        if not 1 <= limit <= 100:
            raise ValueError("GPU job page size must be between 1 and 100.")
        principal = self._resolve(
            authorization,
            capability="gpu:jobs:read",
            registry=self._config.registry,
        )
        tenant_id = principal.tenant_principal_id
        if not tenant_id:
            raise PermissionError("Verified principal has no tenant binding.")
        before = self._decode_cursor(cursor, tenant_id)
        rows = self._ledger.list_for_tenant(
            principal=principal,
            limit=limit + 1,
            before=before,
        )
        has_more = len(rows) > limit
        jobs = tuple(rows[:limit])
        next_cursor = self._encode_cursor(jobs[-1], tenant_id) if has_more else None
        return GpuJobPage(jobs=jobs, next_cursor=next_cursor)

    def cancel(self, *, authorization: str | None, job_id: UUID) -> GpuJobReservation:
        principal = self._resolve(
            authorization,
            capability="gpu:jobs:cancel",
            registry=self._config.registry,
        )
        return self._ledger.cancel(principal=principal, job_id=job_id)

    def claim(
        self, *, authorization: str | None, lease_seconds: int
    ) -> GpuJobReservation | None:
        principal = self._resolve(
            authorization,
            capability=GPU_WORK_CAPABILITY,
            registry=self._config.registry,
        )
        return self._ledger.claim_next(
            worker_principal=principal,
            lease_seconds=lease_seconds,
        )

    def finish(
        self,
        *,
        authorization: str | None,
        job_id: UUID,
        lease_token: UUID,
        succeeded: bool,
    ) -> GpuJobReservation:
        principal = self._resolve(
            authorization,
            capability=GPU_WORK_CAPABILITY,
            registry=self._config.registry,
        )
        return self._ledger.finish_attempt(
            worker_principal=principal,
            job_id=job_id,
            lease_token=lease_token,
            succeeded=succeeded,
        )

    def record_cost_settlement(
        self,
        *,
        authorization: str | None,
        receipt: GpuCostSettlementReceipt,
    ) -> GpuCostSettlementRecord:
        principal = self._resolve(
            authorization,
            capability=GPU_WORK_CAPABILITY,
            registry=self._config.registry,
        )
        if not self._config.provider_public_keys:
            raise GpuProviderKeyNotConfigured(
                "Provider settlement is disabled until a trusted provider signing key is configured."
            )
        receipt_sha256 = verify_provider_settlement(
            receipt,
            trusted_public_keys=self._config.provider_public_keys,
            expected_tenant_principal_id=receipt.tenant_principal_id,
            expected_job_id=receipt.job_id,
            expected_attempt_count=receipt.attempt_count,
        )
        return self._ledger.record_cost_settlement(
            worker_principal=principal,
            receipt=receipt,
            receipt_sha256=receipt_sha256,
        )

    def lease_is_active(
        self,
        *,
        authorization: str | None,
        job_id: UUID,
        lease_token: UUID,
    ) -> GpuLeaseCheckResponse:
        principal = self._resolve(
            authorization,
            capability=GPU_WORK_CAPABILITY,
            registry=self._config.registry,
        )
        return GpuLeaseCheckResponse(
            active=self._ledger.lease_is_active(
                worker_principal=principal,
                job_id=job_id,
                lease_token=lease_token,
            )
        )

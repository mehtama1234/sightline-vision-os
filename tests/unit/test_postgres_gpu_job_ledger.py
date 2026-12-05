"""Offline validation of Postgres ledger schema and native row decoding."""

from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from packages.storage.schema import POSTGRES_GPU_JOB_SCHEMA_SQL, POSTGRES_SCHEMA_SQL
from packages.workers.job_contract import GpuAdmissionDecision, GpuCostQuote, GpuJobSpec
from packages.workers.postgres_job_ledger import PostgresGpuJobLedger


def _row() -> dict[str, object]:
    job_id = uuid4()
    job = GpuJobSpec(
        job_id=job_id,
        idempotency_key="pg-ledger-decoder",
        tenant_principal_id="tenant-a",
        pool="geometry",
        input_sha256="a" * 64,
        model_version="geometry-v3",
        params_sha256="b" * 64,
        max_attempts=2,
    )
    quote = GpuCostQuote(
        rate_card_version="rates-v1",
        rate_card_sha256="c" * 64,
        estimated_gpu_seconds=Decimal("12.5"),
        estimated_cost_usd=Decimal("0.24"),
    )
    decision = GpuAdmissionDecision(
        job_id=job_id,
        accepted=True,
        reason="accepted",
        estimated_gpu_seconds=quote.estimated_gpu_seconds,
        estimated_cost_usd=quote.estimated_cost_usd,
        rate_card_version=quote.rate_card_version,
        rate_card_sha256=quote.rate_card_sha256,
        budget_policy_revision="budget-v1",
    )
    return {
        "job_json": job.model_dump(mode="json"),
        "worker_pool": job.pool,
        "quote_json": quote.model_dump(mode="json"),
        "decision_json": decision.model_dump(mode="json"),
        "status": "leased",
        "cancellation_requested": False,
        "utc_day": date(2026, 12, 4),
        "created_at": datetime(2026, 12, 4, tzinfo=UTC),
        "attempt_count": 1,
        "lease_owner": "worker-a",
        "lease_token": job_id,
        "lease_until": datetime(2026, 12, 4, 0, 1, tzinfo=UTC),
    }


def test_postgres_schema_contains_durable_budget_and_job_contract() -> None:
    assert "gpu_tenant_budget_policies" in POSTGRES_GPU_JOB_SCHEMA_SQL
    assert "gpu_job_reservations" in POSTGRES_GPU_JOB_SCHEMA_SQL
    assert "UNIQUE (tenant_principal_id, idempotency_key)" in POSTGRES_GPU_JOB_SCHEMA_SQL
    assert "lease_token UUID" in POSTGRES_GPU_JOB_SCHEMA_SQL
    assert "cancellation_requested BOOLEAN NOT NULL DEFAULT FALSE" in POSTGRES_GPU_JOB_SCHEMA_SQL
    assert "idx_gpu_job_reservations_tenant_created_job" in POSTGRES_GPU_JOB_SCHEMA_SQL
    assert "gpu_job_reservations" in POSTGRES_SCHEMA_SQL


def test_postgres_ledger_rejects_invalid_database_or_schema_before_connecting() -> None:
    with pytest.raises(ValueError, match="PostgreSQL URL"):
        PostgresGpuJobLedger("sqlite:///jobs.sqlite")
    with pytest.raises(ValueError, match="simple identifier"):
        PostgresGpuJobLedger("postgresql://invalid.invalid/db", schema='bad";DROP SCHEMA public')


def test_postgres_native_json_uuid_and_timestamp_rows_decode() -> None:
    row = _row()
    reservation = PostgresGpuJobLedger._decode(row)  # type: ignore[arg-type]
    assert reservation.status == "leased"
    assert reservation.lease_token == row["lease_token"]
    assert reservation.lease_until == row["lease_until"]
    assert reservation.created_at == row["created_at"]
    assert reservation.utc_day == row["utc_day"]
    assert isinstance(reservation.lease_token, UUID)

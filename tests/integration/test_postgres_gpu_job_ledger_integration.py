"""Opt-in Postgres contract test for durable reservations and worker claims."""

from __future__ import annotations

import base64
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from packages.core.service_identity import ServiceCredentialBinding, ServicePrincipalRegistry
from packages.workers.cost_settlement import (
    GpuCostSettlementConflict,
    GpuCostSettlementReceipt,
)
from packages.workers.job_contract import GpuCostQuote, GpuJobSpec
from packages.workers.postgres_job_ledger import PostgresGpuJobLedger
from packages.workers.sqlite_job_ledger import GpuJobConflict, TenantBudgetPolicy

POSTGRES_URL = os.environ.get("SIGHTLINE_TEST_POSTGRES_URL", "").strip()


def _principal(
    principal_id: str,
    capabilities: list[str],
    tenant_id: str | None = None,
    worker_pools: tuple[str, ...] = (),
):
    token = principal_id + "-integration-secret-" + "x" * 32
    binding = ServiceCredentialBinding(
        principal_id=principal_id,
        capabilities=frozenset(capabilities),
        tenant_principal_id=tenant_id,
        worker_pools=frozenset(worker_pools),
        tokens=(token,),
    )
    return ServicePrincipalRegistry((binding,)).resolve_bearer(
        f"Bearer {token}", required_capability=capabilities[0]
    )


def _job(
    key: str,
    *,
    day_digest: str,
    pool: str = "geometry",
    tenant_id: str = "tenant-postgres-test",
) -> GpuJobSpec:
    return GpuJobSpec(
        job_id=uuid4(),
        idempotency_key=key,
        tenant_principal_id=tenant_id,
        pool=pool,
        input_sha256=day_digest * 64,
        model_version="geometry-v3",
        params_sha256="b" * 64,
        max_attempts=2,
    )


@pytest.mark.skipif(not POSTGRES_URL, reason="Set SIGHTLINE_TEST_POSTGRES_URL for Postgres integration.")
def test_postgres_ledger_atomic_admission_replay_lease_and_cancel() -> None:
    psycopg = pytest.importorskip("psycopg")
    from psycopg import sql

    schema = "gpu_job_test_" + uuid4().hex[:16]
    tenant = "tenant-postgres-test"
    submitter = _principal(
        "postgres-integration-submitter",
        ["gpu:jobs:submit", "gpu:jobs:read", "gpu:jobs:cancel"],
        tenant,
    )
    worker = _principal(
        "postgres-integration-worker", ["gpu:jobs:work"], worker_pools=("geometry",)
    )
    pool_tenant = "tenant-postgres-pool-test"
    pool_submitter = _principal(
        "postgres-pool-test-submitter",
        ["gpu:jobs:submit", "gpu:jobs:read", "gpu:jobs:cancel"],
        pool_tenant,
    )
    perception_worker = _principal(
        "postgres-perception-worker", ["gpu:jobs:work"], worker_pools=("perception",)
    )
    quote = GpuCostQuote(
        rate_card_version="integration-rates-v1",
        rate_card_sha256="c" * 64,
        estimated_gpu_seconds=Decimal("12.5"),
        estimated_cost_usd=Decimal("0.24"),
    )
    day = date(2026, 12, 4)
    try:
        ledger_a = PostgresGpuJobLedger(POSTGRES_URL, schema=schema)
        ledger_b = PostgresGpuJobLedger(POSTGRES_URL, schema=schema)
        ledger_a.set_budget_policy(
            trusted_principal_id=tenant,
            policy=TenantBudgetPolicy(
                tenant_principal_id=tenant,
                policy_revision="integration-budget-v1",
                per_job_limit_usd=Decimal("0.50"),
                daily_limit_usd=Decimal("0.24"),
                max_active_jobs=2,
            ),
        )
        ledger_a.set_budget_policy(
            trusted_principal_id=pool_tenant,
            policy=TenantBudgetPolicy(
                tenant_principal_id=pool_tenant,
                policy_revision="pool-isolation-budget-v1",
                per_job_limit_usd=Decimal("0.50"),
                daily_limit_usd=Decimal("1.00"),
                max_active_jobs=4,
            ),
        )

        # Older work in a different pool must not block this worker's eligible queue.
        perception_job = _job(
            "pg-pool-perception",
            day_digest="2",
            pool="perception",
            tenant_id=pool_tenant,
        )
        geometry_job = _job(
            "pg-pool-geometry",
            day_digest="3",
            pool="geometry",
            tenant_id=pool_tenant,
        )
        for pool_job in (perception_job, geometry_job):
            assert ledger_a.reserve(
                principal=pool_submitter,
                job=pool_job,
                quote=quote,
                utc_day=day,
            ).status == "queued"
        claimed_geometry = ledger_a.claim_next(worker_principal=worker, lease_seconds=30)
        assert claimed_geometry is not None and claimed_geometry.lease_token is not None
        assert claimed_geometry.job == geometry_job
        assert ledger_b.lease_is_active(
            worker_principal=worker,
            job_id=geometry_job.job_id,
            lease_token=claimed_geometry.lease_token,
        )
        narrowed_worker = _principal(
            "postgres-integration-worker", ["gpu:jobs:work"], worker_pools=("perception",)
        )
        with pytest.raises(PermissionError, match="not authorized for this job pool"):
            ledger_b.finish_attempt(
                worker_principal=narrowed_worker,
                job_id=geometry_job.job_id,
                lease_token=claimed_geometry.lease_token,
                succeeded=True,
            )
        ledger_b.finish_attempt(
            worker_principal=worker,
            job_id=geometry_job.job_id,
            lease_token=claimed_geometry.lease_token,
            succeeded=True,
        )
        assert not ledger_a.lease_is_active(
            worker_principal=worker,
            job_id=geometry_job.job_id,
            lease_token=claimed_geometry.lease_token,
        )
        claimed_perception = ledger_b.claim_next(
            worker_principal=perception_worker,
            lease_seconds=30,
        )
        assert claimed_perception is not None
        assert claimed_perception.job == perception_job
        assert claimed_perception.lease_token is not None
        cancel_requested = ledger_a.cancel(
            principal=pool_submitter,
            job_id=perception_job.job_id,
        )
        assert cancel_requested.status == "leased"
        assert cancel_requested.cancellation_requested
        assert not ledger_b.lease_is_active(
            worker_principal=perception_worker,
            job_id=perception_job.job_id,
            lease_token=claimed_perception.lease_token,
        )
        cancel_ack = ledger_b.finish_attempt(
            worker_principal=perception_worker,
            job_id=perception_job.job_id,
            lease_token=claimed_perception.lease_token,
            succeeded=False,
        )
        assert cancel_ack.status == "cancelled"
        cancel_events = ledger_a.list_events(
            principal=pool_submitter,
            job_id=perception_job.job_id,
        )
        assert [event.event_type for event in cancel_events] == [
            "submitted",
            "lease_claimed",
            "cancellation_requested",
            "cancellation_acknowledged",
        ]
        assert [event.chain_index for event in cancel_events] == [1, 2, 3, 4]
        assert cancel_events[0].previous_event_sha256 is None
        assert [event.previous_event_sha256 for event in cancel_events[1:]] == [
            event.event_sha256 for event in cancel_events[:-1]
        ]
        with pytest.raises(psycopg.errors.RaiseException, match="append-only"):
            with ledger_a._connect() as conn:
                conn.execute(
                    f"UPDATE {ledger_a._events} SET status='failed' WHERE job_id=%s",
                    (perception_job.job_id,),
                )
        with ledger_a._connect() as conn:
            conn.execute(
                f"DROP TRIGGER gpu_job_events_reject_mutation ON {ledger_a._events}"
            )
            conn.execute(
                f"UPDATE {ledger_a._events} SET actor_principal_id='forged' WHERE job_id=%s",
                (perception_job.job_id,),
            )
        with pytest.raises(GpuJobConflict, match="integrity verification"):
            ledger_a.list_events(principal=pool_submitter, job_id=perception_job.job_id)

        def reserve(args):
            ledger, key, digest = args
            job = _job(key, day_digest=digest)
            result = ledger.reserve(principal=submitter, job=job, quote=quote, utc_day=day)
            return job, result

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(
                pool.map(reserve, [(ledger_a, "pg-a", "a"), (ledger_b, "pg-b", "d")])
            )
        admitted = [(job, result) for job, result in results if result.status == "queued"]
        rejected = [result for _job_spec, result in results if result.status == "rejected"]
        assert len(admitted) == len(rejected) == 1

        job, accepted = admitted[0]
        replay = ledger_b.reserve(principal=submitter, job=job, quote=quote, utc_day=day)
        assert replay == accepted
        claimed = ledger_a.claim_next(worker_principal=worker, lease_seconds=30)
        assert claimed is not None and claimed.lease_token is not None
        assert claimed.job.job_id == job.job_id
        completed = ledger_b.finish_attempt(
            worker_principal=worker,
            job_id=job.job_id,
            lease_token=claimed.lease_token,
            succeeded=True,
        )
        assert completed.status == "succeeded"
        assert ledger_a.get(principal=submitter, job_id=job.job_id) == completed
        provider_key = Ed25519PrivateKey.generate()
        unsigned_receipt = GpuCostSettlementReceipt(
            schema_version="gpu-cost-settlement.v1",
            provider_id="test-provider",
            key_id="integration-key",
            receipt_id=uuid4(),
            job_id=job.job_id,
            tenant_principal_id=tenant,
            attempt_count=1,
            execution_id=f"execution-{job.job_id}",
            currency="USD",
            actual_cost_usd=Decimal("0.14"),
            actual_gpu_seconds=Decimal("9.25"),
            issued_at=datetime.now(UTC),
            signature_base64="AA==",
        )
        receipt = unsigned_receipt.model_copy(update={
            "signature_base64": base64.b64encode(
                provider_key.sign(unsigned_receipt.signed_payload())
            ).decode("ascii")
        })
        first_settlement = ledger_a.record_cost_settlement(
            worker_principal=worker,
            receipt=receipt,
            receipt_sha256=receipt.receipt_sha256(),
        )
        replayed_settlement = ledger_b.record_cost_settlement(
            worker_principal=worker,
            receipt=receipt,
            receipt_sha256=receipt.receipt_sha256(),
        )
        assert first_settlement == replayed_settlement
        assert ledger_a.cost_settlement_totals(
            principal=submitter,
            job_ids=(job.job_id,),
        ) == (1, Decimal("0.14"))
        assert ledger_a.cost_settlement_totals(
            principal=_principal(
                "postgres-integration-other-tenant",
                ["gpu:jobs:submit", "gpu:jobs:read", "gpu:jobs:cancel"],
                "tenant-postgres-other",
            ),
            job_ids=(job.job_id,),
        ) == (0, Decimal("0"))

        # A complete signed settlement replaces the estimate for budget admission.
        # Without reconciliation, 0.24 + 0.30 would exceed this 0.48 daily cap.
        ledger_a.set_budget_policy(
            trusted_principal_id=tenant,
            policy=TenantBudgetPolicy(
                tenant_principal_id=tenant,
                policy_revision="integration-budget-reconciled-v1",
                per_job_limit_usd=Decimal("0.50"),
                daily_limit_usd=Decimal("0.48"),
                max_active_jobs=2,
            ),
        )
        followup_quote = GpuCostQuote(
            rate_card_version="integration-rates-v2",
            rate_card_sha256="d" * 64,
            estimated_gpu_seconds=Decimal("15"),
            estimated_cost_usd=Decimal("0.30"),
        )
        followup_job = _job("pg-settled-budget-followup", day_digest="7", tenant_id=tenant)
        followup = ledger_a.reserve(
            principal=submitter,
            job=followup_job,
            quote=followup_quote,
            utc_day=day,
        )
        assert followup.status == "queued"
        followup_lease = ledger_a.claim_next(worker_principal=worker, lease_seconds=30)
        assert followup_lease is not None and followup_lease.job.job_id == followup_job.job_id
        assert followup_lease.lease_token is not None
        assert ledger_a.finish_attempt(
            worker_principal=worker,
            job_id=followup_job.job_id,
            lease_token=followup_lease.lease_token,
            succeeded=True,
        ).status == "succeeded"
        followup_unsigned = GpuCostSettlementReceipt(
            schema_version="gpu-cost-settlement.v1",
            provider_id="test-provider",
            key_id="integration-key",
            receipt_id=uuid4(),
            job_id=followup_job.job_id,
            tenant_principal_id=tenant,
            attempt_count=1,
            execution_id=f"execution-{followup_job.job_id}",
            actual_gpu_seconds=Decimal("20"),
            actual_cost_usd=Decimal("0.40"),
            currency="USD",
            issued_at=datetime.now(UTC),
            signature_base64="AA==",
        )
        followup_receipt = followup_unsigned.model_copy(update={
            "signature_base64": base64.b64encode(
                provider_key.sign(followup_unsigned.signed_payload())
            ).decode("ascii")
        })
        ledger_b.record_cost_settlement(
            worker_principal=worker,
            receipt=followup_receipt,
            receipt_sha256=followup_receipt.receipt_sha256(),
        )
        overage = ledger_a.reserve(
            principal=submitter,
            job=_job("pg-settled-budget-overage", day_digest="8", tenant_id=tenant),
            quote=GpuCostQuote(
                rate_card_version="integration-rates-v2",
                rate_card_sha256="d" * 64,
                estimated_gpu_seconds=Decimal("1"),
                estimated_cost_usd=Decimal("0.01"),
            ),
            utc_day=day,
        )
        assert overage.status == "rejected"
        assert overage.decision.reason == "daily_budget_exceeded"

        conflicting_receipt = receipt.model_copy(update={
            "receipt_id": uuid4(),
            "actual_cost_usd": Decimal("0.20"),
            "signature_base64": "AA==",
        })
        conflicting_receipt = conflicting_receipt.model_copy(update={
            "signature_base64": base64.b64encode(
                provider_key.sign(conflicting_receipt.signed_payload())
            ).decode("ascii")
        })
        with pytest.raises(GpuCostSettlementConflict, match="conflicting"):
            ledger_b.record_cost_settlement(
                worker_principal=worker,
                receipt=conflicting_receipt,
                receipt_sha256=conflicting_receipt.receipt_sha256(),
            )
        with psycopg.connect(POSTGRES_URL) as connection:
            with pytest.raises(psycopg.errors.RaiseException, match="append-only"):
                connection.execute(f'DELETE FROM "{schema}".gpu_cost_settlements')
        first_page = ledger_a.list_for_tenant(principal=submitter, limit=1)
        assert len(first_page) == 1
        remaining_page = ledger_b.list_for_tenant(
            principal=submitter,
            limit=2,
            before=(first_page[0].created_at, first_page[0].job.job_id),
        )
        assert all(row.job.tenant_principal_id == tenant for row in first_page + remaining_page)

        another_same_day = ledger_a.reserve(
            principal=submitter,
            job=_job("pg-c", day_digest="e"),
            quote=quote,
            utc_day=day,
        )
        assert another_same_day.status == "rejected"

        next_day = date(2026, 12, 5)
        cancellable_job = _job("pg-d", day_digest="f")
        queued = ledger_a.reserve(
            principal=submitter,
            job=cancellable_job,
            quote=quote,
            utc_day=next_day,
        )
        assert queued.status == "queued"
        cancelled = ledger_a.cancel(principal=submitter, job_id=cancellable_job.job_id)
        assert cancelled.status == "cancelled"
        replacement = ledger_b.reserve(
            principal=submitter,
            job=_job("pg-e", day_digest="1"),
            quote=quote,
            utc_day=next_day,
        )
        assert replacement.status == "queued"
    finally:
        with psycopg.connect(POSTGRES_URL) as conn:
            conn.execute(sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.Identifier(schema)))


@pytest.mark.skipif(not POSTGRES_URL, reason="Set SIGHTLINE_TEST_POSTGRES_URL for Postgres integration.")
def test_postgres_ledger_adds_cancellation_and_events_to_existing_job_table() -> None:
    psycopg = pytest.importorskip("psycopg")
    from psycopg import sql

    schema = "gpu_job_upgrade_test_" + uuid4().hex[:12]
    tenant = "tenant-postgres-upgrade-test"
    submitter = _principal(
        "postgres-upgrade-submitter",
        ["gpu:jobs:submit", "gpu:jobs:read", "gpu:jobs:cancel"],
        tenant,
    )
    quote = GpuCostQuote(
        rate_card_version="upgrade-rates-v1",
        rate_card_sha256="c" * 64,
        estimated_gpu_seconds=Decimal("3"),
        estimated_cost_usd=Decimal("0.12"),
    )
    job = _job("pg-upgrade-existing", day_digest="a", tenant_id=tenant)
    day = date(2026, 12, 5)
    try:
        previous = PostgresGpuJobLedger(POSTGRES_URL, schema=schema)
        previous.set_budget_policy(
            trusted_principal_id=tenant,
            policy=TenantBudgetPolicy(
                tenant_principal_id=tenant,
                policy_revision="upgrade-budget-v1",
                per_job_limit_usd=Decimal("1.00"),
                daily_limit_usd=Decimal("5.00"),
                max_active_jobs=2,
            ),
        )
        assert previous.reserve(principal=submitter, job=job, quote=quote, utc_day=day).status == "queued"
        with psycopg.connect(POSTGRES_URL) as conn:
            event_table = sql.SQL("{}.gpu_job_events").format(sql.Identifier(schema))
            conn.execute(sql.SQL("DROP TRIGGER gpu_job_events_reject_mutation ON {}").format(event_table))
            conn.execute(
                sql.SQL("ALTER TABLE {} RENAME TO gpu_job_events_hashed").format(event_table)
            )
            conn.execute(
                sql.SQL(
                    """CREATE TABLE {}.gpu_job_events (
                           event_sequence BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                           job_id UUID NOT NULL,
                           tenant_principal_id TEXT NOT NULL,
                           event_type TEXT NOT NULL,
                           status TEXT NOT NULL,
                           attempt_count INTEGER NOT NULL,
                           actor_principal_id TEXT NOT NULL,
                           created_at TIMESTAMPTZ NOT NULL,
                           FOREIGN KEY (job_id, tenant_principal_id)
                             REFERENCES {}.gpu_job_reservations(job_id, tenant_principal_id)
                             ON DELETE RESTRICT
                       )"""
                ).format(sql.Identifier(schema), sql.Identifier(schema))
            )
            conn.execute(
                sql.SQL(
                    """INSERT INTO {}.gpu_job_events
                       (event_sequence, job_id, tenant_principal_id, event_type, status,
                        attempt_count, actor_principal_id, created_at)
                       SELECT event_sequence, job_id, tenant_principal_id, event_type, status,
                              attempt_count, actor_principal_id, created_at
                       FROM {}.gpu_job_events_hashed"""
                ).format(sql.Identifier(schema), sql.Identifier(schema))
            )
            conn.execute(
                sql.SQL(
                    """SELECT setval(
                           pg_get_serial_sequence(%s, 'event_sequence'),
                           COALESCE((SELECT MAX(event_sequence) FROM {}.gpu_job_events), 1),
                           true
                       )"""
                ).format(sql.Identifier(schema)),
                (f"{schema}.gpu_job_events",),
            )
            conn.execute(
                sql.SQL("DROP TABLE {}.gpu_job_events_hashed").format(sql.Identifier(schema))
            )
            conn.execute(
                sql.SQL("ALTER TABLE {}.gpu_job_reservations DROP COLUMN cancellation_requested").format(
                    sql.Identifier(schema)
                )
            )

        upgraded = PostgresGpuJobLedger(POSTGRES_URL, schema=schema)
        reservation = upgraded.get(principal=submitter, job_id=job.job_id)
        assert reservation is not None and reservation.status == "queued"
        assert not reservation.cancellation_requested
        migrated = upgraded.list_events(principal=submitter, job_id=job.job_id)
        assert [event.event_type for event in migrated] == ["submitted"]
        assert migrated[0].chain_index == 1 and migrated[0].previous_event_sha256 is None
        assert upgraded.cancel(principal=submitter, job_id=job.job_id).status == "cancelled"
        history = upgraded.list_events(principal=submitter, job_id=job.job_id)
        assert [event.event_type for event in history] == ["submitted", "queued_cancelled"]
    finally:
        with psycopg.connect(POSTGRES_URL, autocommit=True) as conn:
            conn.execute(sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.Identifier(schema)))

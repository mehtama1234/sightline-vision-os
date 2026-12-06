"""Durability, identity scoping, and atomic budget tests for the local GPU ledger."""

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest

from packages.core.models import WorkerPool
from packages.core.service_identity import ServiceCredentialBinding, ServicePrincipalRegistry
from packages.workers.job_contract import GpuAdmissionDecision, GpuCostQuote, GpuJobSpec
from packages.workers.sqlite_job_ledger import (
    GpuJobConflict,
    SqliteGpuJobLedger,
    TenantBudgetPolicy,
)

PRINCIPAL = "tenant-a-service-principal"
DAY = date(2026, 12, 4)
SUBMIT_CAPABILITIES = ["gpu:jobs:submit", "gpu:jobs:read", "gpu:jobs:cancel"]


def _principal(
    principal_id: str,
    capabilities: list[str],
    tenant: str | None,
    worker_pools: tuple[WorkerPool, ...] = (),
):
    token = f"{principal_id}-verified-test-token-" + "q" * 40
    registry = ServicePrincipalRegistry(
        (
            ServiceCredentialBinding(
                principal_id=principal_id,
                capabilities=frozenset(capabilities),
                tenant_principal_id=tenant,
                worker_pools=frozenset(worker_pools),
                tokens=(token,),
            ),
        )
    )
    return registry.resolve_bearer(f"Bearer {token}", required_capability=capabilities[0])


def _submitter(tenant: str = PRINCIPAL):
    return _principal("sightline-geometry-submitter", SUBMIT_CAPABILITIES, tenant)


def _worker(worker_id: str, worker_pools: tuple[WorkerPool, ...] = ("geometry",)):
    return _principal(worker_id, ["gpu:jobs:work"], None, worker_pools)


def _job(
    *,
    key: str = "capture-job-1",
    input_digest: str = "a" * 64,
    pool: WorkerPool = "geometry",
) -> GpuJobSpec:
    return GpuJobSpec(
        job_id=uuid4(),
        idempotency_key=key,
        tenant_principal_id=PRINCIPAL,
        pool=pool,
        input_sha256=input_digest,
        model_version="geometry-v3",
        params_sha256="b" * 64,
        max_attempts=2,
    )


def _quote(amount: str = "0.24") -> GpuCostQuote:
    return GpuCostQuote(
        rate_card_version="rates-v1",
        rate_card_sha256="c" * 64,
        estimated_gpu_seconds=Decimal("12.5"),
        estimated_cost_usd=Decimal(amount),
    )


def _policy(**overrides: object) -> TenantBudgetPolicy:
    values: dict[str, object] = {
        "tenant_principal_id": PRINCIPAL,
        "policy_revision": "budget-v1",
        "per_job_limit_usd": Decimal("1.00"),
        "daily_limit_usd": Decimal("1.00"),
        "max_active_jobs": 2,
    }
    values.update(overrides)
    return TenantBudgetPolicy.model_validate(values)


def _ledger(tmp_path):
    ledger = SqliteGpuJobLedger(tmp_path / "gpu-jobs.sqlite")
    ledger.set_budget_policy(trusted_principal_id=PRINCIPAL, policy=_policy())
    return ledger


def test_reservation_is_durable_and_idempotent_across_reopen(tmp_path) -> None:
    ledger = _ledger(tmp_path)
    job = _job()
    first = ledger.reserve(principal=_submitter(), job=job, quote=_quote(), utc_day=DAY)
    reopened = SqliteGpuJobLedger(tmp_path / "gpu-jobs.sqlite")
    replay = reopened.reserve(principal=_submitter(), job=job, quote=_quote("0.90"), utc_day=DAY)

    assert first.status == "queued"
    assert replay == first
    assert reopened.get(principal=_submitter(), job_id=job.job_id) == first


def test_workers_claim_and_finish_only_their_configured_pool(tmp_path) -> None:
    ledger = _ledger(tmp_path)
    perception_job = _job(key="perception-first", pool="perception")
    geometry_job = _job(key="geometry-second", pool="geometry", input_digest="d" * 64)
    for job in (perception_job, geometry_job):
        ledger.reserve(principal=_submitter(), job=job, quote=_quote(), utc_day=DAY)

    geometry_worker = _worker("geometry-worker", ("geometry",))
    perception_worker = _worker("perception-worker", ("perception",))
    assert ledger.claim_next(worker_principal=perception_worker) is not None
    claimed_geometry = ledger.claim_next(worker_principal=geometry_worker)
    assert claimed_geometry is not None
    assert claimed_geometry.job == geometry_job

    narrowed_worker = _worker("geometry-worker", ("perception",))
    with pytest.raises(PermissionError, match="not authorized for this job pool"):
        ledger.finish_attempt(
            worker_principal=narrowed_worker,
            job_id=geometry_job.job_id,
            lease_token=claimed_geometry.lease_token,
            succeeded=True,
        )


def test_principal_binding_and_idempotency_conflicts_fail_closed(tmp_path) -> None:
    ledger = _ledger(tmp_path)
    job = _job()
    with pytest.raises(PermissionError, match="not bound"):
        ledger.reserve(principal=_submitter("tenant-b"), job=job, quote=_quote(), utc_day=DAY)

    ledger.reserve(principal=_submitter(), job=job, quote=_quote(), utc_day=DAY)
    conflicting_request = job.model_copy(update={"input_sha256": "d" * 64})
    with pytest.raises(GpuJobConflict, match="different job request"):
        ledger.reserve(
            principal=_submitter(),
            job=conflicting_request,
            quote=_quote(),
            utc_day=DAY,
        )
    assert ledger.get(principal=_submitter("tenant-b"), job_id=job.job_id) is None


def test_atomic_reservations_prevent_daily_budget_oversubscription(tmp_path) -> None:
    path = tmp_path / "gpu-jobs.sqlite"
    ledger_a = SqliteGpuJobLedger(path)
    ledger_b = SqliteGpuJobLedger(path)
    for ledger in (ledger_a, ledger_b):
        ledger.set_budget_policy(
            trusted_principal_id=PRINCIPAL,
            policy=_policy(daily_limit_usd=Decimal("0.24"), max_active_jobs=10),
        )

    def submit(ledger, key: str):
        return ledger.reserve(
            principal=_submitter(),
            job=_job(key=key),
            quote=_quote(),
            utc_day=DAY,
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(lambda args: submit(*args), [(ledger_a, "a"), (ledger_b, "b")]))

    assert sorted(result.status for result in outcomes) == ["queued", "rejected"]
    assert sum(result.decision.accepted for result in outcomes) == 1


def test_cancel_releases_daily_and_concurrency_reservation_idempotently(tmp_path) -> None:
    ledger = _ledger(tmp_path)
    job = _job()
    queued = ledger.reserve(principal=_submitter(), job=job, quote=_quote(), utc_day=DAY)

    cancelled = ledger.cancel(principal=_submitter(), job_id=job.job_id)
    replay = ledger.cancel(principal=_submitter(), job_id=job.job_id)
    next_job = _job(key="capture-job-2")
    admitted_after_cancel = ledger.reserve(
        principal=_submitter(),
        job=next_job,
        quote=_quote("0.90"),
        utc_day=DAY,
    )

    assert queued.status == "queued"
    assert cancelled.status == replay.status == "cancelled"
    assert admitted_after_cancel.status == "queued"


def test_worker_lease_retry_expiry_and_bounded_recovery(tmp_path) -> None:
    ledger = _ledger(tmp_path)
    job = _job()
    ledger.reserve(principal=_submitter(), job=job, quote=_quote(), utc_day=DAY)
    now = datetime(2026, 12, 4, 12, tzinfo=UTC)

    first_claim = ledger.claim_next(
        worker_principal=_worker("worker-a"), lease_seconds=10, now=now
    )
    assert first_claim is not None
    assert first_claim.status == "leased"
    assert first_claim.attempt_count == 1
    assert first_claim.lease_token is not None
    with pytest.raises(PermissionError, match="identity or active lease"):
        ledger.finish_attempt(
            worker_principal=_worker("worker-b"),
            job_id=job.job_id,
            lease_token=first_claim.lease_token,
            succeeded=True,
            now=now + timedelta(seconds=1),
        )

    retry_claim = ledger.claim_next(
        worker_principal=_worker("worker-b"),
        lease_seconds=10,
        now=now + timedelta(seconds=10),
    )
    assert retry_claim is not None
    assert retry_claim.attempt_count == 2
    assert retry_claim.lease_token != first_claim.lease_token
    failed = ledger.finish_attempt(
        worker_principal=_worker("worker-b"),
        job_id=job.job_id,
        lease_token=retry_claim.lease_token,
        succeeded=False,
        now=now + timedelta(seconds=11),
    )
    assert failed.status == "failed"
    assert ledger.claim_next(worker_principal=_worker("worker-c"), now=now + timedelta(seconds=12)) is None
    with pytest.raises(PermissionError, match="active lease"):
        ledger.finish_attempt(
            worker_principal=_worker("worker-a"),
            job_id=job.job_id,
            lease_token=first_claim.lease_token,
            succeeded=True,
            now=now + timedelta(seconds=13),
        )


def test_completed_estimated_cost_remains_in_daily_budget(tmp_path) -> None:
    ledger = SqliteGpuJobLedger(tmp_path / "gpu-jobs.sqlite")
    ledger.set_budget_policy(
        trusted_principal_id=PRINCIPAL,
        policy=_policy(daily_limit_usd=Decimal("0.24"), max_active_jobs=2),
    )
    job = _job()
    ledger.reserve(principal=_submitter(), job=job, quote=_quote(), utc_day=DAY)
    claim = ledger.claim_next(worker_principal=_worker("worker-a"))
    assert claim is not None and claim.lease_token is not None
    done = ledger.finish_attempt(
        worker_principal=_worker("worker-a"),
        job_id=job.job_id,
        lease_token=claim.lease_token,
        succeeded=True,
    )
    second = ledger.reserve(
        principal=_submitter(),
        job=_job(key="second"),
        quote=_quote(),
        utc_day=DAY,
    )

    assert done.status == "succeeded"
    assert second.status == "rejected"
    assert second.decision.reason == "daily_budget_exceeded"


def test_leased_cancel_holds_budget_until_worker_acknowledges_stop(tmp_path) -> None:
    ledger = SqliteGpuJobLedger(tmp_path / "gpu-jobs.sqlite")
    ledger.set_budget_policy(
        trusted_principal_id=PRINCIPAL,
        policy=_policy(daily_limit_usd=Decimal("10.00"), max_active_jobs=1),
    )
    job = _job()
    ledger.reserve(principal=_submitter(), job=job, quote=_quote(), utc_day=DAY)
    claim = ledger.claim_next(worker_principal=_worker("worker-a"))
    assert claim is not None and claim.lease_token is not None
    assert ledger.lease_is_active(
        worker_principal=_worker("worker-a"),
        job_id=job.job_id,
        lease_token=claim.lease_token,
    )
    cancelled = ledger.cancel(principal=_submitter(), job_id=job.job_id)
    assert cancelled.status == "leased"
    assert cancelled.cancellation_requested
    assert cancelled.lease_token == claim.lease_token
    assert not ledger.lease_is_active(
        worker_principal=_worker("worker-a"),
        job_id=job.job_id,
        lease_token=claim.lease_token,
    )
    blocked_job = ledger.reserve(
        principal=_submitter(),
        job=_job(key="second-before-ack"),
        quote=_quote(),
        utc_day=DAY,
    )
    assert blocked_job.status == "rejected"
    assert blocked_job.decision.reason == "concurrency_limit_reached"

    acknowledged = ledger.finish_attempt(
        worker_principal=_worker("worker-a"),
        job_id=job.job_id,
        lease_token=claim.lease_token,
        succeeded=False,
    )
    assert acknowledged.status == "cancelled"
    assert acknowledged.cancellation_requested
    events = ledger.list_events(principal=_submitter(), job_id=job.job_id)
    assert [event.event_type for event in events] == [
        "submitted",
        "lease_claimed",
        "cancellation_requested",
        "cancellation_acknowledged",
    ]
    assert [event.event_sequence for event in events] == sorted(
        event.event_sequence for event in events
    )
    assert events[0].actor_principal_id == _submitter().principal_id
    assert events[-1].actor_principal_id == "worker-a"
    assert [event.chain_index for event in events] == [1, 2, 3, 4]
    assert events[0].previous_event_sha256 is None
    assert all(event.event_sha256 for event in events)
    assert [event.previous_event_sha256 for event in events[1:]] == [
        event.event_sha256 for event in events[:-1]
    ]
    with sqlite3.connect(tmp_path / "gpu-jobs.sqlite") as conn:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            conn.execute(
                "UPDATE gpu_job_events SET status='failed' WHERE event_sequence=?",
                (events[0].event_sequence,),
            )
        conn.execute("DROP TRIGGER gpu_job_events_reject_update")
        conn.execute(
            "UPDATE gpu_job_events SET actor_principal_id='forged' WHERE event_sequence=?",
            (events[0].event_sequence,),
        )
    with pytest.raises(GpuJobConflict, match="integrity verification"):
        ledger.list_events(principal=_submitter(), job_id=job.job_id)
    replacement = ledger.reserve(
        principal=_submitter(),
        job=_job(key="second-after-ack"),
        quote=_quote(),
        utc_day=DAY,
    )
    assert replacement.status == "queued"


def test_unacknowledged_cancellation_becomes_terminal_on_lease_expiry(tmp_path) -> None:
    ledger = SqliteGpuJobLedger(tmp_path / "gpu-jobs.sqlite")
    ledger.set_budget_policy(
        trusted_principal_id=PRINCIPAL,
        policy=_policy(daily_limit_usd=Decimal("10.00"), max_active_jobs=1),
    )
    now = datetime(2026, 12, 4, tzinfo=UTC)
    job = _job()
    ledger.reserve(principal=_submitter(), job=job, quote=_quote(), utc_day=DAY)
    claim = ledger.claim_next(worker_principal=_worker("worker-a"), lease_seconds=10, now=now)
    assert claim is not None and claim.lease_token is not None
    pending = ledger.cancel(principal=_submitter(), job_id=job.job_id)
    assert pending.status == "leased" and pending.cancellation_requested

    assert ledger.claim_next(
        worker_principal=_worker("worker-a"), now=now + timedelta(seconds=11)
    ) is None
    recovered = ledger.get(principal=_submitter(), job_id=job.job_id)
    assert recovered is not None
    assert recovered.status == "cancelled" and recovered.cancellation_requested


def test_ledger_migrates_pre_lease_schema_without_losing_jobs(tmp_path) -> None:
    path = tmp_path / "legacy.sqlite"
    job = _job()
    quote = _quote()
    decision = GpuAdmissionDecision(
        job_id=job.job_id,
        accepted=True,
        reason="accepted",
        estimated_gpu_seconds=quote.estimated_gpu_seconds,
        estimated_cost_usd=quote.estimated_cost_usd,
        rate_card_version=quote.rate_card_version,
        rate_card_sha256=quote.rate_card_sha256,
        budget_policy_revision="budget-v1",
    )
    with sqlite3.connect(path) as conn:
        conn.execute(
            """CREATE TABLE gpu_job_reservations (
               job_id TEXT PRIMARY KEY, tenant_principal_id TEXT NOT NULL,
               idempotency_key TEXT NOT NULL, request_sha256 TEXT NOT NULL,
               job_json TEXT NOT NULL, quote_json TEXT NOT NULL, decision_json TEXT NOT NULL,
               status TEXT NOT NULL CHECK (status IN ('queued', 'rejected', 'cancelled')),
               utc_day TEXT NOT NULL, created_at TEXT NOT NULL,
               UNIQUE (tenant_principal_id, idempotency_key))"""
        )
        conn.execute(
            """INSERT INTO gpu_job_reservations
               VALUES (?, ?, ?, ?, ?, ?, ?, 'queued', ?, ?)""",
            (
                str(job.job_id),
                PRINCIPAL,
                job.idempotency_key,
                SqliteGpuJobLedger._request_digest(job),
                job.model_dump_json(),
                quote.model_dump_json(),
                decision.model_dump_json(),
                DAY.isoformat(),
                "2026-12-04T12:00:00+00:00",
            ),
        )

    migrated = SqliteGpuJobLedger(path)
    record = migrated.get(principal=_submitter(), job_id=job.job_id)
    assert record is not None
    assert record.status == "queued"
    assert record.attempt_count == 0
    claimed = migrated.claim_next(worker_principal=_worker("worker-a"))
    assert claimed is not None
    assert claimed.job == job


def test_ledger_adds_cancellation_and_event_history_to_existing_full_schema(tmp_path) -> None:
    database = tmp_path / "previous-gpu-schema.sqlite"
    ledger_before_upgrade = SqliteGpuJobLedger(database)
    ledger_before_upgrade.set_budget_policy(
        trusted_principal_id=PRINCIPAL,
        policy=_policy(),
    )
    job = _job(key="before-event-migration")
    ledger_before_upgrade.reserve(
        principal=_submitter(),
        job=job,
        quote=_quote(),
        utc_day=DAY,
    )
    with sqlite3.connect(database) as conn:
        conn.execute("DROP TRIGGER gpu_job_events_reject_update")
        conn.execute("DROP TRIGGER gpu_job_events_reject_delete")
        conn.execute("DROP INDEX idx_gpu_job_events_job_chain_index")
        conn.execute("ALTER TABLE gpu_job_events RENAME TO gpu_job_events_hash_chain")
        conn.execute(
            """CREATE TABLE gpu_job_events (
                   event_sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                   job_id TEXT NOT NULL,
                   tenant_principal_id TEXT NOT NULL,
                   event_type TEXT NOT NULL,
                   status TEXT NOT NULL,
                   attempt_count INTEGER NOT NULL,
                   actor_principal_id TEXT NOT NULL,
                   created_at TEXT NOT NULL,
                   FOREIGN KEY (job_id, tenant_principal_id)
                     REFERENCES gpu_job_reservations(job_id, tenant_principal_id) ON DELETE RESTRICT
               )"""
        )
        conn.execute(
            """INSERT INTO gpu_job_events
               (event_sequence, job_id, tenant_principal_id, event_type, status,
                attempt_count, actor_principal_id, created_at)
               SELECT event_sequence, job_id, tenant_principal_id, event_type, status,
                      attempt_count, actor_principal_id, created_at
               FROM gpu_job_events_hash_chain"""
        )
        conn.execute("DROP TABLE gpu_job_events_hash_chain")
        conn.execute("ALTER TABLE gpu_job_reservations DROP COLUMN cancellation_requested")

    upgraded = SqliteGpuJobLedger(database)
    reservation = upgraded.get(principal=_submitter(), job_id=job.job_id)
    assert reservation is not None and reservation.status == "queued"
    assert not reservation.cancellation_requested
    migrated_events = upgraded.list_events(principal=_submitter(), job_id=job.job_id)
    assert [event.event_type for event in migrated_events] == ["submitted"]
    assert migrated_events[0].chain_index == 1
    assert migrated_events[0].previous_event_sha256 is None
    cancelled = upgraded.cancel(principal=_submitter(), job_id=job.job_id)
    assert cancelled.status == "cancelled"
    assert [event.event_type for event in upgraded.list_events(
        principal=_submitter(), job_id=job.job_id
    )] == ["submitted", "queued_cancelled"]

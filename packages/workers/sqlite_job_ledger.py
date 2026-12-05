"""Offline SQLite implementation of durable GPU admission reservations.

This ledger is a local control-plane primitive, not an authenticated API. Callers
must resolve a ``VerifiedServicePrincipal`` before invoking tenant or worker actions.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
from collections.abc import Mapping
from contextlib import closing
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field

from packages.core.service_identity import VerifiedServicePrincipal
from packages.workers.cost_settlement import (
    GpuCostSettlementConflict,
    GpuCostSettlementReceipt,
    GpuCostSettlementRecord,
    reconciled_gpu_job_budget_cost,
)
from packages.workers.job_contract import (
    GpuAdmissionDecision,
    GpuCostQuote,
    GpuJobSpec,
    TrustedTenantBudget,
    evaluate_gpu_admission,
)


class TenantBudgetPolicy(BaseModel):
    """Server-provisioned limits stored by stable tenant principal ID."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    tenant_principal_id: str = Field(min_length=1, max_length=128)
    policy_revision: str = Field(min_length=1, max_length=128)
    per_job_limit_usd: Decimal = Field(ge=0, max_digits=18, decimal_places=8)
    daily_limit_usd: Decimal = Field(ge=0, max_digits=18, decimal_places=8)
    max_active_jobs: int = Field(ge=1, le=100_000)


class GpuJobReservation(BaseModel):
    """Immutable request, pricing, and admission outcome stored by the ledger."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    job: GpuJobSpec
    quote: GpuCostQuote
    decision: GpuAdmissionDecision
    status: Literal["queued", "rejected", "leased", "succeeded", "failed", "cancelled"]
    cancellation_requested: bool = False
    utc_day: date
    created_at: datetime
    attempt_count: int = 0
    lease_owner: str | None = None
    lease_token: UUID | None = None
    lease_until: datetime | None = None


class GpuJobEvent(BaseModel):
    """Append-only, payload-free record of one trusted job lifecycle transition."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    event_sequence: int
    job_id: UUID
    tenant_principal_id: str = Field(min_length=1, max_length=128)
    chain_index: int = Field(ge=1)
    previous_event_sha256: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    event_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    event_type: Literal[
        "submitted",
        "admission_rejected",
        "lease_claimed",
        "lease_recovered",
        "cancellation_requested",
        "cancellation_acknowledged",
        "queued_cancelled",
        "attempt_succeeded",
        "attempt_failed",
    ]
    status: Literal["queued", "rejected", "leased", "succeeded", "failed", "cancelled"]
    attempt_count: int = Field(ge=0)
    actor_principal_id: str = Field(min_length=1, max_length=128)
    created_at: datetime


def _event_timestamp(value: datetime | str) -> str:
    parsed = value if isinstance(value, datetime) else datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("GPU event timestamps must include a timezone.")
    return parsed.astimezone(UTC).isoformat(timespec="microseconds")


def _gpu_event_sha256(
    *,
    job_id: str | UUID,
    tenant_principal_id: str,
    chain_index: int,
    previous_event_sha256: str | None,
    event_type: str,
    status: str,
    attempt_count: int,
    actor_principal_id: str,
    created_at: datetime | str,
) -> str:
    """Hash one canonical lifecycle record and its per-job predecessor."""
    payload = {
        "actor_principal_id": actor_principal_id,
        "attempt_count": attempt_count,
        "chain_index": chain_index,
        "created_at": _event_timestamp(created_at),
        "event_type": event_type,
        "job_id": str(job_id),
        "previous_event_sha256": previous_event_sha256,
        "status": status,
        "tenant_principal_id": tenant_principal_id,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def verify_gpu_job_event_chain(events: tuple[GpuJobEvent, ...]) -> bool:
    """Verify ordered per-job links and every event digest before returning history."""
    previous: str | None = None
    for expected_index, event in enumerate(events, start=1):
        if event.chain_index != expected_index or event.previous_event_sha256 != previous:
            return False
        expected_digest = _gpu_event_sha256(
            job_id=event.job_id,
            tenant_principal_id=event.tenant_principal_id,
            chain_index=event.chain_index,
            previous_event_sha256=event.previous_event_sha256,
            event_type=event.event_type,
            status=event.status,
            attempt_count=event.attempt_count,
            actor_principal_id=event.actor_principal_id,
            created_at=event.created_at,
        )
        if event.event_sha256 != expected_digest:
            return False
        previous = event.event_sha256
    return True


class GpuJobConflict(ValueError):
    """An idempotency key or job ID was reused for a different request."""


class SqliteGpuJobLedger:
    """Durable SQLite admission ledger with atomic daily-cost/concurrency holds."""

    def __init__(self, database_path: str | Path) -> None:
        self._path = str(database_path)
        Path(self._path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        with closing(self._connect()) as conn:
            conn.execute(
                """CREATE TABLE IF NOT EXISTS gpu_tenant_budget_policies (
                       tenant_principal_id TEXT PRIMARY KEY,
                       policy_revision TEXT NOT NULL,
                       per_job_limit_usd TEXT NOT NULL,
                       daily_limit_usd TEXT NOT NULL,
                       max_active_jobs INTEGER NOT NULL
                   )"""
            )
            self._create_or_migrate_jobs(conn)

    @staticmethod
    def _create_job_table(conn: sqlite3.Connection, table: str = "gpu_job_reservations") -> None:
        conn.execute(
            f"""CREATE TABLE {table} (
                job_id TEXT PRIMARY KEY,
                tenant_principal_id TEXT NOT NULL,
                idempotency_key TEXT NOT NULL,
                request_sha256 TEXT NOT NULL,
                job_json TEXT NOT NULL,
                worker_pool TEXT NOT NULL,
                quote_json TEXT NOT NULL,
                decision_json TEXT NOT NULL,
                status TEXT NOT NULL CHECK (status IN
                    ('queued', 'rejected', 'leased', 'succeeded', 'failed', 'cancelled')),
                cancellation_requested INTEGER NOT NULL DEFAULT 0 CHECK (cancellation_requested IN (0, 1)),
                utc_day TEXT NOT NULL,
                created_at TEXT NOT NULL,
                attempt_count INTEGER NOT NULL DEFAULT 0,
                lease_owner TEXT,
                lease_token TEXT,
                lease_until TEXT,
                UNIQUE (tenant_principal_id, idempotency_key)
            )"""
        )

    @classmethod
    def _create_or_migrate_jobs(cls, conn: sqlite3.Connection) -> None:
        conn.execute("BEGIN IMMEDIATE")
        existing = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='gpu_job_reservations'"
        ).fetchone()
        if existing is None:
            cls._create_job_table(conn)
        elif "'leased'" not in str(existing["sql"]):
            conn.execute("DROP INDEX IF EXISTS idx_gpu_job_reservations_budget")
            conn.execute("DROP INDEX IF EXISTS idx_gpu_job_reservations_tenant_created_job")
            conn.execute("DROP INDEX IF EXISTS idx_gpu_job_reservations_pool_queue")
            conn.execute(
                "ALTER TABLE gpu_job_reservations RENAME TO gpu_job_reservations_legacy"
            )
            cls._create_job_table(conn)
            legacy_rows = conn.execute(
                "SELECT * FROM gpu_job_reservations_legacy"
            ).fetchall()
            for row in legacy_rows:
                job = GpuJobSpec.model_validate_json(row["job_json"])
                conn.execute(
                    """INSERT INTO gpu_job_reservations
                       (job_id, tenant_principal_id, idempotency_key, request_sha256,
                        job_json, worker_pool, quote_json, decision_json, status, utc_day, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        row["job_id"],
                        row["tenant_principal_id"],
                        row["idempotency_key"],
                        row["request_sha256"],
                        row["job_json"],
                        job.pool,
                        row["quote_json"],
                        row["decision_json"],
                        row["status"],
                        row["utc_day"],
                        row["created_at"],
                    ),
                )
            conn.execute("DROP TABLE gpu_job_reservations_legacy")
        columns = {
            str(row["name"])
            for row in conn.execute("PRAGMA table_info(gpu_job_reservations)").fetchall()
        }
        if "cancellation_requested" not in columns:
            conn.execute(
                "ALTER TABLE gpu_job_reservations ADD COLUMN cancellation_requested "
                "INTEGER NOT NULL DEFAULT 0 CHECK (cancellation_requested IN (0, 1))"
            )
        conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_gpu_job_reservations_id_tenant "
            "ON gpu_job_reservations (job_id, tenant_principal_id)"
        )
        conn.execute(
            """CREATE TABLE IF NOT EXISTS gpu_job_events (
                   event_sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                   job_id TEXT NOT NULL,
                   tenant_principal_id TEXT NOT NULL,
                   event_type TEXT NOT NULL CHECK (event_type IN
                       ('submitted', 'admission_rejected', 'lease_claimed', 'lease_recovered',
                        'cancellation_requested', 'cancellation_acknowledged', 'queued_cancelled',
                        'attempt_succeeded', 'attempt_failed')),
                   status TEXT NOT NULL,
                   attempt_count INTEGER NOT NULL CHECK (attempt_count >= 0),
                   actor_principal_id TEXT NOT NULL,
                   created_at TEXT NOT NULL,
                   chain_index INTEGER NOT NULL CHECK (chain_index >= 1),
                   previous_event_sha256 TEXT CHECK (
                       previous_event_sha256 IS NULL OR length(previous_event_sha256) = 64
                   ),
                   event_sha256 TEXT NOT NULL CHECK (length(event_sha256) = 64),
                   FOREIGN KEY (job_id, tenant_principal_id)
                     REFERENCES gpu_job_reservations(job_id, tenant_principal_id) ON DELETE RESTRICT
               )"""
        )
        event_columns = {
            str(row["name"])
            for row in conn.execute("PRAGMA table_info(gpu_job_events)").fetchall()
        }
        event_hash_columns = {
            "chain_index",
            "previous_event_sha256",
            "event_sha256",
        }
        if not event_hash_columns.issubset(event_columns):
            # This is a one-time schema migration. Drop guards only while the
            # startup transaction backfills the legacy history, then reinstall.
            conn.execute("DROP TRIGGER IF EXISTS gpu_job_events_reject_update")
            conn.execute("DROP TRIGGER IF EXISTS gpu_job_events_reject_delete")
            if "chain_index" not in event_columns:
                conn.execute("ALTER TABLE gpu_job_events ADD COLUMN chain_index INTEGER")
            if "previous_event_sha256" not in event_columns:
                conn.execute(
                    "ALTER TABLE gpu_job_events ADD COLUMN previous_event_sha256 TEXT"
                )
            if "event_sha256" not in event_columns:
                conn.execute("ALTER TABLE gpu_job_events ADD COLUMN event_sha256 TEXT")
            rows = conn.execute(
                "SELECT * FROM gpu_job_events ORDER BY event_sequence ASC"
            ).fetchall()
            per_job: dict[str, tuple[int, str | None]] = {}
            for row in rows:
                job_id = str(row["job_id"])
                chain_index, previous_digest = per_job.get(job_id, (0, None))
                chain_index += 1
                digest = _gpu_event_sha256(
                    job_id=job_id,
                    tenant_principal_id=str(row["tenant_principal_id"]),
                    chain_index=chain_index,
                    previous_event_sha256=previous_digest,
                    event_type=str(row["event_type"]),
                    status=str(row["status"]),
                    attempt_count=int(row["attempt_count"]),
                    actor_principal_id=str(row["actor_principal_id"]),
                    created_at=str(row["created_at"]),
                )
                conn.execute(
                    """UPDATE gpu_job_events SET chain_index=?, previous_event_sha256=?,
                       event_sha256=? WHERE event_sequence=?""",
                    (chain_index, previous_digest, digest, int(row["event_sequence"])),
                )
                per_job[job_id] = (chain_index, digest)
        elif conn.execute(
            """SELECT 1 FROM gpu_job_events
               WHERE chain_index IS NULL OR event_sha256 IS NULL LIMIT 1"""
        ).fetchone() is not None:
            raise RuntimeError("GPU event history contains an incomplete integrity chain.")
        conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_gpu_job_events_job_chain_index "
            "ON gpu_job_events (tenant_principal_id, job_id, chain_index)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_gpu_job_events_tenant_job_sequence "
            "ON gpu_job_events (tenant_principal_id, job_id, event_sequence)"
        )
        conn.execute(
            """CREATE TRIGGER IF NOT EXISTS gpu_job_events_reject_update
               BEFORE UPDATE ON gpu_job_events BEGIN
                 SELECT RAISE(ABORT, 'gpu_job_events is append-only');
               END"""
        )
        conn.execute(
            """CREATE TRIGGER IF NOT EXISTS gpu_job_events_reject_delete
               BEFORE DELETE ON gpu_job_events BEGIN
                 SELECT RAISE(ABORT, 'gpu_job_events is append-only');
               END"""
        )
        conn.execute(
            """CREATE TABLE IF NOT EXISTS gpu_cost_settlements (
                   settlement_sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                   tenant_principal_id TEXT NOT NULL,
                   job_id TEXT NOT NULL,
                   provider_id TEXT NOT NULL,
                   receipt_id TEXT NOT NULL,
                   attempt_count INTEGER NOT NULL CHECK (attempt_count BETWEEN 1 AND 3),
                   receipt_sha256 TEXT NOT NULL CHECK (length(receipt_sha256) = 64),
                   receipt_json TEXT NOT NULL,
                   recorded_at TEXT NOT NULL,
                   UNIQUE (tenant_principal_id, provider_id, receipt_id),
                   UNIQUE (tenant_principal_id, job_id, attempt_count),
                   FOREIGN KEY (job_id, tenant_principal_id)
                     REFERENCES gpu_job_reservations(job_id, tenant_principal_id) ON DELETE RESTRICT
               )"""
        )
        conn.execute(
            """CREATE TRIGGER IF NOT EXISTS gpu_cost_settlements_reject_update
               BEFORE UPDATE ON gpu_cost_settlements BEGIN
                 SELECT RAISE(ABORT, 'gpu_cost_settlements is append-only');
               END"""
        )
        conn.execute(
            """CREATE TRIGGER IF NOT EXISTS gpu_cost_settlements_reject_delete
               BEFORE DELETE ON gpu_cost_settlements BEGIN
                 SELECT RAISE(ABORT, 'gpu_cost_settlements is append-only');
               END"""
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_gpu_job_reservations_budget "
            "ON gpu_job_reservations (tenant_principal_id, utc_day, status)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_gpu_job_reservations_tenant_created_job "
            "ON gpu_job_reservations (tenant_principal_id, created_at DESC, job_id DESC)"
        )
        columns = {
            str(row["name"])
            for row in conn.execute("PRAGMA table_info(gpu_job_reservations)").fetchall()
        }
        if "worker_pool" not in columns:
            conn.execute(
                "ALTER TABLE gpu_job_reservations ADD COLUMN worker_pool TEXT NOT NULL DEFAULT ''"
            )
            rows = conn.execute(
                "SELECT job_id, job_json FROM gpu_job_reservations"
            ).fetchall()
            for row in rows:
                pool = GpuJobSpec.model_validate_json(row["job_json"]).pool
                conn.execute(
                    "UPDATE gpu_job_reservations SET worker_pool=? WHERE job_id=?",
                    (pool, row["job_id"]),
                )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_gpu_job_reservations_pool_queue "
            "ON gpu_job_reservations (status, worker_pool, created_at, job_id)"
        )
        conn.commit()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._path, timeout=30, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    @staticmethod
    def _request_digest(job: GpuJobSpec) -> str:
        import hashlib

        canonical = json.dumps(job.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    @staticmethod
    def _append_event(
        conn: sqlite3.Connection,
        *,
        job_id: str,
        tenant_principal_id: str,
        event_type: str,
        status: str,
        attempt_count: int,
        actor_principal_id: str,
        created_at: datetime | None = None,
    ) -> None:
        event_time = created_at or datetime.now(UTC)
        prior = conn.execute(
            """SELECT chain_index, event_sha256 FROM gpu_job_events
               WHERE tenant_principal_id=? AND job_id=? ORDER BY chain_index DESC LIMIT 1""",
            (tenant_principal_id, job_id),
        ).fetchone()
        chain_index = 1 if prior is None else int(prior["chain_index"]) + 1
        previous_digest = None if prior is None else str(prior["event_sha256"])
        created_at_text = _event_timestamp(event_time)
        event_digest = _gpu_event_sha256(
            job_id=job_id,
            tenant_principal_id=tenant_principal_id,
            chain_index=chain_index,
            previous_event_sha256=previous_digest,
            event_type=event_type,
            status=status,
            attempt_count=attempt_count,
            actor_principal_id=actor_principal_id,
            created_at=created_at_text,
        )
        conn.execute(
            """INSERT INTO gpu_job_events
               (job_id, tenant_principal_id, event_type, status, attempt_count,
                actor_principal_id, created_at, chain_index, previous_event_sha256, event_sha256)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                job_id,
                tenant_principal_id,
                event_type,
                status,
                attempt_count,
                actor_principal_id,
                created_at_text,
                chain_index,
                previous_digest,
                event_digest,
            ),
        )

    @staticmethod
    def _decode_event(row: Mapping[str, Any]) -> GpuJobEvent:
        created_at = row["created_at"]
        return GpuJobEvent(
            event_sequence=int(row["event_sequence"]),
            job_id=UUID(str(row["job_id"])),
            tenant_principal_id=str(row["tenant_principal_id"]),
            chain_index=int(row["chain_index"]),
            previous_event_sha256=row["previous_event_sha256"],
            event_sha256=str(row["event_sha256"]),
            event_type=row["event_type"],
            status=row["status"],
            attempt_count=int(row["attempt_count"]),
            actor_principal_id=row["actor_principal_id"],
            created_at=(
                created_at
                if isinstance(created_at, datetime)
                else datetime.fromisoformat(str(created_at))
            ),
        )

    @staticmethod
    def _decode(row: Mapping[str, Any]) -> GpuJobReservation:
        def model_payload(value: Any, model: type[BaseModel]) -> Any:
            return model.model_validate_json(value) if isinstance(value, str) else model.model_validate(value)

        created_at = row["created_at"]
        lease_until = row["lease_until"]
        utc_day = row["utc_day"]
        raw_lease_token = row["lease_token"]
        job = model_payload(row["job_json"], GpuJobSpec)
        if "worker_pool" not in row.keys() or row["worker_pool"] != job.pool:
            raise ValueError("Stored GPU worker pool does not match the immutable job payload.")
        return GpuJobReservation(
            job=job,
            quote=model_payload(row["quote_json"], GpuCostQuote),
            decision=model_payload(row["decision_json"], GpuAdmissionDecision),
            status=row["status"],
            cancellation_requested=(
                bool(row["cancellation_requested"])
                if "cancellation_requested" in row.keys()
                else False
            ),
            utc_day=utc_day if isinstance(utc_day, date) else date.fromisoformat(str(utc_day)),
            created_at=(
                created_at
                if isinstance(created_at, datetime)
                else datetime.fromisoformat(str(created_at))
            ),
            attempt_count=int(row["attempt_count"]),
            lease_owner=row["lease_owner"],
            lease_token=(
                raw_lease_token
                if isinstance(raw_lease_token, UUID)
                else UUID(str(raw_lease_token))
                if raw_lease_token
                else None
            ),
            lease_until=(
                lease_until
                if isinstance(lease_until, datetime)
                else datetime.fromisoformat(str(lease_until))
                if lease_until
                else None
            ),
        )

    def set_budget_policy(
        self, *, trusted_principal_id: str, policy: TenantBudgetPolicy
    ) -> None:
        """Persist a policy only when its tenant principal matches trusted identity."""
        if trusted_principal_id != policy.tenant_principal_id:
            raise PermissionError("Trusted principal does not match budget tenant.")
        with self._lock, closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                """INSERT INTO gpu_tenant_budget_policies VALUES (?, ?, ?, ?, ?)
                   ON CONFLICT(tenant_principal_id) DO UPDATE SET
                   policy_revision=excluded.policy_revision,
                   per_job_limit_usd=excluded.per_job_limit_usd,
                   daily_limit_usd=excluded.daily_limit_usd,
                   max_active_jobs=excluded.max_active_jobs""",
                (
                    policy.tenant_principal_id,
                    policy.policy_revision,
                    str(policy.per_job_limit_usd),
                    str(policy.daily_limit_usd),
                    policy.max_active_jobs,
                ),
            )
            conn.commit()

    def reserve(
        self,
        *,
        principal: VerifiedServicePrincipal,
        job: GpuJobSpec,
        quote: GpuCostQuote,
        utc_day: date | None = None,
    ) -> GpuJobReservation:
        """Atomically check policy, persist idempotent outcome, and reserve accepted spend."""
        self._require_capability(principal, "gpu:jobs:submit")
        if not principal.tenant_principal_id or principal.tenant_principal_id != job.tenant_principal_id:
            raise PermissionError("Verified service principal is not bound to this job tenant.")
        trusted_principal_id = principal.tenant_principal_id
        day = utc_day or datetime.now(UTC).date()
        request_sha256 = self._request_digest(job)
        with self._lock, closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            existing = conn.execute(
                """SELECT *
                   FROM gpu_job_reservations
                   WHERE tenant_principal_id=? AND idempotency_key=?""",
                (trusted_principal_id, job.idempotency_key),
            ).fetchone()
            if existing is not None:
                if existing["request_sha256"] != request_sha256:
                    raise GpuJobConflict("Idempotency key was reused for a different job request.")
                conn.commit()
                return self._decode(existing)
            if conn.execute("SELECT 1 FROM gpu_job_reservations WHERE job_id=?", (str(job.job_id),)).fetchone():
                raise GpuJobConflict("Job ID is already bound to another reservation.")

            policy = conn.execute(
                "SELECT * FROM gpu_tenant_budget_policies WHERE tenant_principal_id=?",
                (trusted_principal_id,),
            ).fetchone()
            if policy is None:
                raise PermissionError("No server-provisioned budget policy exists for principal.")
            usage = conn.execute(
                """SELECT SUM(CASE WHEN status IN ('queued', 'leased') THEN 1 ELSE 0 END) AS active_jobs
                   FROM gpu_job_reservations WHERE tenant_principal_id=? AND utc_day=?""",
                (trusted_principal_id, day.isoformat()),
            ).fetchone()
            # Reconcile complete jobs against provider receipts, but keep estimates
            # held while any execution is active or has not reported signed usage.
            rows = conn.execute(
                """SELECT r.job_id, r.status, r.attempt_count, r.decision_json,
                          s.receipt_sha256, s.receipt_json
                   FROM gpu_job_reservations r
                   LEFT JOIN gpu_cost_settlements s
                     ON s.tenant_principal_id=r.tenant_principal_id AND s.job_id=r.job_id
                   WHERE r.tenant_principal_id=? AND r.utc_day=?
                     AND (r.status IN ('queued', 'leased', 'succeeded', 'failed')
                          OR (r.status='cancelled' AND r.attempt_count>0))
                   ORDER BY r.job_id, s.attempt_count""",
                (trusted_principal_id, day.isoformat()),
            ).fetchall()
            job_costs: dict[str, tuple[Decimal, str, int, list[GpuCostSettlementReceipt]]] = {}
            for row in rows:
                job_id = str(row["job_id"])
                if job_id not in job_costs:
                    decision_data = json.loads(row["decision_json"])
                    job_costs[job_id] = (
                        Decimal(decision_data["estimated_cost_usd"]),
                        str(row["status"]),
                        int(row["attempt_count"]),
                        [],
                    )
                if row["receipt_json"] is not None:
                    try:
                        receipt = GpuCostSettlementReceipt.model_validate_json(row["receipt_json"])
                    except ValueError as exc:
                        raise GpuJobConflict(
                            "GPU settlement history failed integrity verification."
                        ) from exc
                    if (
                        receipt.tenant_principal_id != trusted_principal_id
                        or str(receipt.job_id) != job_id
                        or receipt.receipt_sha256() != row["receipt_sha256"]
                    ):
                        raise GpuJobConflict("GPU settlement history failed integrity verification.")
                    job_costs[job_id][3].append(receipt)
            held_cost = sum(
                (
                    reconciled_gpu_job_budget_cost(
                        estimated_cost_usd=estimated,
                        status=status,
                        attempt_count=attempt_count,
                        settlements=settlements,
                    )
                    for estimated, status, attempt_count, settlements in job_costs.values()
                ),
                Decimal("0"),
            )
            daily_remaining = max(Decimal("0"), Decimal(policy["daily_limit_usd"]) - held_cost)
            budget = TrustedTenantBudget(
                tenant_principal_id=trusted_principal_id,
                policy_revision=policy["policy_revision"],
                per_job_limit_usd=Decimal(policy["per_job_limit_usd"]),
                daily_remaining_usd=daily_remaining,
                max_active_jobs=int(policy["max_active_jobs"]),
                active_jobs=int(usage["active_jobs"] or 0),
            )
            decision = evaluate_gpu_admission(job, quote, budget)
            status: Literal["queued", "rejected"] = "queued" if decision.accepted else "rejected"
            created_at = datetime.now(UTC)
            conn.execute(
                """INSERT INTO gpu_job_reservations
                   (job_id, tenant_principal_id, idempotency_key, request_sha256,
                    job_json, worker_pool, quote_json, decision_json, status, utc_day, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    str(job.job_id),
                    trusted_principal_id,
                    job.idempotency_key,
                    request_sha256,
                    job.model_dump_json(),
                    job.pool,
                    quote.model_dump_json(),
                    decision.model_dump_json(),
                    status,
                    day.isoformat(),
                    created_at.isoformat(),
                ),
            )
            self._append_event(
                conn,
                job_id=str(job.job_id),
                tenant_principal_id=trusted_principal_id,
                event_type="submitted" if decision.accepted else "admission_rejected",
                status=status,
                attempt_count=0,
                actor_principal_id=principal.principal_id,
                created_at=created_at,
            )
            conn.commit()
            return GpuJobReservation(
                job=job,
                quote=quote,
                decision=decision,
                status=status,
                utc_day=day,
                created_at=created_at,
            )

    def cancel(self, *, principal: VerifiedServicePrincipal, job_id: UUID) -> GpuJobReservation:
        """Cancel queued work or persist cancellation intent for an active lease."""
        self._require_capability(principal, "gpu:jobs:cancel")
        if not principal.tenant_principal_id:
            raise PermissionError("Verified principal has no tenant binding.")
        trusted_principal_id = principal.tenant_principal_id
        with self._lock, closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                """SELECT r.* FROM gpu_job_reservations r
                   WHERE r.job_id=? AND r.tenant_principal_id=?""",
                (str(job_id), trusted_principal_id),
            ).fetchone()
            if row is None:
                raise LookupError("GPU job reservation not found for trusted principal.")
            if row["status"] == "queued":
                conn.execute(
                    """UPDATE gpu_job_reservations SET status='cancelled', lease_owner=NULL,
                       lease_token=NULL, lease_until=NULL WHERE job_id=?""",
                    (str(job_id),),
                )
                self._append_event(
                    conn,
                    job_id=str(job_id),
                    tenant_principal_id=trusted_principal_id,
                    event_type="queued_cancelled",
                    status="cancelled",
                    attempt_count=int(row["attempt_count"]),
                    actor_principal_id=principal.principal_id,
                )
            elif row["status"] == "leased" and not row["cancellation_requested"]:
                conn.execute(
                    "UPDATE gpu_job_reservations SET cancellation_requested=1 WHERE job_id=?",
                    (str(job_id),),
                )
                self._append_event(
                    conn,
                    job_id=str(job_id),
                    tenant_principal_id=trusted_principal_id,
                    event_type="cancellation_requested",
                    status="leased",
                    attempt_count=int(row["attempt_count"]),
                    actor_principal_id=principal.principal_id,
                )
            if row["status"] in ("queued", "leased"):
                row = conn.execute(
                    """SELECT r.* FROM gpu_job_reservations r
                       WHERE r.job_id=?""",
                    (str(job_id),),
                ).fetchone()
            conn.commit()
            return self._decode(row)

    def claim_next(
        self,
        *,
        worker_principal: VerifiedServicePrincipal,
        lease_seconds: int = 60,
        now: datetime | None = None,
    ) -> GpuJobReservation | None:
        """Recover expired leases and atomically claim the oldest queued job."""
        self._require_capability(worker_principal, "gpu:jobs:work")
        trusted_worker_principal_id = worker_principal.principal_id
        allowed_pools = tuple(sorted(worker_principal.worker_pools))
        if not allowed_pools:
            raise PermissionError("GPU worker identity has no allowed pool scope.")
        if not 1 <= lease_seconds <= 3600:
            raise ValueError("Lease duration must be between 1 and 3600 seconds.")
        current = now or datetime.now(UTC)
        if current.tzinfo is None:
            raise ValueError("Lease timestamps must be timezone-aware.")
        current = current.astimezone(UTC)
        with self._lock, closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            expired = conn.execute(
                """SELECT job_id, tenant_principal_id, job_json, attempt_count,
                          cancellation_requested FROM gpu_job_reservations
                   WHERE status='leased' AND lease_until<=?""",
                (current.isoformat(),),
            ).fetchall()
            for row in expired:
                job = GpuJobSpec.model_validate_json(row["job_json"])
                if row["cancellation_requested"]:
                    next_status = "cancelled"
                else:
                    next_status = "queued" if int(row["attempt_count"]) < job.max_attempts else "failed"
                conn.execute(
                    """UPDATE gpu_job_reservations SET status=?, lease_owner=NULL,
                       lease_token=NULL, lease_until=NULL WHERE job_id=?""",
                    (next_status, row["job_id"]),
                )
                self._append_event(
                    conn,
                    job_id=str(row["job_id"]),
                    tenant_principal_id=str(row["tenant_principal_id"]),
                    event_type="lease_recovered",
                    status=next_status,
                    attempt_count=int(row["attempt_count"]),
                    actor_principal_id="lease-recovery",
                )
            pool_placeholders = ",".join("?" for _ in allowed_pools)
            row = conn.execute(
                f"""SELECT * FROM gpu_job_reservations WHERE status='queued'
                   AND worker_pool IN ({pool_placeholders})
                   ORDER BY created_at ASC, job_id ASC LIMIT 1""",
                allowed_pools,
            ).fetchone()
            if row is None:
                conn.commit()
                return None
            lease_token = uuid4()
            lease_until = current + timedelta(seconds=lease_seconds)
            conn.execute(
                """UPDATE gpu_job_reservations SET status='leased',
                   attempt_count=attempt_count+1, lease_owner=?, lease_token=?, lease_until=?
                   WHERE job_id=? AND status='queued'""",
                (
                    trusted_worker_principal_id,
                    str(lease_token),
                    lease_until.isoformat(),
                    row["job_id"],
                ),
            )
            claimed = conn.execute(
                "SELECT * FROM gpu_job_reservations WHERE job_id=?",
                (row["job_id"],),
            ).fetchone()
            self._append_event(
                conn,
                job_id=str(claimed["job_id"]),
                tenant_principal_id=str(claimed["tenant_principal_id"]),
                event_type="lease_claimed",
                status="leased",
                attempt_count=int(claimed["attempt_count"]),
                actor_principal_id=trusted_worker_principal_id,
            )
            conn.commit()
            return self._decode(claimed)

    def finish_attempt(
        self,
        *,
        worker_principal: VerifiedServicePrincipal,
        job_id: UUID,
        lease_token: UUID,
        succeeded: bool,
        now: datetime | None = None,
    ) -> GpuJobReservation:
        """Finish a claimed attempt; retry within the bounded job policy or fail closed."""
        self._require_capability(worker_principal, "gpu:jobs:work")
        trusted_worker_principal_id = worker_principal.principal_id
        with self._lock, closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT * FROM gpu_job_reservations WHERE job_id=?",
                (str(job_id),),
            ).fetchone()
            if row is None:
                raise LookupError("GPU job reservation not found.")
            if (
                row["status"] != "leased"
                or row["lease_owner"] != trusted_worker_principal_id
                or row["lease_token"] != str(lease_token)
            ):
                raise PermissionError("Worker identity or active lease does not match.")
            current = now or datetime.now(UTC)
            if current.tzinfo is None:
                raise ValueError("Attempt timestamps must be timezone-aware.")
            if datetime.fromisoformat(row["lease_until"]) <= current.astimezone(UTC):
                raise PermissionError("Worker lease has expired.")
            job = GpuJobSpec.model_validate_json(row["job_json"])
            if job.pool not in worker_principal.worker_pools:
                raise PermissionError("Worker identity is not authorized for this job pool.")
            if row["cancellation_requested"]:
                next_status = "cancelled"
            elif succeeded:
                next_status = "succeeded"
            elif int(row["attempt_count"]) < job.max_attempts:
                next_status = "queued"
            else:
                next_status = "failed"
            conn.execute(
                """UPDATE gpu_job_reservations SET status=?, lease_owner=NULL,
                   lease_token=NULL, lease_until=NULL WHERE job_id=?""",
                (next_status, str(job_id)),
            )
            event_type = (
                "cancellation_acknowledged"
                if row["cancellation_requested"]
                else "attempt_succeeded"
                if succeeded
                else "attempt_failed"
            )
            self._append_event(
                conn,
                job_id=str(job_id),
                tenant_principal_id=str(row["tenant_principal_id"]),
                event_type=event_type,
                status=next_status,
                attempt_count=int(row["attempt_count"]),
                actor_principal_id=trusted_worker_principal_id,
            )
            result = conn.execute(
                "SELECT * FROM gpu_job_reservations WHERE job_id=?",
                (str(job_id),),
            ).fetchone()
            conn.commit()
            return self._decode(result)

    def lease_is_active(
        self,
        *,
        worker_principal: VerifiedServicePrincipal,
        job_id: UUID,
        lease_token: UUID,
        now: datetime | None = None,
    ) -> bool:
        """Check one worker's lease without exposing tenant job data."""
        self._require_capability(worker_principal, "gpu:jobs:work")
        current = now or datetime.now(UTC)
        if current.tzinfo is None:
            raise ValueError("Lease timestamps must be timezone-aware.")
        with closing(self._connect()) as conn:
            row = conn.execute(
                """SELECT status, cancellation_requested, lease_owner, lease_token, lease_until
                   FROM gpu_job_reservations WHERE job_id=?""",
                (str(job_id),),
            ).fetchone()
        return bool(
            row is not None
            and row["status"] == "leased"
            and not row["cancellation_requested"]
            and row["lease_owner"] == worker_principal.principal_id
            and row["lease_token"] == str(lease_token)
            and row["lease_until"] is not None
            and datetime.fromisoformat(row["lease_until"]) > current.astimezone(UTC)
        )

    def record_cost_settlement(
        self,
        *,
        worker_principal: VerifiedServicePrincipal,
        receipt: GpuCostSettlementReceipt,
        receipt_sha256: str,
        now: datetime | None = None,
    ) -> GpuCostSettlementRecord:
        """Append a verified provider receipt once for its tenant job attempt."""
        self._require_capability(worker_principal, "gpu:jobs:work")
        if not worker_principal.worker_pools:
            raise PermissionError("GPU worker identity has no authorized pools.")
        if receipt_sha256 != receipt.receipt_sha256():
            raise ValueError("Verified settlement digest does not match the receipt envelope.")
        recorded_at = now or datetime.now(UTC)
        if recorded_at.tzinfo is None:
            raise ValueError("Settlement recording time must be timezone-aware.")
        recorded_at_text = _event_timestamp(recorded_at)
        with self._lock, closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            job = conn.execute(
                "SELECT tenant_principal_id, worker_pool, attempt_count, status FROM gpu_job_reservations WHERE job_id=?",
                (str(receipt.job_id),),
            ).fetchone()
            if job is None or job["tenant_principal_id"] != receipt.tenant_principal_id:
                conn.rollback()
                raise LookupError("GPU job reservation not found for settlement tenant.")
            if job["worker_pool"] not in worker_principal.worker_pools:
                conn.rollback()
                raise PermissionError("GPU worker identity is not authorized for this job pool.")
            if int(job["attempt_count"]) < receipt.attempt_count:
                conn.rollback()
                raise ValueError("Provider settlement attempt has not completed in the GPU ledger.")
            if job["status"] == "leased" and int(job["attempt_count"]) == receipt.attempt_count:
                conn.rollback()
                raise ValueError("Cannot settle a provider attempt before its lease has finished.")
            by_receipt = conn.execute(
                """SELECT * FROM gpu_cost_settlements
                   WHERE tenant_principal_id=? AND provider_id=? AND receipt_id=?""",
                (receipt.tenant_principal_id, receipt.provider_id, str(receipt.receipt_id)),
            ).fetchone()
            by_attempt = conn.execute(
                """SELECT * FROM gpu_cost_settlements
                   WHERE tenant_principal_id=? AND job_id=? AND attempt_count=?""",
                (receipt.tenant_principal_id, str(receipt.job_id), receipt.attempt_count),
            ).fetchone()
            if by_receipt is not None or by_attempt is not None:
                existing = by_receipt or by_attempt
                if (
                    existing["receipt_sha256"] != receipt_sha256
                    or str(existing["receipt_id"]) != str(receipt.receipt_id)
                ):
                    conn.rollback()
                    raise GpuCostSettlementConflict(
                        "GPU attempt already has a conflicting provider settlement receipt."
                    )
                conn.commit()
                return GpuCostSettlementRecord(
                    provider_id=existing["provider_id"],
                    receipt_id=UUID(str(existing["receipt_id"])),
                    job_id=UUID(str(existing["job_id"])),
                    tenant_principal_id=existing["tenant_principal_id"],
                    attempt_count=int(existing["attempt_count"]),
                    receipt_sha256=existing["receipt_sha256"],
                    recorded_at=existing["recorded_at"],
                )
            conn.execute(
                """INSERT INTO gpu_cost_settlements
                   (tenant_principal_id, job_id, provider_id, receipt_id, attempt_count,
                    receipt_sha256, receipt_json, recorded_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    receipt.tenant_principal_id,
                    str(receipt.job_id),
                    receipt.provider_id,
                    str(receipt.receipt_id),
                    receipt.attempt_count,
                    receipt_sha256,
                    receipt.model_dump_json(),
                    recorded_at_text,
                ),
            )
            conn.commit()
        return GpuCostSettlementRecord(
            provider_id=receipt.provider_id,
            receipt_id=receipt.receipt_id,
            job_id=receipt.job_id,
            tenant_principal_id=receipt.tenant_principal_id,
            attempt_count=receipt.attempt_count,
            receipt_sha256=receipt_sha256,
            recorded_at=recorded_at.astimezone(UTC),
        )

    def cost_settlement_totals(
        self,
        *,
        principal: VerifiedServicePrincipal,
        job_ids: tuple[UUID, ...],
    ) -> tuple[int, Decimal]:
        """Return verified-envelope count and provider-reported amounts for one tenant sample."""
        self._require_capability(principal, "gpu:jobs:read")
        tenant_id = principal.tenant_principal_id
        if not tenant_id:
            raise PermissionError("Verified principal has no tenant binding.")
        if not job_ids:
            return 0, Decimal("0")
        placeholders = ",".join("?" for _ in job_ids)
        with closing(self._connect()) as conn:
            rows = conn.execute(
                f"""SELECT tenant_principal_id, job_id, receipt_sha256, receipt_json
                    FROM gpu_cost_settlements WHERE tenant_principal_id=?
                    AND job_id IN ({placeholders})""",
                (tenant_id, *(str(job_id) for job_id in job_ids)),
            ).fetchall()
        total = Decimal("0")
        for row in rows:
            try:
                receipt = GpuCostSettlementReceipt.model_validate_json(row["receipt_json"])
            except ValueError as exc:
                raise GpuJobConflict("GPU settlement history failed integrity verification.") from exc
            if (
                receipt.tenant_principal_id != tenant_id
                or str(receipt.job_id) != str(row["job_id"])
                or receipt.receipt_sha256() != row["receipt_sha256"]
            ):
                raise GpuJobConflict("GPU settlement history failed integrity verification.")
            total += receipt.actual_cost_usd
        return len(rows), total

    @staticmethod
    def _require_capability(principal: VerifiedServicePrincipal, capability: str) -> None:
        if capability not in principal.capabilities:
            raise PermissionError(f"Verified service principal lacks capability {capability!r}.")

    def get(self, *, principal: VerifiedServicePrincipal, job_id: UUID) -> GpuJobReservation | None:
        """Read a reservation only within its server-resolved principal scope."""
        self._require_capability(principal, "gpu:jobs:read")
        if not principal.tenant_principal_id:
            raise PermissionError("Verified principal has no tenant binding.")
        with closing(self._connect()) as conn:
            row = conn.execute(
                """SELECT r.* FROM gpu_job_reservations r
                   WHERE r.job_id=? AND r.tenant_principal_id=?""",
                (str(job_id), principal.tenant_principal_id),
            ).fetchone()
        return self._decode(row) if row is not None else None

    def list_events(
        self,
        *,
        principal: VerifiedServicePrincipal,
        job_id: UUID,
    ) -> tuple[GpuJobEvent, ...]:
        """Read append-only lifecycle events only inside the verified tenant scope."""
        self._require_capability(principal, "gpu:jobs:read")
        if not principal.tenant_principal_id:
            raise PermissionError("Verified principal has no tenant binding.")
        with closing(self._connect()) as conn:
            reservation = conn.execute(
                "SELECT 1 FROM gpu_job_reservations WHERE job_id=? AND tenant_principal_id=?",
                (str(job_id), principal.tenant_principal_id),
            ).fetchone()
            if reservation is None:
                raise LookupError("GPU job reservation not found for trusted principal.")
            rows = conn.execute(
                """SELECT * FROM gpu_job_events
                   WHERE tenant_principal_id=? AND job_id=? ORDER BY event_sequence ASC""",
                (principal.tenant_principal_id, str(job_id)),
            ).fetchall()
        try:
            events = tuple(self._decode_event(row) for row in rows)
        except (TypeError, ValueError, KeyError) as exc:
            raise GpuJobConflict("GPU event history failed integrity verification.") from exc
        if not verify_gpu_job_event_chain(events):
            raise GpuJobConflict("GPU event history failed integrity verification.")
        return events

    def list_for_tenant(
        self,
        *,
        principal: VerifiedServicePrincipal,
        limit: int,
        before: tuple[datetime, UUID] | None = None,
    ) -> list[GpuJobReservation]:
        """List a bounded, newest-first page within the verified tenant scope."""
        self._require_capability(principal, "gpu:jobs:read")
        if not principal.tenant_principal_id:
            raise PermissionError("Verified principal has no tenant binding.")
        if not 1 <= limit <= 101:
            raise ValueError("GPU job query size must be between 1 and 101.")
        with closing(self._connect()) as conn:
            if before is None:
                rows = conn.execute(
                    """SELECT * FROM gpu_job_reservations
                       WHERE tenant_principal_id=?
                       ORDER BY created_at DESC, job_id DESC LIMIT ?""",
                    (principal.tenant_principal_id, limit),
                ).fetchall()
            else:
                before_created_at, before_job_id = before
                rows = conn.execute(
                    """SELECT * FROM gpu_job_reservations
                       WHERE tenant_principal_id=?
                         AND (created_at<? OR (created_at=? AND job_id<?))
                       ORDER BY created_at DESC, job_id DESC LIMIT ?""",
                    (
                        principal.tenant_principal_id,
                        before_created_at.isoformat(),
                        before_created_at.isoformat(),
                        str(before_job_id),
                        limit,
                    ),
                ).fetchall()
        return [self._decode(row) for row in rows]

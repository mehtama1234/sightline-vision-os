"""PostgreSQL job ledger using the configured platform database."""

from __future__ import annotations

import re
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID, uuid4

from packages.core.service_identity import VerifiedServicePrincipal
from packages.storage.schema import POSTGRES_GPU_JOB_SCHEMA_SQL
from packages.workers.cost_settlement import (
    GpuCostSettlementConflict,
    GpuCostSettlementReceipt,
    GpuCostSettlementRecord,
    reconciled_gpu_job_budget_cost,
)
from packages.workers.job_contract import (
    GpuCostQuote,
    GpuJobSpec,
    TrustedTenantBudget,
    evaluate_gpu_admission,
)
from packages.workers.sqlite_job_ledger import (
    GpuJobConflict,
    GpuJobEvent,
    GpuJobReservation,
    SqliteGpuJobLedger,
    TenantBudgetPolicy,
    _event_timestamp,
    _gpu_event_sha256,
    verify_gpu_job_event_chain,
)


class PostgresGpuJobLedger:
    """Durable multi-connection ledger with row-locked per-tenant admission."""

    def __init__(self, database_url: str, *, schema: str = "public") -> None:
        if not database_url.startswith(("postgresql://", "postgres://")):
            raise ValueError("Postgres GPU job ledger requires a PostgreSQL URL.")
        if not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_]{0,62}", schema):
            raise ValueError("PostgreSQL schema must be a simple identifier.")
        self._database_url = database_url
        self._schema = schema
        with self._connect() as conn:
            if schema != "public":
                conn.execute(f'CREATE SCHEMA IF NOT EXISTS "{schema}"')
                conn.execute(f'SET search_path TO "{schema}"')
            # Keep PostgresRepository and this adapter on the same canonical DDL.
            conn.execute(POSTGRES_GPU_JOB_SCHEMA_SQL)
            event_columns = {
                str(row["column_name"])
                for row in conn.execute(
                    """SELECT column_name FROM information_schema.columns
                       WHERE table_schema=%s AND table_name='gpu_job_events'""",
                    (schema,),
                ).fetchall()
            }
            event_hash_columns = {
                "chain_index",
                "previous_event_sha256",
                "event_sha256",
            }
            if not event_hash_columns.issubset(event_columns):
                conn.execute(
                    f"DROP TRIGGER IF EXISTS gpu_job_events_reject_mutation ON {self._events}"
                )
                conn.execute(
                    f"ALTER TABLE {self._events} ADD COLUMN IF NOT EXISTS chain_index INTEGER"
                )
                conn.execute(
                    f"ALTER TABLE {self._events} ADD COLUMN IF NOT EXISTS "
                    "previous_event_sha256 CHAR(64)"
                )
                conn.execute(
                    f"ALTER TABLE {self._events} ADD COLUMN IF NOT EXISTS event_sha256 CHAR(64)"
                )
                rows = conn.execute(
                    f"SELECT * FROM {self._events} ORDER BY event_sequence ASC"
                ).fetchall()
                per_job: dict[UUID, tuple[int, str | None]] = {}
                for row in rows:
                    job_id = row["job_id"]
                    chain_index, previous_digest = per_job.get(job_id, (0, None))
                    chain_index += 1
                    digest = _gpu_event_sha256(
                        job_id=job_id,
                        tenant_principal_id=row["tenant_principal_id"],
                        chain_index=chain_index,
                        previous_event_sha256=previous_digest,
                        event_type=row["event_type"],
                        status=row["status"],
                        attempt_count=int(row["attempt_count"]),
                        actor_principal_id=row["actor_principal_id"],
                        created_at=row["created_at"],
                    )
                    conn.execute(
                        f"""UPDATE {self._events}
                           SET chain_index=%s, previous_event_sha256=%s, event_sha256=%s
                           WHERE event_sequence=%s""",
                        (chain_index, previous_digest, digest, row["event_sequence"]),
                    )
                    per_job[job_id] = (chain_index, digest)
                conn.execute(f"ALTER TABLE {self._events} ALTER COLUMN chain_index SET NOT NULL")
                conn.execute(f"ALTER TABLE {self._events} ALTER COLUMN event_sha256 SET NOT NULL")
            elif conn.execute(
                f"SELECT 1 FROM {self._events} WHERE chain_index IS NULL OR event_sha256 IS NULL LIMIT 1"
            ).fetchone() is not None:
                raise RuntimeError("GPU event history contains an incomplete integrity chain.")
            conn.execute(
                f"CREATE UNIQUE INDEX IF NOT EXISTS idx_gpu_job_events_job_chain_index "
                f"ON {self._events} (tenant_principal_id, job_id, chain_index)"
            )
            conn.execute(
                f"ALTER TABLE {self._jobs} ADD COLUMN IF NOT EXISTS "
                "cancellation_requested BOOLEAN NOT NULL DEFAULT FALSE"
            )
            conn.execute(
                f"ALTER TABLE {self._jobs} ADD COLUMN IF NOT EXISTS worker_pool TEXT"
            )
            conn.execute(
                f"UPDATE {self._jobs} SET worker_pool=job_json->>'pool' WHERE worker_pool IS NULL"
            )
            conn.execute(f"ALTER TABLE {self._jobs} ALTER COLUMN worker_pool SET NOT NULL")
            conn.execute(
                f"CREATE INDEX IF NOT EXISTS idx_gpu_job_reservations_pool_queue "
                f"ON {self._jobs} (status, worker_pool, created_at, job_id)"
            )
            conn.execute(
                f"""CREATE OR REPLACE FUNCTION \"{self._schema}\".reject_gpu_job_event_mutation()
                    RETURNS trigger LANGUAGE plpgsql AS $$
                    BEGIN RAISE EXCEPTION 'gpu_job_events is append-only'; END;
                    $$"""
            )
            conn.execute(f"LOCK TABLE {self._events} IN SHARE ROW EXCLUSIVE MODE")
            trigger = conn.execute(
                """SELECT 1 FROM pg_trigger
                   WHERE tgrelid=%s::regclass AND tgname=%s AND NOT tgisinternal""",
                (self._events, "gpu_job_events_reject_mutation"),
            ).fetchone()
            if trigger is None:
                conn.execute(
                    f"""CREATE TRIGGER gpu_job_events_reject_mutation
                        BEFORE UPDATE OR DELETE ON {self._events}
                        FOR EACH ROW EXECUTE FUNCTION
                        \"{self._schema}\".reject_gpu_job_event_mutation()"""
                )
            conn.execute(
                f"""CREATE OR REPLACE FUNCTION \"{self._schema}\".reject_gpu_settlement_mutation()
                    RETURNS trigger LANGUAGE plpgsql AS $$
                    BEGIN RAISE EXCEPTION 'gpu_cost_settlements is append-only'; END;
                    $$"""
            )
            settlement_trigger = conn.execute(
                """SELECT 1 FROM pg_trigger
                   WHERE tgrelid=%s::regclass AND tgname=%s AND NOT tgisinternal""",
                (self._settlements, "gpu_cost_settlements_reject_mutation"),
            ).fetchone()
            if settlement_trigger is None:
                conn.execute(
                    f"""CREATE TRIGGER gpu_cost_settlements_reject_mutation
                        BEFORE UPDATE OR DELETE ON {self._settlements}
                        FOR EACH ROW EXECUTE FUNCTION
                        \"{self._schema}\".reject_gpu_settlement_mutation()"""
                )

    def _connect(self) -> Any:
        try:
            import psycopg
            from psycopg.rows import dict_row
        except ImportError as exc:
            raise RuntimeError(
                "Postgres GPU jobs require the optional 'postgres' extra: psycopg[binary]>=3.2.0."
            ) from exc
        return psycopg.connect(self._database_url, row_factory=dict_row)

    @property
    def _policies(self) -> str:
        return f'"{self._schema}".gpu_tenant_budget_policies'

    @property
    def _jobs(self) -> str:
        return f'"{self._schema}".gpu_job_reservations'

    @property
    def _events(self) -> str:
        return f'"{self._schema}".gpu_job_events'

    @property
    def _settlements(self) -> str:
        return f'"{self._schema}".gpu_cost_settlements'

    def _append_event(
        self,
        conn: Any,
        *,
        job_id: UUID,
        tenant_principal_id: str,
        event_type: str,
        status: str,
        attempt_count: int,
        actor_principal_id: str,
        created_at: datetime | None = None,
    ) -> None:
        event_time = created_at or datetime.now(UTC)
        prior = conn.execute(
            f"""SELECT chain_index, event_sha256 FROM {self._events}
                WHERE tenant_principal_id=%s AND job_id=%s
                ORDER BY chain_index DESC LIMIT 1""",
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
            f"""INSERT INTO {self._events}
               (job_id, tenant_principal_id, event_type, status, attempt_count,
                actor_principal_id, created_at, chain_index, previous_event_sha256, event_sha256)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            (
                job_id,
                tenant_principal_id,
                event_type,
                status,
                attempt_count,
                actor_principal_id,
                event_time,
                chain_index,
                previous_digest,
                event_digest,
            ),
        )

    @staticmethod
    def _decode_event(row: dict[str, Any]) -> GpuJobEvent:
        return GpuJobEvent(
            event_sequence=int(row["event_sequence"]),
            job_id=row["job_id"],
            tenant_principal_id=row["tenant_principal_id"],
            chain_index=int(row["chain_index"]),
            previous_event_sha256=row["previous_event_sha256"],
            event_sha256=str(row["event_sha256"]),
            event_type=row["event_type"],
            status=row["status"],
            attempt_count=int(row["attempt_count"]),
            actor_principal_id=row["actor_principal_id"],
            created_at=row["created_at"],
        )

    @staticmethod
    def _require_capability(principal: VerifiedServicePrincipal, capability: str) -> None:
        SqliteGpuJobLedger._require_capability(principal, capability)

    @staticmethod
    def _decode(row: dict[str, Any]) -> GpuJobReservation:
        return SqliteGpuJobLedger._decode(row)

    def set_budget_policy(
        self, *, trusted_principal_id: str, policy: TenantBudgetPolicy
    ) -> None:
        if trusted_principal_id != policy.tenant_principal_id:
            raise PermissionError("Trusted principal does not match budget tenant.")
        with self._connect() as conn:
            conn.execute(
                f"""INSERT INTO {self._policies}
                   (tenant_principal_id, policy_revision, per_job_limit_usd,
                    daily_limit_usd, max_active_jobs)
                   VALUES (%s, %s, %s, %s, %s)
                   ON CONFLICT (tenant_principal_id) DO UPDATE SET
                   policy_revision=EXCLUDED.policy_revision,
                   per_job_limit_usd=EXCLUDED.per_job_limit_usd,
                   daily_limit_usd=EXCLUDED.daily_limit_usd,
                   max_active_jobs=EXCLUDED.max_active_jobs""",
                (
                    policy.tenant_principal_id,
                    policy.policy_revision,
                    policy.per_job_limit_usd,
                    policy.daily_limit_usd,
                    policy.max_active_jobs,
                ),
            )

    def reserve(
        self,
        *,
        principal: VerifiedServicePrincipal,
        job: GpuJobSpec,
        quote: GpuCostQuote,
        utc_day: date | None = None,
    ) -> GpuJobReservation:
        self._require_capability(principal, "gpu:jobs:submit")
        tenant_id = principal.tenant_principal_id
        if not tenant_id or tenant_id != job.tenant_principal_id:
            raise PermissionError("Verified service principal is not bound to this job tenant.")
        day = utc_day or datetime.now(UTC).date()
        request_sha256 = SqliteGpuJobLedger._request_digest(job)
        with self._connect() as conn:
            # A per-tenant policy row serializes all reservations, preventing two
            # concurrent connections from spending the same daily allowance.
            policy = conn.execute(
                f"SELECT * FROM {self._policies} WHERE tenant_principal_id=%s FOR UPDATE",
                (tenant_id,),
            ).fetchone()
            if policy is None:
                raise PermissionError("No server-provisioned budget policy exists for principal.")
            existing = conn.execute(
                f"SELECT * FROM {self._jobs} WHERE tenant_principal_id=%s AND idempotency_key=%s",
                (tenant_id, job.idempotency_key),
            ).fetchone()
            if existing is not None:
                if existing["request_sha256"] != request_sha256:
                    raise GpuJobConflict("Idempotency key was reused for a different job request.")
                return self._decode(existing)
            collision = conn.execute(
                f"SELECT 1 FROM {self._jobs} WHERE job_id=%s", (job.job_id,)
            ).fetchone()
            if collision:
                raise GpuJobConflict("Job ID is already bound to another reservation.")
            usage = conn.execute(
                f"""SELECT COUNT(*) AS active_jobs FROM {self._jobs}
                    WHERE tenant_principal_id=%s AND utc_day=%s
                      AND status IN ('queued', 'leased')""",
                (tenant_id, day),
            ).fetchone()
            held_rows = conn.execute(
                f"""SELECT r.job_id, r.status, r.attempt_count, r.decision_json,
                           s.receipt_sha256, s.receipt_json
                    FROM {self._jobs} r
                    LEFT JOIN {self._settlements} s
                      ON s.tenant_principal_id=r.tenant_principal_id AND s.job_id=r.job_id
                    WHERE r.tenant_principal_id=%s AND r.utc_day=%s
                      AND (r.status IN ('queued', 'leased', 'succeeded', 'failed')
                           OR (r.status='cancelled' AND r.attempt_count>0))
                    ORDER BY r.job_id, s.attempt_count""",
                (tenant_id, day),
            ).fetchall()
            job_costs: dict[str, tuple[Decimal, str, int, list[GpuCostSettlementReceipt]]] = {}
            for row in held_rows:
                job_id = str(row["job_id"])
                if job_id not in job_costs:
                    decision = row["decision_json"]
                    job_costs[job_id] = (
                        Decimal(str(decision["estimated_cost_usd"])),
                        str(row["status"]),
                        int(row["attempt_count"]),
                        [],
                    )
                if row["receipt_json"] is not None:
                    receipt_json = row["receipt_json"]
                    try:
                        receipt = (
                            GpuCostSettlementReceipt.model_validate(receipt_json)
                            if isinstance(receipt_json, dict)
                            else GpuCostSettlementReceipt.model_validate_json(receipt_json)
                        )
                    except ValueError as exc:
                        raise GpuJobConflict(
                            "GPU settlement history failed integrity verification."
                        ) from exc
                    if (
                        receipt.tenant_principal_id != tenant_id
                        or str(receipt.job_id) != job_id
                        or receipt.receipt_sha256() != str(row["receipt_sha256"]).strip()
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
            budget = TrustedTenantBudget(
                tenant_principal_id=tenant_id,
                policy_revision=policy["policy_revision"],
                per_job_limit_usd=Decimal(str(policy["per_job_limit_usd"])),
                daily_remaining_usd=max(
                    Decimal("0"), Decimal(str(policy["daily_limit_usd"])) - held_cost
                ),
                max_active_jobs=int(policy["max_active_jobs"]),
                active_jobs=int(usage["active_jobs"]),
            )
            decision = evaluate_gpu_admission(job, quote, budget)
            status: Literal["queued", "rejected"] = "queued" if decision.accepted else "rejected"
            created_at = datetime.now(UTC)
            conn.execute(
                f"""INSERT INTO {self._jobs}
                   (job_id, tenant_principal_id, idempotency_key, request_sha256,
                    job_json, worker_pool, quote_json, decision_json, status, utc_day, created_at)
                   VALUES (%s, %s, %s, %s, %s::jsonb, %s, %s::jsonb, %s::jsonb, %s, %s, %s)""",
                (
                    job.job_id,
                    tenant_id,
                    job.idempotency_key,
                    request_sha256,
                    job.model_dump_json(),
                    job.pool,
                    quote.model_dump_json(),
                    decision.model_dump_json(),
                    status,
                    day,
                    created_at,
                ),
            )
            self._append_event(
                conn,
                job_id=job.job_id,
                tenant_principal_id=tenant_id,
                event_type="submitted" if decision.accepted else "admission_rejected",
                status=status,
                attempt_count=0,
                actor_principal_id=principal.principal_id,
                created_at=created_at,
            )
            return GpuJobReservation(
                job=job,
                quote=quote,
                decision=decision,
                status=status,
                utc_day=day,
                created_at=created_at,
            )

    def cancel(self, *, principal: VerifiedServicePrincipal, job_id: UUID) -> GpuJobReservation:
        self._require_capability(principal, "gpu:jobs:cancel")
        tenant_id = principal.tenant_principal_id
        if not tenant_id:
            raise PermissionError("Verified principal has no tenant binding.")
        with self._connect() as conn:
            row = conn.execute(
                f"SELECT * FROM {self._jobs} WHERE job_id=%s AND tenant_principal_id=%s FOR UPDATE",
                (job_id, tenant_id),
            ).fetchone()
            if row is None:
                raise LookupError("GPU job reservation not found for verified principal.")
            if row["status"] == "queued":
                row = conn.execute(
                    f"""UPDATE {self._jobs} SET status='cancelled', lease_owner=NULL,
                       lease_token=NULL, lease_until=NULL WHERE job_id=%s RETURNING *""",
                    (job_id,),
                ).fetchone()
                self._append_event(
                    conn,
                    job_id=job_id,
                    tenant_principal_id=tenant_id,
                    event_type="queued_cancelled",
                    status="cancelled",
                    attempt_count=int(row["attempt_count"]),
                    actor_principal_id=principal.principal_id,
                )
            elif row["status"] == "leased" and not row["cancellation_requested"]:
                row = conn.execute(
                    f"""UPDATE {self._jobs} SET cancellation_requested=TRUE
                        WHERE job_id=%s RETURNING *""",
                    (job_id,),
                ).fetchone()
                self._append_event(
                    conn,
                    job_id=job_id,
                    tenant_principal_id=tenant_id,
                    event_type="cancellation_requested",
                    status="leased",
                    attempt_count=int(row["attempt_count"]),
                    actor_principal_id=principal.principal_id,
                )
            return self._decode(row)

    def claim_next(
        self,
        *,
        worker_principal: VerifiedServicePrincipal,
        lease_seconds: int = 60,
        now: datetime | None = None,
    ) -> GpuJobReservation | None:
        self._require_capability(worker_principal, "gpu:jobs:work")
        if not 1 <= lease_seconds <= 3600:
            raise ValueError("Lease duration must be between 1 and 3600 seconds.")
        current = now or datetime.now(UTC)
        if current.tzinfo is None:
            raise ValueError("Lease timestamps must be timezone-aware.")
        current = current.astimezone(UTC)
        allowed_pools = tuple(sorted(worker_principal.worker_pools))
        if not allowed_pools:
            raise PermissionError("GPU worker identity has no allowed pool scope.")
        with self._connect() as conn:
            expired = conn.execute(
                f"""SELECT job_id, tenant_principal_id, job_json, attempt_count,
                           cancellation_requested FROM {self._jobs}
                    WHERE status='leased' AND lease_until<=%s FOR UPDATE""",
                (current,),
            ).fetchall()
            for row in expired:
                job = GpuJobSpec.model_validate(row["job_json"])
                if row["cancellation_requested"]:
                    next_status = "cancelled"
                else:
                    next_status = "queued" if int(row["attempt_count"]) < job.max_attempts else "failed"
                conn.execute(
                    f"""UPDATE {self._jobs} SET status=%s, lease_owner=NULL,
                       lease_token=NULL, lease_until=NULL WHERE job_id=%s""",
                    (next_status, row["job_id"]),
                )
                self._append_event(
                    conn,
                    job_id=row["job_id"],
                    tenant_principal_id=str(row["tenant_principal_id"]),
                    event_type="lease_recovered",
                    status=next_status,
                    attempt_count=int(row["attempt_count"]),
                    actor_principal_id="lease-recovery",
                )
            row = conn.execute(
                f"""SELECT * FROM {self._jobs} WHERE status='queued' AND worker_pool=ANY(%s)
                    ORDER BY created_at ASC, job_id ASC LIMIT 1 FOR UPDATE SKIP LOCKED""",
                (list(allowed_pools),),
            ).fetchone()
            if row is None:
                return None
            lease_token = uuid4()
            lease_until = current + timedelta(seconds=lease_seconds)
            claimed = conn.execute(
                f"""UPDATE {self._jobs} SET status='leased',
                   attempt_count=attempt_count+1, lease_owner=%s,
                   lease_token=%s, lease_until=%s WHERE job_id=%s RETURNING *""",
                (worker_principal.principal_id, lease_token, lease_until, row["job_id"]),
            ).fetchone()
            self._append_event(
                conn,
                job_id=claimed["job_id"],
                tenant_principal_id=str(claimed["tenant_principal_id"]),
                event_type="lease_claimed",
                status="leased",
                attempt_count=int(claimed["attempt_count"]),
                actor_principal_id=worker_principal.principal_id,
            )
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
        self._require_capability(worker_principal, "gpu:jobs:work")
        with self._connect() as conn:
            row = conn.execute(
                f"SELECT * FROM {self._jobs} WHERE job_id=%s FOR UPDATE", (job_id,)
            ).fetchone()
            if row is None:
                raise LookupError("GPU job reservation not found.")
            if (
                row["status"] != "leased"
                or row["lease_owner"] != worker_principal.principal_id
                or row["lease_token"] != lease_token
            ):
                raise PermissionError("Worker identity or active lease does not match.")
            current = now or datetime.now(UTC)
            if current.tzinfo is None:
                raise ValueError("Attempt timestamps must be timezone-aware.")
            if row["lease_until"] <= current.astimezone(UTC):
                raise PermissionError("Worker lease has expired.")
            job = GpuJobSpec.model_validate(row["job_json"])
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
            finished = conn.execute(
                f"""UPDATE {self._jobs} SET status=%s, lease_owner=NULL,
                   lease_token=NULL, lease_until=NULL WHERE job_id=%s RETURNING *""",
                (next_status, job_id),
            ).fetchone()
            event_type = (
                "cancellation_acknowledged"
                if row["cancellation_requested"]
                else "attempt_succeeded"
                if succeeded
                else "attempt_failed"
            )
            self._append_event(
                conn,
                job_id=job_id,
                tenant_principal_id=str(row["tenant_principal_id"]),
                event_type=event_type,
                status=next_status,
                attempt_count=int(row["attempt_count"]),
                actor_principal_id=worker_principal.principal_id,
            )
            return self._decode(finished)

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
        current = current.astimezone(UTC)
        with self._connect() as conn:
            row = conn.execute(
                f"""SELECT status, cancellation_requested, lease_owner, lease_token, lease_until
                    FROM {self._jobs}
                    WHERE job_id=%s""",
                (job_id,),
            ).fetchone()
        return bool(
            row is not None
            and row["status"] == "leased"
            and not row["cancellation_requested"]
            and row["lease_owner"] == worker_principal.principal_id
            and row["lease_token"] == lease_token
            and row["lease_until"] is not None
            and row["lease_until"] > current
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
        with self._connect() as conn:
            policy = conn.execute(
                f"SELECT tenant_principal_id FROM {self._policies} "
                "WHERE tenant_principal_id=%s FOR UPDATE",
                (receipt.tenant_principal_id,),
            ).fetchone()
            if policy is None:
                raise LookupError("GPU tenant budget policy was not found for settlement.")
            job = conn.execute(
                f"""SELECT tenant_principal_id, worker_pool, attempt_count, status
                    FROM {self._jobs} WHERE job_id=%s FOR UPDATE""",
                (receipt.job_id,),
            ).fetchone()
            if job is None or job["tenant_principal_id"] != receipt.tenant_principal_id:
                raise LookupError("GPU job reservation not found for settlement tenant.")
            if job["worker_pool"] not in worker_principal.worker_pools:
                raise PermissionError("GPU worker identity is not authorized for this job pool.")
            if int(job["attempt_count"]) < receipt.attempt_count:
                raise ValueError("Provider settlement attempt has not completed in the GPU ledger.")
            if job["status"] == "leased" and int(job["attempt_count"]) == receipt.attempt_count:
                raise ValueError("Cannot settle a provider attempt before its lease has finished.")
            by_receipt = conn.execute(
                f"""SELECT * FROM {self._settlements}
                    WHERE tenant_principal_id=%s AND provider_id=%s AND receipt_id=%s""",
                (receipt.tenant_principal_id, receipt.provider_id, receipt.receipt_id),
            ).fetchone()
            by_attempt = conn.execute(
                f"""SELECT * FROM {self._settlements}
                    WHERE tenant_principal_id=%s AND job_id=%s AND attempt_count=%s""",
                (receipt.tenant_principal_id, receipt.job_id, receipt.attempt_count),
            ).fetchone()
            if by_receipt is not None or by_attempt is not None:
                existing = by_receipt or by_attempt
                if (
                    existing["receipt_sha256"].strip() != receipt_sha256
                    or existing["receipt_id"] != receipt.receipt_id
                ):
                    raise GpuCostSettlementConflict(
                        "GPU attempt already has a conflicting provider settlement receipt."
                    )
                return GpuCostSettlementRecord(
                    provider_id=existing["provider_id"],
                    receipt_id=existing["receipt_id"],
                    job_id=existing["job_id"],
                    tenant_principal_id=existing["tenant_principal_id"],
                    attempt_count=int(existing["attempt_count"]),
                    receipt_sha256=existing["receipt_sha256"].strip(),
                    recorded_at=existing["recorded_at"],
                )
            try:
                conn.execute(
                    f"""INSERT INTO {self._settlements}
                        (tenant_principal_id, job_id, provider_id, receipt_id, attempt_count,
                         receipt_sha256, receipt_json, recorded_at)
                        VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s)""",
                    (
                        receipt.tenant_principal_id,
                        receipt.job_id,
                        receipt.provider_id,
                        receipt.receipt_id,
                        receipt.attempt_count,
                        receipt_sha256,
                        receipt.model_dump_json(),
                        recorded_at.astimezone(UTC),
                    ),
                )
            except Exception as exc:
                if getattr(exc, "sqlstate", None) == "23505":
                    raise GpuCostSettlementConflict(
                        "GPU attempt already has a conflicting provider settlement receipt."
                    ) from exc
                raise
        return GpuCostSettlementRecord(
            provider_id=receipt.provider_id,
            receipt_id=receipt.receipt_id,
            job_id=receipt.job_id,
            tenant_principal_id=receipt.tenant_principal_id,
            attempt_count=receipt.attempt_count,
            receipt_sha256=receipt_sha256,
            recorded_at=recorded_at,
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
        with self._connect() as conn:
            rows = conn.execute(
                f"""SELECT tenant_principal_id, job_id, receipt_sha256, receipt_json
                    FROM {self._settlements} WHERE tenant_principal_id=%s
                    AND job_id = ANY(%s)""",
                (tenant_id, list(job_ids)),
            ).fetchall()
        total = Decimal("0")
        for row in rows:
            receipt_json = row["receipt_json"]
            receipt = (
                GpuCostSettlementReceipt.model_validate(receipt_json)
                if isinstance(receipt_json, dict)
                else GpuCostSettlementReceipt.model_validate_json(receipt_json)
            )
            if (
                receipt.tenant_principal_id != tenant_id
                or receipt.job_id != row["job_id"]
                or receipt.receipt_sha256() != row["receipt_sha256"].strip()
            ):
                raise GpuJobConflict("GPU settlement history failed integrity verification.")
            total += receipt.actual_cost_usd
        return len(rows), total

    def get(self, *, principal: VerifiedServicePrincipal, job_id: UUID) -> GpuJobReservation | None:
        self._require_capability(principal, "gpu:jobs:read")
        tenant_id = principal.tenant_principal_id
        if not tenant_id:
            raise PermissionError("Verified principal has no tenant binding.")
        with self._connect() as conn:
            row = conn.execute(
                f"SELECT * FROM {self._jobs} WHERE job_id=%s AND tenant_principal_id=%s",
                (job_id, tenant_id),
            ).fetchone()
        return self._decode(row) if row is not None else None

    def list_events(
        self,
        *,
        principal: VerifiedServicePrincipal,
        job_id: UUID,
    ) -> tuple[GpuJobEvent, ...]:
        self._require_capability(principal, "gpu:jobs:read")
        tenant_id = principal.tenant_principal_id
        if not tenant_id:
            raise PermissionError("Verified principal has no tenant binding.")
        with self._connect() as conn:
            reservation = conn.execute(
                f"SELECT 1 FROM {self._jobs} WHERE job_id=%s AND tenant_principal_id=%s",
                (job_id, tenant_id),
            ).fetchone()
            if reservation is None:
                raise LookupError("GPU job reservation not found for verified principal.")
            rows = conn.execute(
                f"""SELECT * FROM {self._events} WHERE tenant_principal_id=%s AND job_id=%s
                    ORDER BY event_sequence ASC""",
                (tenant_id, job_id),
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
        tenant_id = principal.tenant_principal_id
        if not tenant_id:
            raise PermissionError("Verified principal has no tenant binding.")
        if not 1 <= limit <= 101:
            raise ValueError("GPU job query size must be between 1 and 101.")
        with self._connect() as conn:
            if before is None:
                rows = conn.execute(
                    f"""SELECT * FROM {self._jobs} WHERE tenant_principal_id=%s
                        ORDER BY created_at DESC, job_id DESC LIMIT %s""",
                    (tenant_id, limit),
                ).fetchall()
            else:
                before_created_at, before_job_id = before
                rows = conn.execute(
                    f"""SELECT * FROM {self._jobs} WHERE tenant_principal_id=%s
                        AND (created_at < %s OR (created_at = %s AND job_id < %s))
                        ORDER BY created_at DESC, job_id DESC LIMIT %s""",
                    (tenant_id, before_created_at, before_created_at, before_job_id, limit),
                ).fetchall()
        return [self._decode(row) for row in rows]

"""Dual-driver persistence repository (SQLite default + PostgreSQL 16/pgvector seam)."""

from __future__ import annotations

import json
import os
import sqlite3
import threading
import uuid
from abc import ABC, abstractmethod
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from packages.core.crypto import compute_params_hash
from packages.core.learning_consent import (
    learning_consent_history_state,
    validate_learning_consent_append,
    verify_learning_data_handling_policy,
)
from packages.core.learning_dataset import (
    validate_learning_dataset_append,
    verify_learning_dataset_history,
)
from packages.core.learning_evaluation import verify_learning_evaluation_result
from packages.core.models import AssetRecord, C2PAManifest, StorageBackend
from packages.storage.schema import POSTGRES_SCHEMA_SQL, SQLITE_SCHEMA_SQL

DEFAULT_TENANT_PRINCIPAL_ID = "sightline-local-default"

DEFAULT_DATABASE_URL = "sqlite:///data/sightline.db"
_SCOPED_IDEMPOTENCY_PREFIX = "__tenant_scoped_v1__:"
_MEANING_REVIEW_SEMANTIC_FIELDS = (
    "run_id",
    "claim_id",
    "parent_bundle_sha256",
    "reviewer_id",
    "decision",
    "review_status",
    "claims_allowed",
    "rationale",
)


def _scoped_idempotency_key(tenant_principal_id: str, idempotency_key: str) -> str:
    """Encode tenant identity into the stored key without changing receipt contracts."""
    payload = json.dumps([tenant_principal_id, idempotency_key], separators=(",", ":"))
    return f"{_SCOPED_IDEMPOTENCY_PREFIX}{payload}"


def _public_idempotency_key(stored_key: str, tenant_principal_id: str) -> str:
    """Decode new tenant-scoped keys while preserving legacy unscoped rows."""
    if stored_key.startswith(_SCOPED_IDEMPOTENCY_PREFIX):
        try:
            tenant, key = json.loads(stored_key[len(_SCOPED_IDEMPOTENCY_PREFIX) :])
        except (TypeError, ValueError):
            return stored_key
        if tenant == tenant_principal_id and isinstance(key, str):
            return key
    return stored_key


def _meaning_review_from_row(row: Any) -> dict[str, Any]:
    tenant_principal_id = str(row["tenant_principal_id"])
    receipt = {
        "schema_version": str(row["schema_version"]),
        "review_id": str(row["review_id"]),
        "run_id": str(row["run_id"]),
        "claim_id": str(row["claim_id"]),
        "parent_bundle_sha256": str(row["bundle_sha256"]),
        "idempotency_key": _public_idempotency_key(
            str(row["idempotency_key"]), tenant_principal_id
        ),
        "reviewer_id": str(row["reviewer_id"]),
        "decision": str(row["decision"]),
        "review_status": str(row["review_status"]),
        "claims_allowed": bool(row["claims_allowed"]),
        "rationale": str(row["rationale"]),
        "receipt_sha256": str(row["receipt_sha256"]),
        "created_at": row["created_at"].isoformat()
        if isinstance(row["created_at"], datetime)
        else str(row["created_at"]),
    }
    expected = compute_params_hash(
        {key: value for key, value in receipt.items() if key != "receipt_sha256"}
    )
    if receipt["receipt_sha256"] != expected:
        raise ValueError(f"Meaning Review receipt {receipt['review_id']} failed digest verification")
    return receipt


def _learning_consent_event_from_row(row: Any) -> dict[str, Any]:
    raw_event = row["event_json"]
    event = json.loads(str(raw_event)) if isinstance(raw_event, str) else dict(raw_event)
    if event.get("event_sha256") != str(row["event_sha256"]):
        raise ValueError("Stored learning consent event digest does not match its index.")
    return event


def _learning_dataset_manifest_from_row(row: Any) -> dict[str, Any]:
    raw_manifest = row["manifest_json"]
    manifest = json.loads(str(raw_manifest)) if isinstance(raw_manifest, str) else dict(raw_manifest)
    if manifest.get("manifest_sha256") != str(row["manifest_sha256"]):
        raise ValueError("Stored learning dataset manifest digest does not match its index.")
    return manifest


def _learning_evaluation_result_from_row(row: Any) -> dict[str, Any]:
    raw_result = row["result_json"]
    result = json.loads(str(raw_result)) if isinstance(raw_result, str) else dict(raw_result)
    if result.get("result_sha256") != str(row["result_sha256"]):
        raise ValueError("Stored learning evaluation digest does not match its index.")
    if not verify_learning_evaluation_result(result):
        raise ValueError("Stored learning evaluation result failed verification.")
    return result


def _validate_learning_policy_registration(
    policy: dict[str, Any], *, tenant_principal_id: str
) -> None:
    if policy.get("tenant_principal_id") != tenant_principal_id:
        raise ValueError("Learning policy tenant does not match the authenticated tenant.")
    scopes = policy.get("allowed_use_scopes")
    controller = policy.get("controller_principal_id")
    revision = policy.get("policy_revision")
    if (
        not isinstance(scopes, list)
        or not scopes
        or not isinstance(controller, str)
        or not isinstance(revision, str)
        or not verify_learning_data_handling_policy(
            policy,
            tenant_principal_id=tenant_principal_id,
            controller_principal_id=controller,
            policy_revision=revision,
            use_scope=str(scopes[0]),
        )
    ):
        raise ValueError("Learning data-handling policy failed validation.")


def resolve_database_url(explicit_url: str | None = None) -> str:
    """Resolve SIGHTLINE_DATABASE_URL (default: sqlite:///data/sightline.db)."""
    if explicit_url is not None and explicit_url.strip():
        return explicit_url.strip()
    env_url = os.environ.get("SIGHTLINE_DATABASE_URL")
    if env_url and env_url.strip():
        return env_url.strip()
    return DEFAULT_DATABASE_URL


def _parse_sqlite_path(database_url: str) -> tuple[str, bool]:
    """Return `(sqlite_connect_target, is_memory)` for a sqlite:// URL."""
    if database_url in ("sqlite:///:memory:", "sqlite://:memory:", ":memory:"):
        return ":memory:", True
    if database_url.startswith("sqlite:///"):
        raw_path = database_url[len("sqlite:///") :]
        if raw_path == ":memory:":
            return ":memory:", True
        path = Path(raw_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        return str(path), False
    raise ValueError(
        f"Unsupported SQLite URL {database_url!r}. Expected 'sqlite:///path/to/db.sqlite' or 'sqlite:///:memory:'."
    )


class StorageRepository(ABC):
    """Abstract persistence repository for Sightline Vision OS v2."""

    backend_name: StorageBackend

    @abstractmethod
    def save_asset(
        self,
        record: AssetRecord,
        *,
        tenant_principal_id: str = DEFAULT_TENANT_PRINCIPAL_ID,
        filename: str | None = None,
        content_type: str | None = None,
        byte_size: int | None = None,
    ) -> AssetRecord:
        """Persist or return an existing SHA-256 pinned media asset."""

    @abstractmethod
    def get_asset(
        self,
        payload_sha256: str,
        *,
        tenant_principal_id: str = DEFAULT_TENANT_PRINCIPAL_ID,
    ) -> AssetRecord | None:
        """Retrieve a media asset by payload_sha256."""

    @abstractmethod
    def count_assets(self) -> int:
        """Return total persisted media assets."""

    @abstractmethod
    def save_run(
        self,
        *,
        run_id: str,
        product: str,
        worker_mode: str,
        bundle: dict[str, Any],
        response_payload: dict[str, Any],
        grounded_claims: list[dict[str, Any]] | None = None,
        tenant_principal_id: str = DEFAULT_TENANT_PRINCIPAL_ID,
    ) -> dict[str, Any]:
        """Atomically persist a tenant-owned run, bundle, and grounded claims."""

    @abstractmethod
    def list_runs(
        self,
        *,
        product: str | None = None,
        limit: int = 50,
        offset: int = 0,
        tenant_principal_id: str = DEFAULT_TENANT_PRINCIPAL_ID,
    ) -> tuple[list[dict[str, Any]], int]:
        """Return this tenant's `(run_summaries, total_matching)`."""

    @abstractmethod
    def get_run(
        self, run_id: str, *, tenant_principal_id: str = DEFAULT_TENANT_PRINCIPAL_ID
    ) -> dict[str, Any] | None:
        """Return full run details including evidence_bundle, grounded_claims, and flywheel_links."""

    @abstractmethod
    def get_evidence_bundle(
        self, bundle_sha256: str, *, tenant_principal_id: str = DEFAULT_TENANT_PRINCIPAL_ID
    ) -> dict[str, Any] | None:
        """Retrieve immutable Evidence Bundle JSON by its digest."""

    @abstractmethod
    def save_meaning_review(
        self, review: dict[str, Any], *, idempotency_key: str,
        tenant_principal_id: str = DEFAULT_TENANT_PRINCIPAL_ID
    ) -> tuple[dict[str, Any], bool]:
        """Append one reviewer receipt; return `(receipt, replayed)` for idempotent retries."""

    @abstractmethod
    def list_meaning_reviews(
        self, run_id: str, *, tenant_principal_id: str = DEFAULT_TENANT_PRINCIPAL_ID
    ) -> list[dict[str, Any]]:
        """Return append-only meaning-review receipts for a run, oldest first."""

    @abstractmethod
    def append_learning_consent_event(
        self,
        event: dict[str, Any],
        *,
        tenant_principal_id: str = DEFAULT_TENANT_PRINCIPAL_ID,
    ) -> tuple[dict[str, Any], bool]:
        """Append a validated consent event and return `(event, idempotent_replay)`."""

    @abstractmethod
    def list_learning_consent_events(
        self, consent_id: str, *, tenant_principal_id: str = DEFAULT_TENANT_PRINCIPAL_ID
    ) -> list[dict[str, Any]]:
        """Return and verify one tenant's grant/revocation chain."""

    @abstractmethod
    def register_learning_data_handling_policy(
        self,
        policy: dict[str, Any],
        *,
        tenant_principal_id: str = DEFAULT_TENANT_PRINCIPAL_ID,
    ) -> tuple[dict[str, Any], bool]:
        """Register an immutable tenant policy revision and return `(policy, replayed)`."""

    @abstractmethod
    def append_learning_dataset_revision(
        self, manifest: dict[str, Any], *, tenant_principal_id: str = DEFAULT_TENANT_PRINCIPAL_ID
    ) -> tuple[dict[str, Any], bool]:
        """Append an immutable manifest and return `(manifest, idempotent_replay)`."""

    @abstractmethod
    def list_learning_dataset_revisions(
        self, dataset_id: str, *, tenant_principal_id: str = DEFAULT_TENANT_PRINCIPAL_ID
    ) -> list[dict[str, Any]]:
        """Return and verify one tenant's dataset revision chain."""

    @abstractmethod
    def append_learning_evaluation_result(
        self, result: dict[str, Any], *, tenant_principal_id: str = DEFAULT_TENANT_PRINCIPAL_ID
    ) -> tuple[dict[str, Any], bool]:
        """Persist a verified tenant-bound evaluation receipt immutably."""

    @abstractmethod
    def get_learning_evaluation_result(
        self, evaluation_id: str, *, tenant_principal_id: str = DEFAULT_TENANT_PRINCIPAL_ID
    ) -> dict[str, Any] | None:
        """Read one verified evaluation receipt for its owning tenant."""

    @abstractmethod
    def save_flywheel_link(
        self,
        *,
        chain_id: str,
        step_index: int,
        source_product: str,
        target_product: str,
        parent_bundle_sha256: str,
        child_bundle_sha256: str,
        source_run_id: str,
        target_run_id: str,
        redaction_policy_version: str,
        tenant_principal_id: str = DEFAULT_TENANT_PRINCIPAL_ID,
    ) -> dict[str, Any]:
        """Persist a tenant-owned cross-product flywheel lineage link."""

    @abstractmethod
    def list_flywheel_links(self, chain_id: str | None = None, *, tenant_principal_id: str = DEFAULT_TENANT_PRINCIPAL_ID) -> list[dict[str, Any]]:
        """List flywheel lineage links, optionally filtered by chain_id."""

    @abstractmethod
    def close(self) -> None:
        """Release underlying database resources."""


class SqliteRepository(StorageRepository):
    """Thread-safe zero-config SQLite persistence repository (WAL mode on file DBs)."""

    backend_name: StorageBackend = "sqlite"

    def __init__(self, database_url: str = DEFAULT_DATABASE_URL) -> None:
        self._database_url = database_url
        target, is_memory = _parse_sqlite_path(database_url)
        self._target = target
        self._is_memory = is_memory
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(target, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.execute("PRAGMA foreign_keys = ON;")
            if not is_memory:
                self._conn.execute("PRAGMA journal_mode = WAL;")
            self._conn.executescript(SQLITE_SCHEMA_SQL)
            asset_columns = {
                str(row["name"])
                for row in self._conn.execute("PRAGMA table_info(media_assets)").fetchall()
            }
            if "tenant_principal_id" not in asset_columns:
                self._conn.execute("BEGIN")
                self._conn.execute("ALTER TABLE media_assets RENAME TO media_assets_legacy")
                self._conn.execute(
                    """CREATE TABLE media_assets (
                        tenant_principal_id TEXT NOT NULL,
                        asset_id TEXT NOT NULL,
                        payload_sha256 TEXT NOT NULL,
                        media_type TEXT NOT NULL,
                        storage_uri TEXT NOT NULL,
                        filename TEXT,
                        content_type TEXT,
                        byte_size INTEGER NOT NULL DEFAULT 0,
                        c2pa_verified INTEGER NOT NULL,
                        c2pa_manifest_json TEXT NOT NULL,
                        registered_at TEXT NOT NULL,
                        PRIMARY KEY (tenant_principal_id, payload_sha256),
                        UNIQUE (tenant_principal_id, asset_id)
                    )"""
                )
                self._conn.execute(
                    """INSERT INTO media_assets (
                        tenant_principal_id, asset_id, payload_sha256, media_type,
                        storage_uri, filename, content_type, byte_size, c2pa_verified,
                        c2pa_manifest_json, registered_at
                    ) SELECT ?, asset_id, payload_sha256, media_type, storage_uri,
                        filename, content_type, byte_size, c2pa_verified,
                        c2pa_manifest_json, registered_at FROM media_assets_legacy""",
                    (DEFAULT_TENANT_PRINCIPAL_ID,),
                )
                self._conn.execute("DROP TABLE media_assets_legacy")
                self._conn.commit()
            for table in ("pipeline_runs", "evidence_bundles", "meaning_reviews", "flywheel_links"):
                columns = {str(row["name"]) for row in self._conn.execute(f"PRAGMA table_info({table})").fetchall()}
                if "tenant_principal_id" not in columns:
                    self._conn.execute(
                        f"ALTER TABLE {table} ADD COLUMN tenant_principal_id TEXT NOT NULL DEFAULT '{DEFAULT_TENANT_PRINCIPAL_ID}'"
                    )
            self._conn.execute("CREATE INDEX IF NOT EXISTS idx_pipeline_runs_tenant_created ON pipeline_runs (tenant_principal_id, created_at DESC)")
            self._conn.execute("CREATE INDEX IF NOT EXISTS idx_evidence_bundles_tenant_sha ON evidence_bundles (tenant_principal_id, bundle_sha256)")
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_media_assets_tenant_asset "
                "ON media_assets (tenant_principal_id, asset_id)"
            )
            # Additive migration for local databases created before receipts
            # were explicitly versioned. Existing rows remain immutable.
            review_columns = {
                str(row["name"])
                for row in self._conn.execute("PRAGMA table_info(meaning_reviews)").fetchall()
            }
            if "schema_version" not in review_columns:
                self._conn.execute(
                    "ALTER TABLE meaning_reviews ADD COLUMN schema_version TEXT NOT NULL "
                    "DEFAULT 'meaning-review-v1'"
                )
            self._conn.commit()

    @property
    def database_url(self) -> str:
        return self._database_url

    def _row_to_asset(self, row: sqlite3.Row) -> AssetRecord:
        manifest = C2PAManifest.model_validate(json.loads(str(row["c2pa_manifest_json"])))
        return AssetRecord(
            asset_id=str(row["asset_id"]),
            media_type=row["media_type"],
            payload_sha256=str(row["payload_sha256"]),
            storage_uri=str(row["storage_uri"]),
            c2pa_verified=bool(row["c2pa_verified"]),
            c2pa_manifest=manifest,
            registered_at=str(row["registered_at"]),
            filename=row["filename"],
            content_type=row["content_type"],
            byte_size=int(row["byte_size"]) if row["byte_size"] is not None else None,
        )

    def save_asset(
        self,
        record: AssetRecord,
        *,
        tenant_principal_id: str = DEFAULT_TENANT_PRINCIPAL_ID,
        filename: str | None = None,
        content_type: str | None = None,
        byte_size: int | None = None,
    ) -> AssetRecord:
        eff_filename = filename if filename is not None else record.filename
        eff_content_type = content_type if content_type is not None else record.content_type
        eff_byte_size = byte_size if byte_size is not None else (record.byte_size or 0)
        with self._lock:
            existing = self.get_asset(
                record.payload_sha256,
                tenant_principal_id=tenant_principal_id,
            )
            if existing is not None:
                return existing
            self._conn.execute(
                """
                INSERT INTO media_assets (
                    tenant_principal_id, asset_id, payload_sha256, media_type, storage_uri,
                    filename, content_type, byte_size, c2pa_verified,
                    c2pa_manifest_json, registered_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    tenant_principal_id,
                    record.asset_id,
                    record.payload_sha256,
                    record.media_type,
                    record.storage_uri,
                    eff_filename,
                    eff_content_type,
                    int(eff_byte_size),
                    1 if record.c2pa_verified else 0,
                    json.dumps(record.c2pa_manifest.model_dump(mode="json"), separators=(",", ":")),
                    record.registered_at,
                ),
            )
            self._conn.commit()
        return record.model_copy(
            update={
                "filename": eff_filename,
                "content_type": eff_content_type,
                "byte_size": int(eff_byte_size),
            }
        )

    def get_asset(
        self,
        payload_sha256: str,
        *,
        tenant_principal_id: str = DEFAULT_TENANT_PRINCIPAL_ID,
    ) -> AssetRecord | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM media_assets WHERE tenant_principal_id = ? AND payload_sha256 = ?",
                (tenant_principal_id, payload_sha256),
            ).fetchone()
        if row is None:
            return None
        return self._row_to_asset(row)

    def count_assets(self) -> int:
        with self._lock:
            row = self._conn.execute("SELECT COUNT(*) AS cnt FROM media_assets").fetchone()
        return int(row["cnt"]) if row is not None else 0

    def save_run(
        self,
        *,
        run_id: str,
        product: str,
        worker_mode: str,
        bundle: dict[str, Any],
        response_payload: dict[str, Any],
        grounded_claims: list[dict[str, Any]] | None = None,
        tenant_principal_id: str = DEFAULT_TENANT_PRINCIPAL_ID,
    ) -> dict[str, Any]:
        created_at = datetime.now(UTC).isoformat()
        bundle_sha = str(bundle["bundle_sha256"])
        input_sha = str(bundle["input_sha256"])
        model_id = str(bundle["model_id"])
        params_hash = str(bundle["params_hash"])
        gate_status = str(bundle["gate_status"])
        review_status = str(bundle["review_status"])
        claims_allowed = bool(bundle["claims_allowed"])
        claims_list = (
            grounded_claims
            if grounded_claims is not None
            else list(bundle.get("grounded_claims") or [])
        )

        with self._lock:
            prior_run = self._conn.execute(
                "SELECT tenant_principal_id FROM pipeline_runs WHERE run_id = ?", (run_id,)
            ).fetchone()
            prior_bundle = self._conn.execute(
                "SELECT tenant_principal_id FROM evidence_bundles WHERE bundle_sha256 = ?", (bundle_sha,)
            ).fetchone()
            if prior_run is not None and prior_run["tenant_principal_id"] != tenant_principal_id:
                raise ValueError("run identifier is already owned by another tenant")
            if prior_bundle is not None and prior_bundle["tenant_principal_id"] != tenant_principal_id:
                raise ValueError("evidence bundle digest is already owned by another tenant")
            run_write = self._conn.execute(
                """
                INSERT INTO pipeline_runs (
                    tenant_principal_id, run_id, product, input_sha256, model_id, params_hash,
                    worker_mode, gate_status, review_status, claims_allowed,
                    bundle_sha256, response_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (run_id) DO UPDATE SET
                    product = excluded.product,
                    input_sha256 = excluded.input_sha256,
                    model_id = excluded.model_id,
                    params_hash = excluded.params_hash,
                    worker_mode = excluded.worker_mode,
                    gate_status = excluded.gate_status,
                    review_status = excluded.review_status,
                    claims_allowed = excluded.claims_allowed,
                    bundle_sha256 = excluded.bundle_sha256,
                    response_json = excluded.response_json,
                    created_at = excluded.created_at
                WHERE pipeline_runs.tenant_principal_id = excluded.tenant_principal_id
                """,
                (
                    tenant_principal_id,
                    run_id,
                    product,
                    input_sha,
                    model_id,
                    params_hash,
                    worker_mode,
                    gate_status,
                    review_status,
                    1 if claims_allowed else 0,
                    bundle_sha,
                    json.dumps(response_payload, separators=(",", ":")),
                    created_at,
                ),
            )
            if run_write.rowcount == 0:
                self._conn.rollback()
                raise ValueError("run identifier is already owned by another tenant")
            bundle_write = self._conn.execute(
                """
                INSERT INTO evidence_bundles (
                    tenant_principal_id, bundle_sha256, run_id, product, input_sha256,
                    gate_status, bundle_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (bundle_sha256) DO UPDATE SET
                    run_id = excluded.run_id,
                    product = excluded.product,
                    input_sha256 = excluded.input_sha256,
                    gate_status = excluded.gate_status,
                    bundle_json = excluded.bundle_json,
                    created_at = excluded.created_at
                WHERE evidence_bundles.tenant_principal_id = excluded.tenant_principal_id
                """,
                (
                    tenant_principal_id,
                    bundle_sha,
                    run_id,
                    product,
                    input_sha,
                    gate_status,
                    json.dumps(bundle, separators=(",", ":")),
                    created_at,
                ),
            )
            if bundle_write.rowcount == 0:
                self._conn.rollback()
                raise ValueError("evidence bundle digest is already owned by another tenant")
            self._conn.execute("DELETE FROM grounded_claims WHERE run_id = ?", (run_id,))
            for claim in claims_list:
                self._conn.execute(
                    """
                    INSERT INTO grounded_claims (
                        run_id, claim_id, claim_text, bbox_norm_json,
                        confidence, swap_test_pass, claims_allowed
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        run_id,
                        str(claim["claim_id"]),
                        str(claim["claim_text"]),
                        json.dumps(claim["bbox_norm"], separators=(",", ":")),
                        float(claim["confidence"]),
                        1 if claim["swap_test_pass"] else 0,
                        1 if claim["claims_allowed"] else 0,
                    ),
                )
            self._conn.commit()

        return {
            "run_id": run_id,
            "product": product,
            "input_sha256": input_sha,
            "model_id": model_id,
            "params_hash": params_hash,
            "worker_mode": worker_mode,
            "gate_status": gate_status,
            "review_status": review_status,
            "claims_allowed": claims_allowed,
            "bundle_sha256": bundle_sha,
            "created_at": created_at,
        }

    def list_runs(
        self,
        *,
        product: str | None = None,
        limit: int = 50,
        offset: int = 0,
        tenant_principal_id: str = DEFAULT_TENANT_PRINCIPAL_ID,
    ) -> tuple[list[dict[str, Any]], int]:
        clamped_limit = max(1, min(200, int(limit)))
        clamped_offset = max(0, int(offset))
        with self._lock:
            if product:
                total_row = self._conn.execute(
                    "SELECT COUNT(*) AS cnt FROM pipeline_runs WHERE tenant_principal_id = ? AND product = ?",
                    (tenant_principal_id, product),
                ).fetchone()
                rows = self._conn.execute(
                    """
                    SELECT run_id, product, input_sha256, model_id, params_hash,
                           worker_mode, gate_status, review_status, claims_allowed,
                           bundle_sha256, created_at
                    FROM pipeline_runs
                    WHERE tenant_principal_id = ? AND product = ?
                    ORDER BY created_at DESC, rowid DESC
                    LIMIT ? OFFSET ?
                    """,
                    (tenant_principal_id, product, clamped_limit, clamped_offset),
                ).fetchall()
            else:
                total_row = self._conn.execute(
                    "SELECT COUNT(*) AS cnt FROM pipeline_runs WHERE tenant_principal_id = ?", (tenant_principal_id,)
                ).fetchone()
                rows = self._conn.execute(
                    """
                    SELECT run_id, product, input_sha256, model_id, params_hash,
                           worker_mode, gate_status, review_status, claims_allowed,
                           bundle_sha256, created_at
                    FROM pipeline_runs
                    WHERE tenant_principal_id = ?
                    ORDER BY created_at DESC, rowid DESC
                    LIMIT ? OFFSET ?
                    """,
                    (tenant_principal_id, clamped_limit, clamped_offset),
                ).fetchall()

        total = int(total_row["cnt"]) if total_row is not None else 0
        items = [
            {
                "run_id": str(r["run_id"]),
                "product": str(r["product"]),
                "input_sha256": str(r["input_sha256"]),
                "model_id": str(r["model_id"]),
                "params_hash": str(r["params_hash"]),
                "worker_mode": str(r["worker_mode"]),
                "gate_status": str(r["gate_status"]),
                "review_status": str(r["review_status"]),
                "claims_allowed": bool(r["claims_allowed"]),
                "bundle_sha256": str(r["bundle_sha256"]),
                "created_at": str(r["created_at"]),
            }
            for r in rows
        ]
        return items, total

    def get_run(self, run_id: str, *, tenant_principal_id: str = DEFAULT_TENANT_PRINCIPAL_ID) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM pipeline_runs WHERE run_id = ? AND tenant_principal_id = ?",
                (run_id, tenant_principal_id),
            ).fetchone()
            if row is None:
                return None
            bundle_row = self._conn.execute(
                "SELECT bundle_json FROM evidence_bundles WHERE bundle_sha256 = ? AND tenant_principal_id = ?",
                (str(row["bundle_sha256"]), tenant_principal_id),
            ).fetchone()
            claim_rows = self._conn.execute(
                """
                SELECT claim_id, claim_text, bbox_norm_json, confidence,
                       swap_test_pass, claims_allowed
                FROM grounded_claims
                WHERE run_id = ?
                ORDER BY id ASC
                """,
                (run_id,),
            ).fetchall()
            link_rows = self._conn.execute(
                """
                SELECT link_id, chain_id, step_index, source_product, target_product,
                       parent_bundle_sha256, child_bundle_sha256, source_run_id,
                       target_run_id, redaction_policy_version, created_at
                FROM flywheel_links
                WHERE (source_run_id = ? OR target_run_id = ?)
                  AND tenant_principal_id = ?
                  AND source_run_id IN (SELECT run_id FROM pipeline_runs WHERE tenant_principal_id = ?)
                  AND target_run_id IN (SELECT run_id FROM pipeline_runs WHERE tenant_principal_id = ?)
                ORDER BY step_index ASC
                """,
                (run_id, run_id, tenant_principal_id, tenant_principal_id, tenant_principal_id),
            ).fetchall()

        response_payload = json.loads(str(row["response_json"]))
        evidence_bundle = (
            json.loads(str(bundle_row["bundle_json"]))
            if bundle_row is not None
            else response_payload.get("evidence_bundle")
        )
        grounded_claims = [
            {
                "claim_id": str(c["claim_id"]),
                "claim_text": str(c["claim_text"]),
                "bbox_norm": json.loads(str(c["bbox_norm_json"])),
                "confidence": float(c["confidence"]),
                "swap_test_pass": bool(c["swap_test_pass"]),
                "claims_allowed": bool(c["claims_allowed"]),
            }
            for c in claim_rows
        ]
        flywheel_links = [dict(link) for link in link_rows]
        reviews = self.list_meaning_reviews(run_id, tenant_principal_id=tenant_principal_id)

        return {
            "run_id": str(row["run_id"]),
            "product": str(row["product"]),
            "input_sha256": str(row["input_sha256"]),
            "model_id": str(row["model_id"]),
            "params_hash": str(row["params_hash"]),
            "worker_mode": str(row["worker_mode"]),
            "gate_status": str(row["gate_status"]),
            "review_status": str(row["review_status"]),
            "claims_allowed": bool(row["claims_allowed"]),
            "bundle_sha256": str(row["bundle_sha256"]),
            "created_at": str(row["created_at"]),
            "evidence_bundle": evidence_bundle,
            "grounded_claims": grounded_claims,
            "flywheel_links": flywheel_links,
            "meaning_reviews": reviews,
            "response": response_payload,
        }

    def get_evidence_bundle(self, bundle_sha256: str, *, tenant_principal_id: str = DEFAULT_TENANT_PRINCIPAL_ID) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT bundle_json FROM evidence_bundles WHERE bundle_sha256 = ? AND tenant_principal_id = ?",
                (bundle_sha256, tenant_principal_id),
            ).fetchone()
        return json.loads(str(row["bundle_json"])) if row is not None else None

    def save_meaning_review(
        self, review: dict[str, Any], *, idempotency_key: str,
        tenant_principal_id: str = DEFAULT_TENANT_PRINCIPAL_ID
    ) -> tuple[dict[str, Any], bool]:
        stored_idempotency_key = _scoped_idempotency_key(tenant_principal_id, idempotency_key)
        columns = (
            "tenant_principal_id",
            "schema_version",
            "review_id",
            "run_id",
            "claim_id",
            "bundle_sha256",
            "idempotency_key",
            "reviewer_id",
            "decision",
            "review_status",
            "claims_allowed",
            "rationale",
            "receipt_sha256",
            "created_at",
        )
        values = tuple(
            tenant_principal_id
            if name == "tenant_principal_id"
            else stored_idempotency_key
            if name == "idempotency_key"
            else review["parent_bundle_sha256"]
            if name == "bundle_sha256"
            else review[name]
            for name in columns
        )
        with self._lock:
            existing = self._conn.execute(
                "SELECT * FROM meaning_reviews WHERE idempotency_key = ? AND tenant_principal_id = ?",
                (stored_idempotency_key, tenant_principal_id),
            ).fetchone()
            if existing is None:
                # Rows written before tenant partitioning stored the raw public key.
                existing = self._conn.execute(
                    "SELECT * FROM meaning_reviews WHERE idempotency_key = ? AND tenant_principal_id = ?",
                    (idempotency_key, tenant_principal_id),
                ).fetchone()
            if existing is not None:
                record = _meaning_review_from_row(existing)
                if any(record[name] != review[name] for name in _MEANING_REVIEW_SEMANTIC_FIELDS):
                    raise ValueError("idempotency key was already used for a different review")
                return record, True
            placeholders = ", ".join("?" for _ in columns)
            try:
                inserted = self._conn.execute(
                    f"INSERT INTO meaning_reviews ({', '.join(columns)}) VALUES ({placeholders}) "
                    "ON CONFLICT (idempotency_key) DO NOTHING",
                    values,
                )
            except sqlite3.IntegrityError as exc:
                raise ValueError("meaning review identifier or receipt key is already in use") from exc
            if inserted.rowcount == 0:
                # Another repository connection committed this tenant's key after our read.
                existing = self._conn.execute(
                    "SELECT * FROM meaning_reviews WHERE idempotency_key = ? AND tenant_principal_id = ?",
                    (stored_idempotency_key, tenant_principal_id),
                ).fetchone()
                if existing is None:
                    self._conn.rollback()
                    raise ValueError("meaning review idempotency key is already in use")
                self._conn.commit()
                record = _meaning_review_from_row(existing)
                if any(record[name] != review[name] for name in _MEANING_REVIEW_SEMANTIC_FIELDS):
                    raise ValueError("idempotency key was already used for a different review")
                return record, True
            self._conn.commit()
        return {**review, "idempotency_key": idempotency_key}, False

    def list_meaning_reviews(self, run_id: str, *, tenant_principal_id: str = DEFAULT_TENANT_PRINCIPAL_ID) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM meaning_reviews WHERE run_id = ? AND tenant_principal_id = ? ORDER BY created_at ASC, review_id ASC",
                (run_id, tenant_principal_id),
            ).fetchall()
        return [_meaning_review_from_row(row) for row in rows]

    def list_learning_consent_events(
        self, consent_id: str, *, tenant_principal_id: str = DEFAULT_TENANT_PRINCIPAL_ID
    ) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM learning_consent_events WHERE consent_id = ? AND tenant_principal_id = ? ORDER BY event_index",
                (consent_id, tenant_principal_id),
            ).fetchall()
        events = [_learning_consent_event_from_row(row) for row in rows]
        if events and learning_consent_history_state(events) is None:
            raise ValueError("Stored learning consent history failed chain verification.")
        return events

    def append_learning_consent_event(
        self, event: dict[str, Any], *, tenant_principal_id: str = DEFAULT_TENANT_PRINCIPAL_ID
    ) -> tuple[dict[str, Any], bool]:
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                duplicate = self._conn.execute(
                    "SELECT * FROM learning_consent_events WHERE tenant_principal_id = ? AND event_id = ?",
                    (tenant_principal_id, event.get("event_id")),
                ).fetchone()
                if duplicate is not None:
                    existing = _learning_consent_event_from_row(duplicate)
                    if existing != event:
                        raise ValueError("Learning consent event ID was reused with different content.")
                    self._conn.commit()
                    return existing, True
                rows = self._conn.execute(
                    "SELECT * FROM learning_consent_events WHERE tenant_principal_id = ? AND consent_id = ? ORDER BY event_index",
                    (tenant_principal_id, event.get("consent_id")),
                ).fetchall()
                history = [_learning_consent_event_from_row(row) for row in rows]
                validate_learning_consent_append(event, history, tenant_principal_id=tenant_principal_id)
                self._conn.execute(
                    "INSERT INTO learning_consent_events (tenant_principal_id, consent_id, event_index, event_id, event_sha256, event_json) VALUES (?, ?, ?, ?, ?, ?)",
                    (
                        tenant_principal_id,
                        event["consent_id"],
                        event["event_index"],
                        event["event_id"],
                        event["event_sha256"],
                        json.dumps(event, sort_keys=True, separators=(",", ":")),
                    ),
                )
                self._conn.commit()
                return event, False
            except Exception:
                self._conn.rollback()
                raise

    def register_learning_data_handling_policy(
        self, policy: dict[str, Any], *, tenant_principal_id: str = DEFAULT_TENANT_PRINCIPAL_ID
    ) -> tuple[dict[str, Any], bool]:
        _validate_learning_policy_registration(policy, tenant_principal_id=tenant_principal_id)
        revision = str(policy["policy_revision"])
        digest = str(policy["policy_sha256"])
        encoded = json.dumps(policy, sort_keys=True, separators=(",", ":"))
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                row = self._conn.execute(
                    "SELECT policy_sha256, policy_json FROM learning_data_handling_policies WHERE tenant_principal_id = ? AND policy_revision = ?",
                    (tenant_principal_id, revision),
                ).fetchone()
                if row is not None:
                    if row["policy_sha256"] != digest or json.loads(row["policy_json"]) != policy:
                        raise ValueError("Learning policy revision was reused with different content.")
                    self._conn.commit()
                    return policy, True
                self._conn.execute(
                    "INSERT INTO learning_data_handling_policies (tenant_principal_id, policy_revision, policy_sha256, policy_json) VALUES (?, ?, ?, ?)",
                    (tenant_principal_id, revision, digest, encoded),
                )
                self._conn.commit()
                return policy, False
            except Exception:
                self._conn.rollback()
                raise

    def append_learning_evaluation_result(
        self, result: dict[str, Any], *, tenant_principal_id: str = DEFAULT_TENANT_PRINCIPAL_ID
    ) -> tuple[dict[str, Any], bool]:
        if result.get("tenant_principal_id") != tenant_principal_id or not verify_learning_evaluation_result(result):
            raise ValueError("Learning evaluation result is invalid or belongs to another tenant.")
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                row = self._conn.execute(
                    "SELECT * FROM learning_evaluation_results WHERE tenant_principal_id = ? AND evaluation_id = ?",
                    (tenant_principal_id, result["evaluation_id"]),
                ).fetchone()
                if row is not None:
                    existing = _learning_evaluation_result_from_row(row)
                    if existing != result:
                        raise ValueError("Learning evaluation ID was reused with different content.")
                    self._conn.commit()
                    return existing, True
                self._conn.execute(
                    "INSERT INTO learning_evaluation_results (tenant_principal_id, evaluation_id, result_sha256, result_json) VALUES (?, ?, ?, ?)",
                    (
                        tenant_principal_id,
                        result["evaluation_id"],
                        result["result_sha256"],
                        json.dumps(result, sort_keys=True, separators=(",", ":")),
                    ),
                )
                self._conn.commit()
                return result, False
            except Exception:
                self._conn.rollback()
                raise

    def get_learning_evaluation_result(
        self, evaluation_id: str, *, tenant_principal_id: str = DEFAULT_TENANT_PRINCIPAL_ID
    ) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM learning_evaluation_results WHERE tenant_principal_id = ? AND evaluation_id = ?",
                (tenant_principal_id, evaluation_id),
            ).fetchone()
        return _learning_evaluation_result_from_row(row) if row is not None else None

    def list_learning_dataset_revisions(
        self, dataset_id: str, *, tenant_principal_id: str = DEFAULT_TENANT_PRINCIPAL_ID
    ) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM learning_dataset_revisions WHERE dataset_id = ? AND tenant_principal_id = ? ORDER BY revision",
                (dataset_id, tenant_principal_id),
            ).fetchall()
        manifests = [_learning_dataset_manifest_from_row(row) for row in rows]
        if not verify_learning_dataset_history(manifests):
            raise ValueError("Stored learning dataset history failed chain verification.")
        return manifests

    def append_learning_dataset_revision(
        self,
        manifest: dict[str, Any],
        *,
        tenant_principal_id: str = DEFAULT_TENANT_PRINCIPAL_ID,
    ) -> tuple[dict[str, Any], bool]:
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                duplicate = self._conn.execute(
                    "SELECT * FROM learning_dataset_revisions WHERE tenant_principal_id = ? AND dataset_id = ? AND revision_id = ?",
                    (tenant_principal_id, manifest.get("dataset_id"), manifest.get("revision_id")),
                ).fetchone()
                if duplicate is not None:
                    existing = _learning_dataset_manifest_from_row(duplicate)
                    if existing != manifest:
                        raise ValueError("Learning dataset revision ID was reused with different content.")
                    self._conn.commit()
                    return existing, True
                rows = self._conn.execute(
                    "SELECT * FROM learning_dataset_revisions WHERE tenant_principal_id = ? AND dataset_id = ? ORDER BY revision",
                    (tenant_principal_id, manifest.get("dataset_id")),
                ).fetchall()
                history = [_learning_dataset_manifest_from_row(row) for row in rows]
                validate_learning_dataset_append(
                    manifest, history, tenant_principal_id=tenant_principal_id
                )
                self._conn.execute(
                    "INSERT INTO learning_dataset_revisions (tenant_principal_id, dataset_id, revision, revision_id, manifest_sha256, manifest_json) VALUES (?, ?, ?, ?, ?, ?)",
                    (
                        tenant_principal_id,
                        manifest["dataset_id"],
                        manifest["revision"],
                        manifest["revision_id"],
                        manifest["manifest_sha256"],
                        json.dumps(manifest, sort_keys=True, separators=(",", ":")),
                    ),
                )
                self._conn.commit()
                return manifest, False
            except sqlite3.IntegrityError as exc:
                self._conn.rollback()
                raise ValueError("Learning dataset revision conflicts with an existing sequence entry.") from exc
            except Exception:
                self._conn.rollback()
                raise

    def save_flywheel_link(
        self,
        *,
        chain_id: str,
        step_index: int,
        source_product: str,
        target_product: str,
        parent_bundle_sha256: str,
        child_bundle_sha256: str,
        source_run_id: str,
        target_run_id: str,
        redaction_policy_version: str,
        tenant_principal_id: str = DEFAULT_TENANT_PRINCIPAL_ID,
    ) -> dict[str, Any]:
        link_id = f"flk-{uuid.uuid4().hex[:12]}"
        created_at = datetime.now(UTC).isoformat()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO flywheel_links (
                    tenant_principal_id, link_id, chain_id, step_index, source_product, target_product,
                    parent_bundle_sha256, child_bundle_sha256, source_run_id,
                    target_run_id, redaction_policy_version, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    tenant_principal_id,
                    link_id,
                    chain_id,
                    int(step_index),
                    source_product,
                    target_product,
                    parent_bundle_sha256,
                    child_bundle_sha256,
                    source_run_id,
                    target_run_id,
                    redaction_policy_version,
                    created_at,
                ),
            )
            self._conn.commit()
        return {
            "link_id": link_id,
            "chain_id": chain_id,
            "step_index": int(step_index),
            "source_product": source_product,
            "target_product": target_product,
            "parent_bundle_sha256": parent_bundle_sha256,
            "child_bundle_sha256": child_bundle_sha256,
            "source_run_id": source_run_id,
            "target_run_id": target_run_id,
            "redaction_policy_version": redaction_policy_version,
            "created_at": created_at,
        }

    def list_flywheel_links(self, chain_id: str | None = None, *, tenant_principal_id: str = DEFAULT_TENANT_PRINCIPAL_ID) -> list[dict[str, Any]]:
        with self._lock:
            if chain_id:
                rows = self._conn.execute(
                    """
                    SELECT link_id, chain_id, step_index, source_product, target_product,
                           parent_bundle_sha256, child_bundle_sha256, source_run_id,
                           target_run_id, redaction_policy_version, created_at
                    FROM flywheel_links
                    WHERE tenant_principal_id = ? AND chain_id = ?
                    ORDER BY step_index ASC
                    """,
                    (tenant_principal_id, chain_id),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    """
                    SELECT link_id, chain_id, step_index, source_product, target_product,
                           parent_bundle_sha256, child_bundle_sha256, source_run_id,
                           target_run_id, redaction_policy_version, created_at
                    FROM flywheel_links
                    WHERE tenant_principal_id = ?
                    ORDER BY created_at DESC, step_index ASC
                    """,
                    (tenant_principal_id,),
                ).fetchall()
        return [dict(r) for r in rows]

    def close(self) -> None:
        with self._lock:
            self._conn.close()


class PostgresRepository(StorageRepository):
    """PostgreSQL 16 + pgvector persistence repository seam (lazy-imports psycopg)."""

    backend_name: StorageBackend = "postgresql"
    schema_ddl: str = POSTGRES_SCHEMA_SQL

    def __init__(self, database_url: str, *, connect: bool = True) -> None:
        if not (
            database_url.startswith("postgresql://")
            or database_url.startswith("postgres://")
        ):
            raise ValueError(
                f"Invalid PostgreSQL URL {database_url!r}. Expected 'postgresql://...' or 'postgres://...'."
            )
        self._database_url = database_url
        self._lock = threading.RLock()
        self._conn: Any = None
        if connect:
            self._ensure_connection()

    @property
    def database_url(self) -> str:
        return self._database_url

    def _ensure_connection(self) -> Any:
        if self._conn is not None:
            return self._conn
        try:
            import psycopg
            from psycopg.rows import dict_row
        except ImportError as exc:
            raise RuntimeError(
                "PostgreSQL backend requires the optional 'postgres' extra: "
                "pip install -e '.[postgres]' (psycopg[binary]>=3.2.0)."
            ) from exc
        conn = psycopg.connect(self._database_url, row_factory=dict_row)
        with conn.cursor() as cur:
            cur.execute(POSTGRES_SCHEMA_SQL)
            cur.execute(
                "ALTER TABLE media_assets ADD COLUMN IF NOT EXISTS tenant_principal_id TEXT"
            )
            for table in ("pipeline_runs", "evidence_bundles", "meaning_reviews", "flywheel_links"):
                cur.execute(
                    f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS tenant_principal_id TEXT NOT NULL DEFAULT '{DEFAULT_TENANT_PRINCIPAL_ID}'"
                )
                cur.execute(
                    f"ALTER TABLE {table} ALTER COLUMN tenant_principal_id SET DEFAULT '{DEFAULT_TENANT_PRINCIPAL_ID}'"
                )
                cur.execute(f"ALTER TABLE {table} ALTER COLUMN tenant_principal_id SET NOT NULL")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_pipeline_runs_tenant_created ON pipeline_runs (tenant_principal_id, created_at DESC)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_evidence_bundles_tenant_sha ON evidence_bundles (tenant_principal_id, bundle_sha256)")
            cur.execute(
                "UPDATE media_assets SET tenant_principal_id = %s "
                "WHERE tenant_principal_id IS NULL",
                (DEFAULT_TENANT_PRINCIPAL_ID,),
            )
            cur.execute(
                "ALTER TABLE media_assets ALTER COLUMN tenant_principal_id "
                "SET DEFAULT 'sightline-local-default'"
            )
            cur.execute("ALTER TABLE media_assets ALTER COLUMN tenant_principal_id SET NOT NULL")
            cur.execute(
                "ALTER TABLE media_assets DROP CONSTRAINT IF EXISTS media_assets_payload_sha256_key"
            )
            cur.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS idx_media_assets_tenant_payload "
                "ON media_assets (tenant_principal_id, payload_sha256)"
            )
            cur.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS idx_media_assets_tenant_asset "
                "ON media_assets (tenant_principal_id, asset_id)"
            )
        conn.commit()
        self._conn = conn
        return self._conn

    def save_asset(
        self,
        record: AssetRecord,
        *,
        tenant_principal_id: str = DEFAULT_TENANT_PRINCIPAL_ID,
        filename: str | None = None,
        content_type: str | None = None,
        byte_size: int | None = None,
    ) -> AssetRecord:
        conn = self._ensure_connection()
        existing = self.get_asset(
            record.payload_sha256,
            tenant_principal_id=tenant_principal_id,
        )
        if existing is not None:
            return existing
        eff_filename = filename if filename is not None else record.filename
        eff_content_type = content_type if content_type is not None else record.content_type
        eff_byte_size = byte_size if byte_size is not None else (record.byte_size or 0)
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO media_assets (
                    asset_id, tenant_principal_id, payload_sha256, media_type, storage_uri,
                    filename, content_type, byte_size, c2pa_verified,
                    c2pa_manifest_json, registered_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s)
                ON CONFLICT (tenant_principal_id, payload_sha256) DO NOTHING
                """,
                (
                    record.asset_id,
                    tenant_principal_id,
                    record.payload_sha256,
                    record.media_type,
                    record.storage_uri,
                    eff_filename,
                    eff_content_type,
                    int(eff_byte_size),
                    bool(record.c2pa_verified),
                    json.dumps(record.c2pa_manifest.model_dump(mode="json")),
                    record.registered_at,
                ),
            )
        conn.commit()
        return record.model_copy(
            update={
                "filename": eff_filename,
                "content_type": eff_content_type,
                "byte_size": int(eff_byte_size),
            }
        )

    def get_asset(
        self,
        payload_sha256: str,
        *,
        tenant_principal_id: str = DEFAULT_TENANT_PRINCIPAL_ID,
    ) -> AssetRecord | None:
        conn = self._ensure_connection()
        with conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM media_assets "
                "WHERE tenant_principal_id = %s AND payload_sha256 = %s",
                (tenant_principal_id, payload_sha256),
            )
            row = cur.fetchone()
        if row is None:
            return None
        raw_manifest = row["c2pa_manifest_json"]
        manifest_dict = json.loads(raw_manifest) if isinstance(raw_manifest, str) else raw_manifest
        return AssetRecord(
            asset_id=str(row["asset_id"]),
            media_type=row["media_type"],
            payload_sha256=str(row["payload_sha256"]),
            storage_uri=str(row["storage_uri"]),
            c2pa_verified=bool(row["c2pa_verified"]),
            c2pa_manifest=C2PAManifest.model_validate(manifest_dict),
            registered_at=str(row["registered_at"]),
            filename=row["filename"],
            content_type=row["content_type"],
            byte_size=int(row["byte_size"]) if row["byte_size"] is not None else None,
        )

    def count_assets(self) -> int:
        conn = self._ensure_connection()
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) AS cnt FROM media_assets")
            row = cur.fetchone()
        return int(row["cnt"]) if row is not None else 0

    def save_run(
        self,
        *,
        run_id: str,
        product: str,
        worker_mode: str,
        bundle: dict[str, Any],
        response_payload: dict[str, Any],
        grounded_claims: list[dict[str, Any]] | None = None,
        tenant_principal_id: str = DEFAULT_TENANT_PRINCIPAL_ID,
    ) -> dict[str, Any]:
        conn = self._ensure_connection()
        created_at = datetime.now(UTC).isoformat()
        bundle_sha = str(bundle["bundle_sha256"])
        input_sha = str(bundle["input_sha256"])
        model_id = str(bundle["model_id"])
        params_hash = str(bundle["params_hash"])
        gate_status = str(bundle["gate_status"])
        review_status = str(bundle["review_status"])
        claims_allowed = bool(bundle["claims_allowed"])
        claims_list = (
            grounded_claims
            if grounded_claims is not None
            else list(bundle.get("grounded_claims") or [])
        )
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO pipeline_runs (
                    tenant_principal_id, run_id, product, input_sha256, model_id, params_hash,
                    worker_mode, gate_status, review_status, claims_allowed,
                    bundle_sha256, response_json, created_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s)
                ON CONFLICT (run_id) DO UPDATE SET
                    gate_status = EXCLUDED.gate_status,
                    review_status = EXCLUDED.review_status,
                    claims_allowed = EXCLUDED.claims_allowed,
                    bundle_sha256 = EXCLUDED.bundle_sha256,
                    response_json = EXCLUDED.response_json,
                    created_at = EXCLUDED.created_at
                WHERE pipeline_runs.tenant_principal_id = EXCLUDED.tenant_principal_id
                """,
                (
                    tenant_principal_id,
                    run_id,
                    product,
                    input_sha,
                    model_id,
                    params_hash,
                    worker_mode,
                    gate_status,
                    review_status,
                    claims_allowed,
                    bundle_sha,
                    json.dumps(response_payload),
                    created_at,
                ),
            )
            if cur.rowcount == 0:
                conn.rollback()
                raise ValueError("run identifier is already owned by another tenant")
            cur.execute(
                """
                INSERT INTO evidence_bundles (
                    tenant_principal_id, bundle_sha256, run_id, product, input_sha256,
                    gate_status, bundle_json, created_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s)
                ON CONFLICT (bundle_sha256) DO NOTHING
                """,
                (
                    tenant_principal_id,
                    bundle_sha,
                    run_id,
                    product,
                    input_sha,
                    gate_status,
                    json.dumps(bundle),
                    created_at,
                ),
            )
            cur.execute(
                "SELECT tenant_principal_id FROM evidence_bundles WHERE bundle_sha256 = %s",
                (bundle_sha,),
            )
            bundle_owner = cur.fetchone()
            if bundle_owner is None or bundle_owner["tenant_principal_id"] != tenant_principal_id:
                conn.rollback()
                raise ValueError("evidence bundle digest is already owned by another tenant")
            cur.execute("DELETE FROM grounded_claims WHERE run_id = %s", (run_id,))
            for claim in claims_list:
                cur.execute(
                    """
                    INSERT INTO grounded_claims (
                        run_id, claim_id, claim_text, bbox_norm_json,
                        confidence, swap_test_pass, claims_allowed
                    ) VALUES (%s, %s, %s, %s::jsonb, %s, %s, %s)
                    """,
                    (
                        run_id,
                        str(claim["claim_id"]),
                        str(claim["claim_text"]),
                        json.dumps(claim["bbox_norm"]),
                        float(claim["confidence"]),
                        bool(claim["swap_test_pass"]),
                        bool(claim["claims_allowed"]),
                    ),
                )
        conn.commit()
        return {
            "run_id": run_id,
            "product": product,
            "input_sha256": input_sha,
            "model_id": model_id,
            "params_hash": params_hash,
            "worker_mode": worker_mode,
            "gate_status": gate_status,
            "review_status": review_status,
            "claims_allowed": claims_allowed,
            "bundle_sha256": bundle_sha,
            "created_at": created_at,
        }

    def list_runs(
        self,
        *,
        product: str | None = None,
        limit: int = 50,
        offset: int = 0,
        tenant_principal_id: str = DEFAULT_TENANT_PRINCIPAL_ID,
    ) -> tuple[list[dict[str, Any]], int]:
        conn = self._ensure_connection()
        clamped_limit = max(1, min(200, int(limit)))
        clamped_offset = max(0, int(offset))
        with conn.cursor() as cur:
            if product:
                cur.execute("SELECT COUNT(*) AS cnt FROM pipeline_runs WHERE tenant_principal_id = %s AND product = %s", (tenant_principal_id, product))
                total = int(cur.fetchone()["cnt"])
                cur.execute(
                    """
                    SELECT run_id, product, input_sha256, model_id, params_hash,
                           worker_mode, gate_status, review_status, claims_allowed,
                           bundle_sha256, created_at
                    FROM pipeline_runs
                    WHERE tenant_principal_id = %s AND product = %s
                    ORDER BY created_at DESC
                    LIMIT %s OFFSET %s
                    """,
                    (tenant_principal_id, product, clamped_limit, clamped_offset),
                )
                rows = cur.fetchall()
            else:
                cur.execute("SELECT COUNT(*) AS cnt FROM pipeline_runs WHERE tenant_principal_id = %s", (tenant_principal_id,))
                total = int(cur.fetchone()["cnt"])
                cur.execute(
                    """
                    SELECT run_id, product, input_sha256, model_id, params_hash,
                           worker_mode, gate_status, review_status, claims_allowed,
                           bundle_sha256, created_at
                    FROM pipeline_runs
                    WHERE tenant_principal_id = %s
                    ORDER BY created_at DESC
                    LIMIT %s OFFSET %s
                    """,
                    (tenant_principal_id, clamped_limit, clamped_offset),
                )
                rows = cur.fetchall()
        items = [
            {
                **dict(r),
                "claims_allowed": bool(r["claims_allowed"]),
                "created_at": str(r["created_at"]),
            }
            for r in rows
        ]
        return items, total

    def get_run(self, run_id: str, *, tenant_principal_id: str = DEFAULT_TENANT_PRINCIPAL_ID) -> dict[str, Any] | None:
        conn = self._ensure_connection()
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM pipeline_runs WHERE run_id = %s AND tenant_principal_id = %s", (run_id, tenant_principal_id))
            row = cur.fetchone()
            if row is None:
                return None
            cur.execute(
                "SELECT bundle_json FROM evidence_bundles WHERE bundle_sha256 = %s AND tenant_principal_id = %s",
                (str(row["bundle_sha256"]), tenant_principal_id),
            )
            bundle_row = cur.fetchone()
            cur.execute(
                """
                SELECT claim_id, claim_text, bbox_norm_json, confidence,
                       swap_test_pass, claims_allowed
                FROM grounded_claims
                WHERE run_id = %s
                ORDER BY id ASC
                """,
                (run_id,),
            )
            claim_rows = cur.fetchall()
            cur.execute(
                """
                SELECT link_id, chain_id, step_index, source_product, target_product,
                       parent_bundle_sha256, child_bundle_sha256, source_run_id,
                       target_run_id, redaction_policy_version, created_at
                FROM flywheel_links
                WHERE (source_run_id = %s OR target_run_id = %s)
                  AND tenant_principal_id = %s
                  AND source_run_id IN (SELECT run_id FROM pipeline_runs WHERE tenant_principal_id = %s)
                  AND target_run_id IN (SELECT run_id FROM pipeline_runs WHERE tenant_principal_id = %s)
                ORDER BY step_index ASC
                """,
                (run_id, run_id, tenant_principal_id, tenant_principal_id, tenant_principal_id),
            )
            link_rows = cur.fetchall()
        raw_resp = row["response_json"]
        response_payload = json.loads(raw_resp) if isinstance(raw_resp, str) else raw_resp
        raw_bundle = bundle_row["bundle_json"] if bundle_row else response_payload.get("evidence_bundle")
        evidence_bundle = json.loads(raw_bundle) if isinstance(raw_bundle, str) else raw_bundle
        grounded_claims = [
            {
                "claim_id": str(c["claim_id"]),
                "claim_text": str(c["claim_text"]),
                "bbox_norm": json.loads(c["bbox_norm_json"])
                if isinstance(c["bbox_norm_json"], str)
                else c["bbox_norm_json"],
                "confidence": float(c["confidence"]),
                "swap_test_pass": bool(c["swap_test_pass"]),
                "claims_allowed": bool(c["claims_allowed"]),
            }
            for c in claim_rows
        ]
        flywheel_links = [{**dict(link), "created_at": str(link["created_at"])} for link in link_rows]
        reviews = self.list_meaning_reviews(run_id, tenant_principal_id=tenant_principal_id)
        return {
            "run_id": str(row["run_id"]),
            "product": str(row["product"]),
            "input_sha256": str(row["input_sha256"]),
            "model_id": str(row["model_id"]),
            "params_hash": str(row["params_hash"]),
            "worker_mode": str(row["worker_mode"]),
            "gate_status": str(row["gate_status"]),
            "review_status": str(row["review_status"]),
            "claims_allowed": bool(row["claims_allowed"]),
            "bundle_sha256": str(row["bundle_sha256"]),
            "created_at": str(row["created_at"]),
            "evidence_bundle": evidence_bundle,
            "grounded_claims": grounded_claims,
            "flywheel_links": flywheel_links,
            "meaning_reviews": reviews,
            "response": response_payload,
        }

    def get_evidence_bundle(self, bundle_sha256: str, *, tenant_principal_id: str = DEFAULT_TENANT_PRINCIPAL_ID) -> dict[str, Any] | None:
        conn = self._ensure_connection()
        with conn.cursor() as cur:
            cur.execute(
                "SELECT bundle_json FROM evidence_bundles WHERE bundle_sha256 = %s AND tenant_principal_id = %s",
                (bundle_sha256, tenant_principal_id),
            )
            row = cur.fetchone()
        if row is None:
            return None
        raw = row["bundle_json"]
        if isinstance(raw, dict):
            return raw
        if isinstance(raw, str):
            bundle = json.loads(raw)
            return bundle if isinstance(bundle, dict) else None
        return None

    def save_meaning_review(
        self, review: dict[str, Any], *, idempotency_key: str,
        tenant_principal_id: str = DEFAULT_TENANT_PRINCIPAL_ID
    ) -> tuple[dict[str, Any], bool]:
        conn = self._ensure_connection()
        stored_idempotency_key = _scoped_idempotency_key(tenant_principal_id, idempotency_key)
        columns = (
            "tenant_principal_id",
            "schema_version",
            "review_id",
            "run_id",
            "claim_id",
            "bundle_sha256",
            "idempotency_key",
            "reviewer_id",
            "decision",
            "review_status",
            "claims_allowed",
            "rationale",
            "receipt_sha256",
            "created_at",
        )
        values = tuple(
            tenant_principal_id
            if name == "tenant_principal_id"
            else stored_idempotency_key
            if name == "idempotency_key"
            else review["parent_bundle_sha256"]
            if name == "bundle_sha256"
            else review[name]
            for name in columns
        )
        placeholders = ", ".join("%s" for _ in columns)
        with conn.cursor() as cur:
            cur.execute(
                f"INSERT INTO meaning_reviews ({', '.join(columns)}) VALUES ({placeholders}) "
                "ON CONFLICT (idempotency_key) DO NOTHING RETURNING *",
                values,
            )
            inserted = cur.fetchone()
            if inserted is not None:
                conn.commit()
                return _meaning_review_from_row(inserted), False
            conn.rollback()
            cur.execute(
                "SELECT * FROM meaning_reviews WHERE idempotency_key = %s AND tenant_principal_id = %s",
                (stored_idempotency_key, tenant_principal_id),
            )
            existing = cur.fetchone()
            if existing is None:
                # Rows written before tenant partitioning stored the raw public key.
                cur.execute(
                    "SELECT * FROM meaning_reviews WHERE idempotency_key = %s AND tenant_principal_id = %s",
                    (idempotency_key, tenant_principal_id),
                )
                existing = cur.fetchone()
        if existing is None:
            raise ValueError("meaning review identifier or receipt key is already in use")
        record = _meaning_review_from_row(existing)
        if any(record[name] != review[name] for name in _MEANING_REVIEW_SEMANTIC_FIELDS):
            raise ValueError("idempotency key was already used for a different review")
        return record, True

    def list_meaning_reviews(self, run_id: str, *, tenant_principal_id: str = DEFAULT_TENANT_PRINCIPAL_ID) -> list[dict[str, Any]]:
        conn = self._ensure_connection()
        with conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM meaning_reviews WHERE run_id = %s AND tenant_principal_id = %s ORDER BY created_at ASC, review_id ASC",
                (run_id, tenant_principal_id),
            )
            rows = cur.fetchall()
        return [_meaning_review_from_row(row) for row in rows]

    def list_learning_consent_events(
        self, consent_id: str, *, tenant_principal_id: str = DEFAULT_TENANT_PRINCIPAL_ID
    ) -> list[dict[str, Any]]:
        conn = self._ensure_connection()
        with self._lock, conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM learning_consent_events WHERE consent_id = %s AND tenant_principal_id = %s ORDER BY event_index",
                (consent_id, tenant_principal_id),
            )
            rows = cur.fetchall()
        events = [_learning_consent_event_from_row(row) for row in rows]
        if events and learning_consent_history_state(events) is None:
            raise ValueError("Stored learning consent history failed chain verification.")
        return events

    def append_learning_consent_event(
        self, event: dict[str, Any], *, tenant_principal_id: str = DEFAULT_TENANT_PRINCIPAL_ID
    ) -> tuple[dict[str, Any], bool]:
        conn = self._ensure_connection()
        with self._lock:
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
                        (f"learning-consent:{tenant_principal_id}:{event.get('consent_id')}",),
                    )
                    cur.execute(
                        "SELECT * FROM learning_consent_events WHERE tenant_principal_id = %s AND event_id = %s",
                        (tenant_principal_id, event.get("event_id")),
                    )
                    duplicate = cur.fetchone()
                    if duplicate is not None:
                        existing = _learning_consent_event_from_row(duplicate)
                        if existing != event:
                            raise ValueError("Learning consent event ID was reused with different content.")
                        conn.commit()
                        return existing, True
                    cur.execute(
                        "SELECT * FROM learning_consent_events WHERE tenant_principal_id = %s AND consent_id = %s ORDER BY event_index",
                        (tenant_principal_id, event.get("consent_id")),
                    )
                    history = [_learning_consent_event_from_row(row) for row in cur.fetchall()]
                    validate_learning_consent_append(event, history, tenant_principal_id=tenant_principal_id)
                    cur.execute(
                        "INSERT INTO learning_consent_events (tenant_principal_id, consent_id, event_index, event_id, event_sha256, event_json) VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING",
                        (
                            tenant_principal_id,
                            event["consent_id"],
                            event["event_index"],
                            event["event_id"],
                            event["event_sha256"],
                            json.dumps(event, sort_keys=True, separators=(",", ":")),
                        ),
                    )
                    if cur.rowcount != 1:
                        conn.rollback()
                        with conn.cursor() as retry_cur:
                            retry_cur.execute(
                                "SELECT * FROM learning_consent_events WHERE tenant_principal_id = %s AND event_id = %s",
                                (tenant_principal_id, event.get("event_id")),
                            )
                            duplicate = retry_cur.fetchone()
                        if duplicate is not None and _learning_consent_event_from_row(duplicate) == event:
                            conn.commit()
                            return event, True
                        raise ValueError("Learning consent event conflicts with an existing sequence entry.")
                    conn.commit()
                    return event, False
            except Exception:
                conn.rollback()
                raise

    def register_learning_data_handling_policy(
        self, policy: dict[str, Any], *, tenant_principal_id: str = DEFAULT_TENANT_PRINCIPAL_ID
    ) -> tuple[dict[str, Any], bool]:
        _validate_learning_policy_registration(policy, tenant_principal_id=tenant_principal_id)
        revision = str(policy["policy_revision"])
        digest = str(policy["policy_sha256"])
        conn = self._ensure_connection()
        encoded = json.dumps(policy, sort_keys=True, separators=(",", ":"))
        with self._lock:
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
                        (f"learning-policy:{tenant_principal_id}:{revision}",),
                    )
                    cur.execute(
                        "SELECT policy_sha256, policy_json FROM learning_data_handling_policies WHERE tenant_principal_id = %s AND policy_revision = %s",
                        (tenant_principal_id, revision),
                    )
                    row = cur.fetchone()
                    if row is not None:
                        if row["policy_sha256"] != digest or row["policy_json"] != policy:
                            raise ValueError("Learning policy revision was reused with different content.")
                        conn.commit()
                        return policy, True
                    cur.execute(
                        "INSERT INTO learning_data_handling_policies (tenant_principal_id, policy_revision, policy_sha256, policy_json) VALUES (%s, %s, %s, %s)",
                        (tenant_principal_id, revision, digest, encoded),
                    )
                    conn.commit()
                    return policy, False
            except Exception:
                conn.rollback()
                raise

    def list_learning_dataset_revisions(
        self, dataset_id: str, *, tenant_principal_id: str = DEFAULT_TENANT_PRINCIPAL_ID
    ) -> list[dict[str, Any]]:
        conn = self._ensure_connection()
        with self._lock, conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM learning_dataset_revisions WHERE dataset_id = %s AND tenant_principal_id = %s ORDER BY revision",
                (dataset_id, tenant_principal_id),
            )
            rows = cur.fetchall()
        manifests = [_learning_dataset_manifest_from_row(row) for row in rows]
        if not verify_learning_dataset_history(manifests):
            raise ValueError("Stored learning dataset history failed chain verification.")
        return manifests

    def append_learning_dataset_revision(
        self,
        manifest: dict[str, Any],
        *,
        tenant_principal_id: str = DEFAULT_TENANT_PRINCIPAL_ID,
    ) -> tuple[dict[str, Any], bool]:
        conn = self._ensure_connection()
        with self._lock:
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
                        (f"learning-dataset:{tenant_principal_id}:{manifest.get('dataset_id')}",),
                    )
                    cur.execute(
                        "SELECT * FROM learning_dataset_revisions WHERE tenant_principal_id = %s AND dataset_id = %s AND revision_id = %s",
                        (
                            tenant_principal_id,
                            manifest.get("dataset_id"),
                            manifest.get("revision_id"),
                        ),
                    )
                    duplicate = cur.fetchone()
                    if duplicate is not None:
                        existing = _learning_dataset_manifest_from_row(duplicate)
                        if existing != manifest:
                            raise ValueError("Learning dataset revision ID was reused with different content.")
                        conn.commit()
                        return existing, True
                    cur.execute(
                        "SELECT * FROM learning_dataset_revisions WHERE tenant_principal_id = %s AND dataset_id = %s ORDER BY revision",
                        (tenant_principal_id, manifest.get("dataset_id")),
                    )
                    history = [
                        _learning_dataset_manifest_from_row(row) for row in cur.fetchall()
                    ]
                    validate_learning_dataset_append(
                        manifest, history, tenant_principal_id=tenant_principal_id
                    )
                    cur.execute(
                        "INSERT INTO learning_dataset_revisions (tenant_principal_id, dataset_id, revision, revision_id, manifest_sha256, manifest_json) VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING",
                        (
                            tenant_principal_id,
                            manifest["dataset_id"],
                            manifest["revision"],
                            manifest["revision_id"],
                            manifest["manifest_sha256"],
                            json.dumps(manifest, sort_keys=True, separators=(",", ":")),
                        ),
                    )
                    if cur.rowcount != 1:
                        conn.rollback()
                        with conn.cursor() as retry_cur:
                            retry_cur.execute(
                                "SELECT * FROM learning_dataset_revisions WHERE tenant_principal_id = %s AND dataset_id = %s AND revision_id = %s",
                                (
                                    tenant_principal_id,
                                    manifest.get("dataset_id"),
                                    manifest.get("revision_id"),
                                ),
                            )
                            duplicate = retry_cur.fetchone()
                        if duplicate is not None and _learning_dataset_manifest_from_row(duplicate) == manifest:
                            conn.commit()
                            return manifest, True
                        raise ValueError(
                            "Learning dataset revision conflicts with an existing sequence entry."
                        )
                    conn.commit()
                    return manifest, False
            except Exception:
                conn.rollback()
                raise

    def append_learning_evaluation_result(
        self, result: dict[str, Any], *, tenant_principal_id: str = DEFAULT_TENANT_PRINCIPAL_ID
    ) -> tuple[dict[str, Any], bool]:
        if result.get("tenant_principal_id") != tenant_principal_id or not verify_learning_evaluation_result(result):
            raise ValueError("Learning evaluation result is invalid or belongs to another tenant.")
        conn = self._ensure_connection()
        with self._lock:
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
                        (f"learning-evaluation:{tenant_principal_id}:{result['evaluation_id']}",),
                    )
                    cur.execute(
                        "SELECT * FROM learning_evaluation_results WHERE tenant_principal_id = %s AND evaluation_id = %s",
                        (tenant_principal_id, result["evaluation_id"]),
                    )
                    row = cur.fetchone()
                    if row is not None:
                        existing = _learning_evaluation_result_from_row(row)
                        if existing != result:
                            raise ValueError("Learning evaluation ID was reused with different content.")
                        conn.commit()
                        return existing, True
                    cur.execute(
                        "INSERT INTO learning_evaluation_results (tenant_principal_id, evaluation_id, result_sha256, result_json) VALUES (%s, %s, %s, %s)",
                        (
                            tenant_principal_id,
                            result["evaluation_id"],
                            result["result_sha256"],
                            json.dumps(result, sort_keys=True, separators=(",", ":")),
                        ),
                    )
                    conn.commit()
                    return result, False
            except Exception:
                conn.rollback()
                raise

    def get_learning_evaluation_result(
        self, evaluation_id: str, *, tenant_principal_id: str = DEFAULT_TENANT_PRINCIPAL_ID
    ) -> dict[str, Any] | None:
        conn = self._ensure_connection()
        with self._lock, conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM learning_evaluation_results WHERE tenant_principal_id = %s AND evaluation_id = %s",
                (tenant_principal_id, evaluation_id),
            )
            row = cur.fetchone()
        return _learning_evaluation_result_from_row(row) if row is not None else None

    def save_flywheel_link(
        self,
        *,
        chain_id: str,
        step_index: int,
        source_product: str,
        target_product: str,
        parent_bundle_sha256: str,
        child_bundle_sha256: str,
        source_run_id: str,
        target_run_id: str,
        redaction_policy_version: str,
        tenant_principal_id: str = DEFAULT_TENANT_PRINCIPAL_ID,
    ) -> dict[str, Any]:
        conn = self._ensure_connection()
        link_id = f"flk-{uuid.uuid4().hex[:12]}"
        created_at = datetime.now(UTC).isoformat()
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO flywheel_links (
                    tenant_principal_id, link_id, chain_id, step_index, source_product, target_product,
                    parent_bundle_sha256, child_bundle_sha256, source_run_id,
                    target_run_id, redaction_policy_version, created_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    tenant_principal_id,
                    link_id,
                    chain_id,
                    int(step_index),
                    source_product,
                    target_product,
                    parent_bundle_sha256,
                    child_bundle_sha256,
                    source_run_id,
                    target_run_id,
                    redaction_policy_version,
                    created_at,
                ),
            )
        conn.commit()
        return {
            "link_id": link_id,
            "chain_id": chain_id,
            "step_index": int(step_index),
            "source_product": source_product,
            "target_product": target_product,
            "parent_bundle_sha256": parent_bundle_sha256,
            "child_bundle_sha256": child_bundle_sha256,
            "source_run_id": source_run_id,
            "target_run_id": target_run_id,
            "redaction_policy_version": redaction_policy_version,
            "created_at": created_at,
        }

    def list_flywheel_links(self, chain_id: str | None = None, *, tenant_principal_id: str = DEFAULT_TENANT_PRINCIPAL_ID) -> list[dict[str, Any]]:
        conn = self._ensure_connection()
        with conn.cursor() as cur:
            if chain_id:
                cur.execute(
                    """
                    SELECT link_id, chain_id, step_index, source_product, target_product,
                           parent_bundle_sha256, child_bundle_sha256, source_run_id,
                           target_run_id, redaction_policy_version, created_at
                    FROM flywheel_links
                    WHERE tenant_principal_id = %s AND chain_id = %s
                    ORDER BY step_index ASC
                    """,
                    (tenant_principal_id, chain_id),
                )
            else:
                cur.execute(
                    """
                    SELECT link_id, chain_id, step_index, source_product, target_product,
                           parent_bundle_sha256, child_bundle_sha256, source_run_id,
                           target_run_id, redaction_policy_version, created_at
                    FROM flywheel_links
                    WHERE tenant_principal_id = %s
                    ORDER BY created_at DESC, step_index ASC
                    """,
                    (tenant_principal_id,),
                )
            rows = cur.fetchall()
        return [{**dict(r), "created_at": str(r["created_at"])} for r in rows]

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None


def create_storage_repository(
    database_url: str | None = None,
    *,
    connect_postgres: bool = True,
) -> StorageRepository:
    """Create the configured StorageRepository from SIGHTLINE_DATABASE_URL."""
    resolved = resolve_database_url(database_url)
    if resolved.startswith("sqlite:") or resolved == ":memory:":
        return SqliteRepository(resolved)
    if resolved.startswith("postgresql://") or resolved.startswith("postgres://"):
        return PostgresRepository(resolved, connect=connect_postgres)
    raise ValueError(
        f"Unsupported SIGHTLINE_DATABASE_URL scheme: {resolved!r}. "
        "Expected 'sqlite:///...' or 'postgresql://...'."
    )

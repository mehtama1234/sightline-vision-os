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

from packages.core.models import AssetRecord, C2PAManifest, StorageBackend
from packages.storage.schema import POSTGRES_SCHEMA_SQL, SQLITE_SCHEMA_SQL

DEFAULT_DATABASE_URL = "sqlite:///data/sightline.db"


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
        filename: str | None = None,
        content_type: str | None = None,
        byte_size: int | None = None,
    ) -> AssetRecord:
        """Persist or return an existing SHA-256 pinned media asset."""

    @abstractmethod
    def get_asset(self, payload_sha256: str) -> AssetRecord | None:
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
    ) -> dict[str, Any]:
        """Atomically persist pipeline_runs, evidence_bundles, and grounded_claims."""

    @abstractmethod
    def list_runs(
        self,
        *,
        product: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[dict[str, Any]], int]:
        """Return `(run_summaries, total_matching)` ordered newest first."""

    @abstractmethod
    def get_run(self, run_id: str) -> dict[str, Any] | None:
        """Return full run details including evidence_bundle, grounded_claims, and flywheel_links."""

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
    ) -> dict[str, Any]:
        """Persist a cross-product flywheel lineage link."""

    @abstractmethod
    def list_flywheel_links(self, chain_id: str | None = None) -> list[dict[str, Any]]:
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
        filename: str | None = None,
        content_type: str | None = None,
        byte_size: int | None = None,
    ) -> AssetRecord:
        eff_filename = filename if filename is not None else record.filename
        eff_content_type = content_type if content_type is not None else record.content_type
        eff_byte_size = byte_size if byte_size is not None else (record.byte_size or 0)
        with self._lock:
            existing = self.get_asset(record.payload_sha256)
            if existing is not None:
                return existing
            self._conn.execute(
                """
                INSERT INTO media_assets (
                    asset_id, payload_sha256, media_type, storage_uri,
                    filename, content_type, byte_size, c2pa_verified,
                    c2pa_manifest_json, registered_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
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

    def get_asset(self, payload_sha256: str) -> AssetRecord | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM media_assets WHERE payload_sha256 = ?",
                (payload_sha256,),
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
            self._conn.execute(
                """
                INSERT OR REPLACE INTO pipeline_runs (
                    run_id, product, input_sha256, model_id, params_hash,
                    worker_mode, gate_status, review_status, claims_allowed,
                    bundle_sha256, response_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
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
            self._conn.execute(
                """
                INSERT OR REPLACE INTO evidence_bundles (
                    bundle_sha256, run_id, product, input_sha256,
                    gate_status, bundle_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    bundle_sha,
                    run_id,
                    product,
                    input_sha,
                    gate_status,
                    json.dumps(bundle, separators=(",", ":")),
                    created_at,
                ),
            )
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
    ) -> tuple[list[dict[str, Any]], int]:
        clamped_limit = max(1, min(200, int(limit)))
        clamped_offset = max(0, int(offset))
        with self._lock:
            if product:
                total_row = self._conn.execute(
                    "SELECT COUNT(*) AS cnt FROM pipeline_runs WHERE product = ?",
                    (product,),
                ).fetchone()
                rows = self._conn.execute(
                    """
                    SELECT run_id, product, input_sha256, model_id, params_hash,
                           worker_mode, gate_status, review_status, claims_allowed,
                           bundle_sha256, created_at
                    FROM pipeline_runs
                    WHERE product = ?
                    ORDER BY created_at DESC, rowid DESC
                    LIMIT ? OFFSET ?
                    """,
                    (product, clamped_limit, clamped_offset),
                ).fetchall()
            else:
                total_row = self._conn.execute(
                    "SELECT COUNT(*) AS cnt FROM pipeline_runs"
                ).fetchone()
                rows = self._conn.execute(
                    """
                    SELECT run_id, product, input_sha256, model_id, params_hash,
                           worker_mode, gate_status, review_status, claims_allowed,
                           bundle_sha256, created_at
                    FROM pipeline_runs
                    ORDER BY created_at DESC, rowid DESC
                    LIMIT ? OFFSET ?
                    """,
                    (clamped_limit, clamped_offset),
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

    def get_run(self, run_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM pipeline_runs WHERE run_id = ?",
                (run_id,),
            ).fetchone()
            if row is None:
                return None
            bundle_row = self._conn.execute(
                "SELECT bundle_json FROM evidence_bundles WHERE bundle_sha256 = ?",
                (str(row["bundle_sha256"]),),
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
                WHERE source_run_id = ? OR target_run_id = ?
                ORDER BY step_index ASC
                """,
                (run_id, run_id),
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
            "response": response_payload,
        }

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
    ) -> dict[str, Any]:
        link_id = f"flk-{uuid.uuid4().hex[:12]}"
        created_at = datetime.now(UTC).isoformat()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO flywheel_links (
                    link_id, chain_id, step_index, source_product, target_product,
                    parent_bundle_sha256, child_bundle_sha256, source_run_id,
                    target_run_id, redaction_policy_version, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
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

    def list_flywheel_links(self, chain_id: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            if chain_id:
                rows = self._conn.execute(
                    """
                    SELECT link_id, chain_id, step_index, source_product, target_product,
                           parent_bundle_sha256, child_bundle_sha256, source_run_id,
                           target_run_id, redaction_policy_version, created_at
                    FROM flywheel_links
                    WHERE chain_id = ?
                    ORDER BY step_index ASC
                    """,
                    (chain_id,),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    """
                    SELECT link_id, chain_id, step_index, source_product, target_product,
                           parent_bundle_sha256, child_bundle_sha256, source_run_id,
                           target_run_id, redaction_policy_version, created_at
                    FROM flywheel_links
                    ORDER BY created_at DESC, step_index ASC
                    """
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
        conn.commit()
        self._conn = conn
        return self._conn

    def save_asset(
        self,
        record: AssetRecord,
        *,
        filename: str | None = None,
        content_type: str | None = None,
        byte_size: int | None = None,
    ) -> AssetRecord:
        conn = self._ensure_connection()
        existing = self.get_asset(record.payload_sha256)
        if existing is not None:
            return existing
        eff_filename = filename if filename is not None else record.filename
        eff_content_type = content_type if content_type is not None else record.content_type
        eff_byte_size = byte_size if byte_size is not None else (record.byte_size or 0)
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO media_assets (
                    asset_id, payload_sha256, media_type, storage_uri,
                    filename, content_type, byte_size, c2pa_verified,
                    c2pa_manifest_json, registered_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s)
                ON CONFLICT (payload_sha256) DO NOTHING
                """,
                (
                    record.asset_id,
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

    def get_asset(self, payload_sha256: str) -> AssetRecord | None:
        conn = self._ensure_connection()
        with conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM media_assets WHERE payload_sha256 = %s",
                (payload_sha256,),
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
                    run_id, product, input_sha256, model_id, params_hash,
                    worker_mode, gate_status, review_status, claims_allowed,
                    bundle_sha256, response_json, created_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s)
                ON CONFLICT (run_id) DO UPDATE SET
                    gate_status = EXCLUDED.gate_status,
                    review_status = EXCLUDED.review_status,
                    claims_allowed = EXCLUDED.claims_allowed,
                    bundle_sha256 = EXCLUDED.bundle_sha256,
                    response_json = EXCLUDED.response_json,
                    created_at = EXCLUDED.created_at
                """,
                (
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
            cur.execute(
                """
                INSERT INTO evidence_bundles (
                    bundle_sha256, run_id, product, input_sha256,
                    gate_status, bundle_json, created_at
                ) VALUES (%s, %s, %s, %s, %s, %s::jsonb, %s)
                ON CONFLICT (bundle_sha256) DO NOTHING
                """,
                (
                    bundle_sha,
                    run_id,
                    product,
                    input_sha,
                    gate_status,
                    json.dumps(bundle),
                    created_at,
                ),
            )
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
    ) -> tuple[list[dict[str, Any]], int]:
        conn = self._ensure_connection()
        clamped_limit = max(1, min(200, int(limit)))
        clamped_offset = max(0, int(offset))
        with conn.cursor() as cur:
            if product:
                cur.execute("SELECT COUNT(*) AS cnt FROM pipeline_runs WHERE product = %s", (product,))
                total = int(cur.fetchone()["cnt"])
                cur.execute(
                    """
                    SELECT run_id, product, input_sha256, model_id, params_hash,
                           worker_mode, gate_status, review_status, claims_allowed,
                           bundle_sha256, created_at
                    FROM pipeline_runs
                    WHERE product = %s
                    ORDER BY created_at DESC
                    LIMIT %s OFFSET %s
                    """,
                    (product, clamped_limit, clamped_offset),
                )
                rows = cur.fetchall()
            else:
                cur.execute("SELECT COUNT(*) AS cnt FROM pipeline_runs")
                total = int(cur.fetchone()["cnt"])
                cur.execute(
                    """
                    SELECT run_id, product, input_sha256, model_id, params_hash,
                           worker_mode, gate_status, review_status, claims_allowed,
                           bundle_sha256, created_at
                    FROM pipeline_runs
                    ORDER BY created_at DESC
                    LIMIT %s OFFSET %s
                    """,
                    (clamped_limit, clamped_offset),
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

    def get_run(self, run_id: str) -> dict[str, Any] | None:
        conn = self._ensure_connection()
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM pipeline_runs WHERE run_id = %s", (run_id,))
            row = cur.fetchone()
            if row is None:
                return None
            cur.execute(
                "SELECT bundle_json FROM evidence_bundles WHERE bundle_sha256 = %s",
                (str(row["bundle_sha256"]),),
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
                WHERE source_run_id = %s OR target_run_id = %s
                ORDER BY step_index ASC
                """,
                (run_id, run_id),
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
            "response": response_payload,
        }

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
    ) -> dict[str, Any]:
        conn = self._ensure_connection()
        link_id = f"flk-{uuid.uuid4().hex[:12]}"
        created_at = datetime.now(UTC).isoformat()
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO flywheel_links (
                    link_id, chain_id, step_index, source_product, target_product,
                    parent_bundle_sha256, child_bundle_sha256, source_run_id,
                    target_run_id, redaction_policy_version, created_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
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

    def list_flywheel_links(self, chain_id: str | None = None) -> list[dict[str, Any]]:
        conn = self._ensure_connection()
        with conn.cursor() as cur:
            if chain_id:
                cur.execute(
                    """
                    SELECT link_id, chain_id, step_index, source_product, target_product,
                           parent_bundle_sha256, child_bundle_sha256, source_run_id,
                           target_run_id, redaction_policy_version, created_at
                    FROM flywheel_links
                    WHERE chain_id = %s
                    ORDER BY step_index ASC
                    """,
                    (chain_id,),
                )
            else:
                cur.execute(
                    """
                    SELECT link_id, chain_id, step_index, source_product, target_product,
                           parent_bundle_sha256, child_bundle_sha256, source_run_id,
                           target_run_id, redaction_policy_version, created_at
                    FROM flywheel_links
                    ORDER BY created_at DESC, step_index ASC
                    """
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

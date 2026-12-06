"""Opt-in PostgreSQL migration and tenant-isolated asset metadata contract."""

from __future__ import annotations

import json
import os
from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit
from uuid import uuid4

import pytest

from apps.api.store import ContentAddressedAssetStore
from packages.core.c2pa import sign_c2pa_manifest
from packages.core.crypto import compute_params_hash, sha256_bytes
from packages.core.models import AssetCreateRequest
from packages.storage.repository import DEFAULT_TENANT_PRINCIPAL_ID, PostgresRepository

POSTGRES_URL = os.environ.get("SIGHTLINE_TEST_POSTGRES_URL", "").strip()


@pytest.mark.skipif(not POSTGRES_URL, reason="Set SIGHTLINE_TEST_POSTGRES_URL for Postgres integration.")
def test_postgres_asset_migration_and_tenant_isolation() -> None:
    psycopg = pytest.importorskip("psycopg")
    from psycopg import sql

    schema = "tenant_assets_" + uuid4().hex[:16]
    parts = urlsplit(POSTGRES_URL)
    query = dict(parse_qsl(parts.query, keep_blank_values=True))
    query["options"] = f"-c search_path={schema},public"
    scoped_url = urlunsplit(
        (parts.scheme, parts.netloc, parts.path, urlencode(query, quote_via=quote), parts.fragment)
    )
    payload = b"postgres tenant asset migration fixture"
    digest = sha256_bytes(payload)
    manifest = sign_c2pa_manifest(
        asset_sha256=digest,
        claim_generator="postgres-legacy-migration-test",
    )

    repository: PostgresRepository | None = None
    try:
        with psycopg.connect(POSTGRES_URL) as connection:
            connection.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
            connection.execute("CREATE EXTENSION IF NOT EXISTS vector")
            connection.execute(
                sql.SQL(
                    """CREATE TABLE {}.media_assets (
                        asset_id TEXT PRIMARY KEY,
                        payload_sha256 TEXT UNIQUE NOT NULL,
                        media_type TEXT NOT NULL,
                        storage_uri TEXT NOT NULL,
                        filename TEXT,
                        content_type TEXT,
                        byte_size BIGINT NOT NULL DEFAULT 0,
                        c2pa_verified BOOLEAN NOT NULL,
                        c2pa_manifest_json JSONB NOT NULL,
                        embedding vector(1024),
                        registered_at TIMESTAMPTZ NOT NULL
                    )"""
                ).format(sql.Identifier(schema))
            )
            connection.execute(
                sql.SQL("INSERT INTO {}.media_assets VALUES (%s,%s,'image','file:///legacy',%s,'image/png',%s,true,%s::jsonb,NULL,now())").format(
                    sql.Identifier(schema)
                ),
                (
                    f"ast-{digest[:12]}",
                    digest,
                    "legacy.png",
                    len(payload),
                    json.dumps(manifest.model_dump(mode="json")),
                ),
            )


            connection.execute(sql.SQL("""CREATE TABLE {}.pipeline_runs (
                run_id TEXT PRIMARY KEY, product TEXT NOT NULL, input_sha256 TEXT NOT NULL,
                model_id TEXT NOT NULL, params_hash TEXT NOT NULL, worker_mode TEXT NOT NULL,
                gate_status TEXT NOT NULL, review_status TEXT NOT NULL, claims_allowed BOOLEAN NOT NULL,
                bundle_sha256 TEXT NOT NULL, response_json JSONB NOT NULL, created_at TIMESTAMPTZ NOT NULL
            )""").format(sql.Identifier(schema)))
            connection.execute(sql.SQL("""CREATE TABLE {}.evidence_bundles (
                bundle_sha256 TEXT PRIMARY KEY, run_id TEXT NOT NULL, product TEXT NOT NULL,
                input_sha256 TEXT NOT NULL, gate_status TEXT NOT NULL, bundle_json JSONB NOT NULL,
                created_at TIMESTAMPTZ NOT NULL
            )""").format(sql.Identifier(schema)))
            connection.execute(sql.SQL("""CREATE TABLE {}.flywheel_links (
                link_id TEXT PRIMARY KEY, chain_id TEXT NOT NULL, step_index INTEGER NOT NULL,
                source_product TEXT NOT NULL, target_product TEXT NOT NULL,
                parent_bundle_sha256 TEXT NOT NULL, child_bundle_sha256 TEXT NOT NULL,
                source_run_id TEXT NOT NULL, target_run_id TEXT NOT NULL,
                redaction_policy_version TEXT NOT NULL, created_at TIMESTAMPTZ NOT NULL
            )""").format(sql.Identifier(schema)))
            connection.execute(sql.SQL("""CREATE TABLE {}.meaning_reviews (
                schema_version TEXT NOT NULL, review_id TEXT PRIMARY KEY, run_id TEXT NOT NULL,
                claim_id TEXT NOT NULL, bundle_sha256 TEXT NOT NULL, idempotency_key TEXT NOT NULL UNIQUE,
                reviewer_id TEXT NOT NULL, decision TEXT NOT NULL, review_status TEXT NOT NULL,
                claims_allowed BOOLEAN NOT NULL, rationale TEXT NOT NULL, receipt_sha256 TEXT NOT NULL UNIQUE,
                created_at TIMESTAMPTZ NOT NULL
            )""").format(sql.Identifier(schema)))
            connection.execute(
                sql.SQL("""INSERT INTO {}.pipeline_runs VALUES
                    ('pre-tenant-run','verify',%s,'test-model',%s,'mock','GATED_BLOCKED',
                    'draft_awaiting_meaning_review',false,%s,'{{}}'::jsonb,now())""").format(sql.Identifier(schema)),
                ("e" * 64, "f" * 64, "d" * 64),
            )
            connection.execute(
                sql.SQL("""INSERT INTO {}.evidence_bundles VALUES
                    (%s,'pre-tenant-run','verify',%s,'GATED_BLOCKED',%s::jsonb,now())""").format(sql.Identifier(schema)),
                ("d" * 64, "e" * 64, json.dumps({"run_id": "pre-tenant-run", "bundle_sha256": "d" * 64})),
            )
            connection.execute(
                sql.SQL("""INSERT INTO {}.flywheel_links VALUES
                    ('legacy-link','legacy-chain',0,'spatial','verify',%s,%s,
                     'pre-tenant-run','pre-tenant-run','v1',now())""").format(sql.Identifier(schema)),
                ("d" * 64, "d" * 64),
            )
            legacy_receipt = {
                "schema_version": "meaning-review-v1", "review_id": "mrv-pre-tenant-run",
                "run_id": "pre-tenant-run", "claim_id": "claim-1", "parent_bundle_sha256": "d" * 64,
                "idempotency_key": "pre-tenant-idempotency-001", "reviewer_id": "legacy-reviewer",
                "decision": "reject", "review_status": "rejected", "claims_allowed": False,
                "rationale": "legacy receipt", "created_at": "2026-12-05T00:00:00+00:00",
            }
            legacy_receipt["receipt_sha256"] = compute_params_hash(legacy_receipt)
            connection.execute(
                sql.SQL("""INSERT INTO {}.meaning_reviews VALUES
                    (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""").format(sql.Identifier(schema)),
                (legacy_receipt["schema_version"], legacy_receipt["review_id"], legacy_receipt["run_id"],
                 legacy_receipt["claim_id"], legacy_receipt["parent_bundle_sha256"], legacy_receipt["idempotency_key"],
                 legacy_receipt["reviewer_id"], legacy_receipt["decision"], legacy_receipt["review_status"],
                 legacy_receipt["claims_allowed"], legacy_receipt["rationale"], legacy_receipt["receipt_sha256"],
                 legacy_receipt["created_at"]),
            )

        repository = PostgresRepository(scoped_url)
        migrated = repository.get_asset(digest)
        assert migrated is not None and migrated.filename == "legacy.png"
        assert repository.get_asset(digest, tenant_principal_id="tenant-a") is None
        assert repository.get_run("pre-tenant-run") is not None
        assert repository.get_run("pre-tenant-run", tenant_principal_id="tenant-a") is None
        assert repository.list_meaning_reviews("pre-tenant-run")[0]["review_id"] == "mrv-pre-tenant-run"
        assert repository.list_meaning_reviews("pre-tenant-run", tenant_principal_id="tenant-a") == []
        assert repository.list_flywheel_links("legacy-chain")[0]["link_id"] == "legacy-link"
        assert repository.list_flywheel_links("legacy-chain", tenant_principal_id="tenant-a") == []

        legacy_bundle = {
            "run_id": "legacy-local-run", "bundle_sha256": "d" * 64,
            "input_sha256": "e" * 64, "model_id": "test-model", "params_hash": "f" * 64,
            "gate_status": "GATED_BLOCKED", "review_status": "draft_awaiting_meaning_review",
            "claims_allowed": False,
        }
        repository.save_run(
            run_id=legacy_bundle["run_id"], product="verify", worker_mode="mock",
            bundle=legacy_bundle, response_payload={"evidence_bundle": legacy_bundle},
        )
        for tenant in ("tenant-a", "tenant-b"):
            owned = {**legacy_bundle, "run_id": f"{tenant}-run", "bundle_sha256": ("1" if tenant == "tenant-a" else "2") * 64}
            repository.save_run(
                run_id=owned["run_id"], product="verify", worker_mode="mock", bundle=owned,
                response_payload={"evidence_bundle": owned}, tenant_principal_id=tenant,
            )
        assert repository.get_run("legacy-local-run") is not None
        assert repository.get_run("legacy-local-run", tenant_principal_id="tenant-a") is None
        assert repository.get_run("tenant-a-run", tenant_principal_id="tenant-b") is None
        assert repository.list_runs(tenant_principal_id="tenant-a")[1] == 1
        assert repository.list_runs(tenant_principal_id="tenant-b")[1] == 1
        tenant_review = {
            "schema_version": "meaning-review-v1", "review_id": "mrv-tenant-a",
            "run_id": "tenant-a-run", "claim_id": "claim-a", "parent_bundle_sha256": "1" * 64,
            "idempotency_key": "tenant-a-review-idempotency-001", "reviewer_id": "reviewer-a",
            "decision": "reject", "review_status": "rejected", "claims_allowed": False,
            "rationale": "tenant scoped receipt", "created_at": "2026-12-05T00:00:00+00:00",
        }
        tenant_review["receipt_sha256"] = compute_params_hash(tenant_review)
        repository.save_meaning_review(
            tenant_review, idempotency_key=tenant_review["idempotency_key"], tenant_principal_id="tenant-a"
        )
        assert repository.list_meaning_reviews("tenant-a-run", tenant_principal_id="tenant-a")[0]["review_id"] == "mrv-tenant-a"
        assert repository.list_meaning_reviews("tenant-a-run", tenant_principal_id="tenant-b") == []
        repository.save_flywheel_link(
            chain_id="tenant-a-chain", step_index=0, source_product="spatial", target_product="verify",
            parent_bundle_sha256="1" * 64, child_bundle_sha256="1" * 64,
            source_run_id="tenant-a-run", target_run_id="tenant-a-run",
            redaction_policy_version="v1", tenant_principal_id="tenant-a",
        )
        assert len(repository.list_flywheel_links("tenant-a-chain", tenant_principal_id="tenant-a")) == 1
        assert repository.list_flywheel_links("tenant-a-chain", tenant_principal_id="tenant-b") == []
        other_tenant_review = {
            **tenant_review,
            "review_id": "mrv-tenant-b",
            "reviewer_id": "reviewer-b",
            "rationale": "independent tenant receipt",
        }
        other_tenant_review["receipt_sha256"] = compute_params_hash(
            {key: value for key, value in other_tenant_review.items() if key != "receipt_sha256"}
        )
        saved_review, was_replay = repository.save_meaning_review(
            other_tenant_review,
            idempotency_key=tenant_review["idempotency_key"],
            tenant_principal_id="tenant-b",
        )
        assert saved_review["idempotency_key"] == tenant_review["idempotency_key"]
        assert saved_review["review_id"] == "mrv-tenant-b" and not was_replay
        replayed_review, was_replay = repository.save_meaning_review(
            other_tenant_review,
            idempotency_key=tenant_review["idempotency_key"],
            tenant_principal_id="tenant-b",
        )
        assert replayed_review["review_id"] == "mrv-tenant-b" and was_replay

        store = ContentAddressedAssetStore(repository=repository)
        for tenant, filename in (("tenant-a", "a.png"), ("tenant-b", "b.png")):
            store.register(
                AssetCreateRequest(
                    media_type="image",
                    payload_sha256=digest,
                    storage_uri=f"file:///{tenant}",
                    c2pa_verified=True,
                ),
                tenant_principal_id=tenant,
                filename=filename,
            )
        assert repository.get_asset(digest, tenant_principal_id="tenant-a").filename == "a.png"
        assert repository.get_asset(digest, tenant_principal_id="tenant-b").filename == "b.png"
        assert repository.get_asset(digest, tenant_principal_id=DEFAULT_TENANT_PRINCIPAL_ID).filename == "legacy.png"
    finally:
        if repository is not None and repository._conn is not None:
            repository._conn.close()
        with psycopg.connect(POSTGRES_URL) as connection:
            connection.execute(
                sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.Identifier(schema))
            )

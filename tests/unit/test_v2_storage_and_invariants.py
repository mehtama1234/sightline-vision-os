"""Unit tests for v2 Storage (CAS, SQLite, Postgres seam) and Invariants 7 & 8."""

from __future__ import annotations

import json
import sqlite3
from io import BytesIO
from pathlib import Path

import pytest

from apps.api.store import ContentAddressedAssetStore
from packages.core.c2pa import sign_c2pa_manifest
from packages.core.crypto import (
    build_evidence_bundle,
    compute_params_hash,
    scope_evidence_bundle_to_tenant,
    sha256_bytes,
)
from packages.core.invariants import (
    evaluate_invariant_6,
    evaluate_invariant_7,
    evaluate_invariant_8,
)
from packages.storage.cas import CasBlobStore, S3CasBlobStore, create_blob_store
from packages.storage.repository import (
    DEFAULT_TENANT_PRINCIPAL_ID,
    PostgresRepository,
    SqliteRepository,
    create_storage_repository,
)
from packages.workers.base import WorkerRequest
from packages.workers.factory import create_worker, get_worker_mode
from packages.workers.local_cpu_worker import LocalCpuVisionWorker


def test_cas_blob_store_idempotent_put_get_and_validation(tmp_path: Path) -> None:
    cas = CasBlobStore(tmp_path / "cas")
    payload = b"sightline-cas-unit-test-bytes"
    sha1, path1 = cas.put_bytes(payload)
    sha2, path2 = cas.put_bytes(payload)
    assert sha1 == sha2 == sha256_bytes(payload)
    assert path1 == path2
    assert cas.exists(sha1) is True
    assert cas.get_bytes(sha1) == payload
    assert cas.verify(sha1) is True
    assert cas.verify("0" * 64) is False
    assert cas.format_uri(sha1) == f"cas://{sha1[:2]}/{sha1}"

    path1.write_bytes(b"tampered local CAS bytes")
    with pytest.raises(ValueError, match="Local CAS integrity check failed"):
        cas.verify(sha1)
    with pytest.raises(ValueError, match="Local CAS integrity check failed"):
        cas.get_bytes(sha1)
    with pytest.raises(ValueError, match="Existing local CAS object is corrupt"):
        cas.put_bytes(payload)

    with pytest.raises(ValueError):
        cas.get_path("not-a-valid-sha256")


def test_local_cas_legacy_fallback_is_default_tenant_only(tmp_path: Path) -> None:
    cas_root = tmp_path / "cas"
    cas = CasBlobStore(cas_root)
    payload = b"legacy single namespace object"
    digest = sha256_bytes(payload)
    legacy_path = cas_root / digest[:2] / digest
    legacy_path.parent.mkdir(parents=True)
    legacy_path.write_bytes(payload)

    assert cas.get_bytes(digest) == payload
    assert cas.get_bytes(digest, tenant_principal_id="tenant-a") is None
    with cas.tenant_scope("tenant-a"):
        assert cas.get_bytes(digest) is None


class _MissingS3Object(Exception):
    response = {"Error": {"Code": "NoSuchKey"}}


class _ConditionalWriteConflict(Exception):
    response = {"Error": {"Code": "PreconditionFailed"}, "ResponseMetadata": {"HTTPStatusCode": 412}}


class _RetryableWriteConflict(Exception):
    response = {"Error": {"Code": "ConditionalRequestConflict"}, "ResponseMetadata": {"HTTPStatusCode": 409}}


class _MemoryS3Client:
    def __init__(self) -> None:
        self.objects: dict[str, tuple[bytes, dict[str, str]]] = {}

    def get_object(self, *, Bucket: str, Key: str) -> dict[str, object]:
        del Bucket
        if Key not in self.objects:
            raise _MissingS3Object()
        data, metadata = self.objects[Key]
        return {"Body": BytesIO(data), "Metadata": metadata}

    def head_object(self, *, Bucket: str, Key: str) -> dict[str, int]:
        del Bucket
        if Key not in self.objects:
            raise _MissingS3Object()
        return {"ContentLength": len(self.objects[Key][0])}

    def put_object(
        self,
        *,
        Bucket: str,
        Key: str,
        Body: bytes,
        Metadata: dict[str, str],
        ContentLength: int,
        IfNoneMatch: str,
    ) -> None:
        del Bucket
        assert IfNoneMatch == "*"
        assert len(Body) == ContentLength
        if Key in self.objects:
            raise _ConditionalWriteConflict()
        self.objects[Key] = (Body, Metadata)


class _RacingS3Client(_MemoryS3Client):
    def __init__(self, concurrent_body: bytes) -> None:
        super().__init__()
        self.concurrent_body = concurrent_body

    def put_object(self, *, Bucket: str, Key: str, Body: bytes, Metadata: dict[str, str], ContentLength: int, IfNoneMatch: str) -> None:
        del Body, Metadata, ContentLength
        assert IfNoneMatch == "*"
        self.objects[Key] = (self.concurrent_body, {"sha256": sha256_bytes(self.concurrent_body)})
        raise _ConditionalWriteConflict()


class _RetryableS3Client(_MemoryS3Client):
    def __init__(self) -> None:
        super().__init__()
        self.put_attempts = 0

    def put_object(self, *, Bucket: str, Key: str, Body: bytes, Metadata: dict[str, str], ContentLength: int, IfNoneMatch: str) -> None:
        self.put_attempts += 1
        if self.put_attempts == 1:
            raise _RetryableWriteConflict()
        super().put_object(
            Bucket=Bucket, Key=Key, Body=Body, Metadata=Metadata,
            ContentLength=ContentLength, IfNoneMatch=IfNoneMatch,
        )


def test_s3_cas_is_idempotent_and_verifies_immutable_content() -> None:
    client = _MemoryS3Client()
    cas = S3CasBlobStore("scene-evidence", prefix="tenant-a/cas", client=client)
    payload = b"pinned capture bytes"
    digest, uri = cas.put_bytes(payload)
    assert digest == sha256_bytes(payload)
    assert uri == cas.uri_for(digest)
    assert uri == f"s3://scene-evidence/{cas._key(digest)}"
    assert cas.put_bytes(payload) == (digest, uri)
    assert cas.exists(digest) is True
    assert cas.get_bytes(digest) == payload
    assert cas.exists("not-a-digest") is False
    assert cas.verify(sha256_bytes(b"missing object")) is False

    repository = SqliteRepository("sqlite:///:memory:")
    assets = ContentAddressedAssetStore(repository=repository, cas_store=cas)
    record = assets.upload_bytes(payload, filename="capture.png", content_type="image/png")
    assert record.payload_sha256 == digest
    assert record.storage_uri == uri
    assert cas.get_bytes(record.payload_sha256) == payload

    key = cas._key(digest)
    client.objects[key] = (b"tampered", {"sha256": digest})
    with pytest.raises(ValueError, match="integrity check failed"):
        cas.verify(digest)
    with pytest.raises(ValueError, match="integrity check failed"):
        cas.get_bytes(digest)
    with pytest.raises(ValueError, match="corrupt or inconsistent"):
        cas.put_bytes(payload)
    client.objects[key] = (payload, {"sha256": "c" * 64})
    with pytest.raises(ValueError, match="metadata digest mismatch"):
        cas.verify(digest)
    with pytest.raises(ValueError, match="metadata digest mismatch"):
        cas.get_bytes(digest)
    with pytest.raises(ValueError, match="corrupt or inconsistent"):
        cas.put_bytes(payload)

    client.objects.pop(key)
    legacy_key = cas._legacy_key(digest)
    client.objects[legacy_key] = (payload, {"sha256": digest})
    assert cas.get_bytes(digest) == payload
    assert cas.get_bytes(digest, tenant_principal_id="tenant-a") is None


def test_asset_metadata_isolated_by_tenant_with_shared_content_digest(tmp_path: Path) -> None:
    repository = SqliteRepository("sqlite:///:memory:")
    assets = ContentAddressedAssetStore(
        repository=repository,
        cas_store=CasBlobStore(tmp_path / "tenant-cas"),
    )
    payload = b"identical bytes may belong to two tenants"

    tenant_a = assets.upload_bytes(
        payload,
        tenant_principal_id="tenant-a",
        filename="tenant-a-capture.png",
    )
    tenant_b = assets.upload_bytes(
        payload,
        tenant_principal_id="tenant-b",
        filename="tenant-b-capture.png",
    )

    assert tenant_a.payload_sha256 == tenant_b.payload_sha256 == sha256_bytes(payload)
    assert tenant_a.asset_id != tenant_b.asset_id
    assert assets.get(tenant_a.payload_sha256, tenant_principal_id="tenant-a").filename == "tenant-a-capture.png"
    assert assets.get(tenant_a.payload_sha256, tenant_principal_id="tenant-b").filename == "tenant-b-capture.png"
    assert assets.get(tenant_a.payload_sha256, tenant_principal_id="tenant-c") is None
    assert assets.get(tenant_a.payload_sha256) is None
    assert tenant_a.storage_uri != tenant_b.storage_uri
    cas = assets.cas_store
    assert cas.get_bytes(tenant_a.payload_sha256, tenant_principal_id="tenant-a") == payload
    assert cas.get_bytes(tenant_a.payload_sha256, tenant_principal_id="tenant-b") == payload
    assert cas.get_bytes(tenant_a.payload_sha256, tenant_principal_id="tenant-c") is None


def test_sqlite_legacy_assets_migrate_to_local_tenant_without_cross_tenant_read(
    tmp_path: Path,
) -> None:
    database_path = tmp_path / "legacy-assets.sqlite"
    payload = b"legacy local asset row"
    digest = sha256_bytes(payload)
    manifest = sign_c2pa_manifest(
        asset_sha256=digest,
        claim_generator="legacy-migration-test",
    )
    with sqlite3.connect(database_path) as connection:
        connection.execute(
            """CREATE TABLE media_assets (
                asset_id TEXT PRIMARY KEY,
                payload_sha256 TEXT UNIQUE NOT NULL,
                media_type TEXT NOT NULL,
                storage_uri TEXT NOT NULL,
                filename TEXT,
                content_type TEXT,
                byte_size INTEGER NOT NULL DEFAULT 0,
                c2pa_verified INTEGER NOT NULL,
                c2pa_manifest_json TEXT NOT NULL,
                registered_at TEXT NOT NULL
            )"""
        )
        connection.execute(
            """INSERT INTO media_assets VALUES (
                ?, ?, 'image', 'file:///legacy/cas', 'legacy.png', 'image/png',
                ?, 1, ?, '2026-12-04T00:00:00Z'
            )""",
            (
                f"ast-{digest[:12]}",
                digest,
                len(payload),
                json.dumps(manifest.model_dump(mode="json")),
            ),
        )

    repository = SqliteRepository(f"sqlite:///{database_path}")
    migrated = repository.get_asset(digest)
    assert migrated is not None and migrated.filename == "legacy.png"
    assert repository.get_asset(digest, tenant_principal_id=DEFAULT_TENANT_PRINCIPAL_ID) is not None
    assert repository.get_asset(digest, tenant_principal_id="tenant-a") is None

def test_s3_cas_conditional_create_handles_concurrent_writer() -> None:
    payload = b"same concurrent content"
    digest = sha256_bytes(payload)
    same_client = _RacingS3Client(payload)
    same_cas = S3CasBlobStore("scene-evidence", client=same_client)
    assert same_cas.put_bytes(payload) == (digest, same_cas.uri_for(digest))

    corrupt_client = _RacingS3Client(b"different bytes")
    corrupt_cas = S3CasBlobStore("scene-evidence", client=corrupt_client)
    with pytest.raises(ValueError, match="corrupt or inconsistent"):
        corrupt_cas.put_bytes(payload)

    retry_client = _RetryableS3Client()
    retry_cas = S3CasBlobStore("scene-evidence", client=retry_client)
    assert retry_cas.put_bytes(payload) == (digest, retry_cas.uri_for(digest))
    assert retry_client.put_attempts == 2


def test_blob_store_configuration_defaults_local_and_fails_closed(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.delenv("SIGHTLINE_CAS_BACKEND", raising=False)
    assert isinstance(create_blob_store(tmp_path / "local-cas"), CasBlobStore)

    monkeypatch.setenv("SIGHTLINE_CAS_BACKEND", "s3")
    monkeypatch.delenv("SIGHTLINE_S3_BUCKET", raising=False)
    assert isinstance(create_blob_store(tmp_path / "explicit-local-cas"), CasBlobStore)
    with pytest.raises(ValueError, match="SIGHTLINE_S3_BUCKET is required"):
        create_blob_store()

    monkeypatch.setenv("SIGHTLINE_CAS_BACKEND", "unknown")
    with pytest.raises(ValueError, match="Unsupported SIGHTLINE_CAS_BACKEND"):
        create_blob_store()


def test_sqlite_repository_memory_and_url_dispatch() -> None:
    repo = create_storage_repository("sqlite:///:memory:")
    assert isinstance(repo, SqliteRepository)
    assert repo.backend_name == "sqlite"
    runs, total = repo.list_runs()
    assert runs == []
    assert total == 0
    repo.close()

    pg = create_storage_repository(
        "postgresql://user:pass@localhost:5432/sightline",
        connect_postgres=False,
    )
    assert isinstance(pg, PostgresRepository)
    assert pg.backend_name == "postgresql"

    with pytest.raises(ValueError, match="Unsupported SIGHTLINE_DATABASE_URL"):
        create_storage_repository("mysql://user:pass@localhost/db")


def test_invariant_6_local_mode_and_worker_factory() -> None:
    assert get_worker_mode("local") == "local"
    worker = create_worker("local")
    assert isinstance(worker, LocalCpuVisionWorker)

    ok_local = evaluate_invariant_6(worker_mode="local", offline_ready=True)
    assert ok_local.passed is True
    bad_local = evaluate_invariant_6(worker_mode="local", offline_ready=False)
    assert bad_local.passed is False


@pytest.mark.parametrize("mode", ["mock", "local"])
def test_vlm_worker_reports_grounding_without_authorizing_claims(mode: str) -> None:
    worker = create_worker(mode)
    result = worker.infer(
        WorkerRequest(
            pool="vlm",
            input_sha256="a" * 64,
            model_version="test-vlm",
            params={"question": "What is visible?"},
        )
    )

    claims = result.output["grounded_claims"]
    assert claims
    assert all(claim["claims_allowed"] is False for claim in claims)
    assert isinstance(result.output["metrics"]["grounded_candidates"], int)


def test_invariant_7_shield_gate_edge_cases() -> None:
    clean = evaluate_invariant_7(
        perturbation_cosine_drift=0.04,
        hidden_prompt_detections=0,
        c2pa_tamper_detected=False,
    )
    assert clean.passed is True
    assert clean.gate_status == "PASS"

    drift_breach = evaluate_invariant_7(
        perturbation_cosine_drift=0.121,
        hidden_prompt_detections=0,
        c2pa_tamper_detected=False,
    )
    assert drift_breach.passed is False
    assert drift_breach.gate_status == "GATED_BLOCKED"

    c2pa_breach = evaluate_invariant_7(
        perturbation_cosine_drift=0.01,
        hidden_prompt_detections=0,
        c2pa_tamper_detected=True,
    )
    assert c2pa_breach.passed is False
    assert c2pa_breach.gate_status == "GATED_BLOCKED"


def test_invariant_8_atlas_gate_edge_cases() -> None:
    ok = evaluate_invariant_8(
        radiometric_calibration_error_pct=1.2,
        cross_band_agreement_score=0.91,
        geo_or_scale_registration_px=0.9,
        cloud_cover_pct=12.0,
    )
    assert ok.passed is True
    assert ok.gate_status == "PASS"

    cal_req = evaluate_invariant_8(
        radiometric_calibration_error_pct=3.5,
        cross_band_agreement_score=0.90,
        geo_or_scale_registration_px=1.0,
        cloud_cover_pct=10.0,
    )
    assert cal_req.passed is False
    assert cal_req.gate_status == "CALIBRATION_REQUIRED"

    cloud_req = evaluate_invariant_8(
        radiometric_calibration_error_pct=1.0,
        cross_band_agreement_score=0.90,
        geo_or_scale_registration_px=1.0,
        cloud_cover_pct=42.0,
    )
    assert cloud_req.passed is False
    assert cloud_req.gate_status == "CALIBRATION_REQUIRED"

    blocked = evaluate_invariant_8(
        radiometric_calibration_error_pct=1.0,
        cross_band_agreement_score=0.72,
        geo_or_scale_registration_px=1.0,
        cloud_cover_pct=5.0,
    )
    assert blocked.passed is False
    assert blocked.gate_status == "GATED_BLOCKED"


def test_run_review_bundle_reads_are_tenant_scoped(tmp_path: Path) -> None:
    from packages.core.crypto import compute_params_hash
    from packages.storage.repository import SqliteRepository

    repository = SqliteRepository(f"sqlite:///{tmp_path / 'tenant-runs.sqlite'}")
    bundle = {
        "run_id": "run-tenant-a-001",
        "bundle_sha256": "a" * 64,
        "input_sha256": "b" * 64,
        "model_id": "test-model",
        "params_hash": "c" * 64,
        "gate_status": "BLOCKED",
        "review_status": "not_applicable",
        "claims_allowed": False,
    }
    repository.save_run(
        run_id=bundle["run_id"], product="verify", worker_mode="mock", bundle=bundle,
        response_payload={"evidence_bundle": bundle}, tenant_principal_id="tenant-a",
    )
    assert repository.get_run(bundle["run_id"], tenant_principal_id="tenant-a") is not None
    assert repository.get_run(bundle["run_id"], tenant_principal_id="tenant-b") is None
    assert repository.list_runs(tenant_principal_id="tenant-a")[1] == 1
    assert repository.list_runs(tenant_principal_id="tenant-b")[1] == 0
    assert repository.get_evidence_bundle(bundle["bundle_sha256"], tenant_principal_id="tenant-a") == bundle
    assert repository.get_evidence_bundle(bundle["bundle_sha256"], tenant_principal_id="tenant-b") is None
    repository.save_flywheel_link(
        chain_id="tenant-a-chain", step_index=0, source_product="spatial", target_product="verify",
        parent_bundle_sha256=bundle["bundle_sha256"], child_bundle_sha256=bundle["bundle_sha256"],
        source_run_id=bundle["run_id"], target_run_id=bundle["run_id"],
        redaction_policy_version="v1", tenant_principal_id="tenant-a",
    )
    assert len(repository.list_flywheel_links("tenant-a-chain", tenant_principal_id="tenant-a")) == 1
    assert repository.list_flywheel_links("tenant-a-chain", tenant_principal_id="tenant-b") == []
    assert len(repository.get_run(bundle["run_id"], tenant_principal_id="tenant-a")["flywheel_links"]) == 1

    review = {
        "schema_version": "meaning-review-v1", "review_id": "mrv-tenant-a-001",
        "run_id": bundle["run_id"], "claim_id": "claim-1",
        "parent_bundle_sha256": bundle["bundle_sha256"], "reviewer_id": "reviewer-a",
        "decision": "reject", "review_status": "rejected", "claims_allowed": False,
        "rationale": "test receipt", "created_at": "2026-12-05T00:00:00Z",
        "idempotency_key": "tenant-a-review-key-001",
    }
    review["receipt_sha256"] = compute_params_hash(review)
    saved, replayed = repository.save_meaning_review(
        review, idempotency_key="tenant-a-review-key-001", tenant_principal_id="tenant-a"
    )
    assert saved["review_id"] == review["review_id"] and not replayed
    assert repository.list_meaning_reviews(bundle["run_id"], tenant_principal_id="tenant-a")[0]["review_id"] == review["review_id"]
    assert repository.list_meaning_reviews(bundle["run_id"], tenant_principal_id="tenant-b") == []
    assert repository.get_run(bundle["run_id"], tenant_principal_id="tenant-b") is None
    repository.close()


def test_run_identifier_and_bundle_digest_collisions_fail_closed(tmp_path: Path) -> None:
    from packages.storage.repository import SqliteRepository

    repository = SqliteRepository(f"sqlite:///{tmp_path / 'tenant-run-collision.sqlite'}")
    def bundle(digest: str) -> dict[str, object]:
        return {
            "run_id": "shared-run-id", "bundle_sha256": digest,
            "input_sha256": "b" * 64, "model_id": "test-model",
            "params_hash": "c" * 64, "gate_status": "BLOCKED",
            "review_status": "not_applicable", "claims_allowed": False,
        }
    original = bundle("a" * 64)
    repository.save_run(
        run_id="shared-run-id", product="verify", worker_mode="mock", bundle=original,
        response_payload={}, tenant_principal_id="tenant-a",
    )
    with pytest.raises(ValueError, match="already owned"):
        repository.save_run(
            run_id="shared-run-id", product="verify", worker_mode="mock", bundle=bundle("d" * 64),
            response_payload={}, tenant_principal_id="tenant-b",
        )
    # A cross-tenant collision must never replace either the run or its bundle.
    assert repository.get_run("shared-run-id", tenant_principal_id="tenant-a")["bundle_sha256"] == "a" * 64
    assert repository.get_evidence_bundle("a" * 64, tenant_principal_id="tenant-a")["run_id"] == "shared-run-id"

    with pytest.raises(ValueError, match="already owned"):
        repository.save_run(
            run_id="tenant-b-run", product="verify", worker_mode="mock", bundle=bundle("a" * 64),
            response_payload={}, tenant_principal_id="tenant-b",
        )
    assert repository.get_run("tenant-b-run", tenant_principal_id="tenant-b") is None
    assert repository.get_run("shared-run-id", tenant_principal_id="tenant-a")["bundle_sha256"] == "a" * 64
    repository.close()


def test_identical_runs_can_be_persisted_for_separate_tenants(tmp_path: Path) -> None:
    repository = SqliteRepository(f"sqlite:///{tmp_path / 'tenant-scoped-run-identities.sqlite'}")

    def tenant_bundle(tenant: str) -> dict[str, object]:
        bundle = build_evidence_bundle(
            {
                "run_id": "run-shared-parameters",
                "product": "spatial",
                "input_sha256": sha256_bytes(b"same tenant-owned content"),
                "fundamental_limit": "information",
                "model_id": "vggt-1.0+gsplat-1.4",
                "params_hash": compute_params_hash({"view_count": 12}),
                "c2pa_verified": True,
                "gate_status": "PASS",
                "review_status": "draft_awaiting_meaning_review",
                "claims_allowed": False,
                "cvpr_trace": {
                    "pillar": "02-threed-geometry-splatting",
                    "subtheme": "feed-forward-3dgs",
                    "lab_receipt": "labs/lab02_threed_geometry_splatting.py",
                },
            }
        ).model_dump(mode="json", exclude_none=True)
        scope_evidence_bundle_to_tenant(bundle, tenant)
        return bundle

    tenant_a = tenant_bundle("tenant-a")
    tenant_b = tenant_bundle("tenant-b")
    for tenant, bundle in (("tenant-a", tenant_a), ("tenant-b", tenant_b)):
        repository.save_run(
            run_id=str(bundle["run_id"]),
            product="spatial",
            worker_mode="mock",
            bundle=bundle,
            response_payload={"evidence_bundle": bundle},
            tenant_principal_id=tenant,
        )

    assert tenant_a["run_id"] != tenant_b["run_id"]
    assert tenant_a["bundle_sha256"] != tenant_b["bundle_sha256"]
    assert repository.get_run(str(tenant_a["run_id"]), tenant_principal_id="tenant-a") is not None
    assert repository.get_run(str(tenant_b["run_id"]), tenant_principal_id="tenant-b") is not None
    assert repository.get_run(str(tenant_b["run_id"]), tenant_principal_id="tenant-a") is None
    repository.close()


def test_meaning_review_idempotency_is_tenant_scoped_and_legacy_replayable(tmp_path: Path) -> None:
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from packages.storage.repository import SqliteRepository

    repository = SqliteRepository(f"sqlite:///{tmp_path / 'tenant-review-idempotency.sqlite'}")

    def review(review_id: str, tenant: str, *, stored_key: str) -> dict[str, object]:
        record: dict[str, object] = {
            "schema_version": "meaning-review-v1",
            "review_id": review_id,
            "run_id": f"{tenant}-run",
            "claim_id": "claim-1",
            "parent_bundle_sha256": ("a" if tenant == "tenant-a" else "b") * 64,
            "idempotency_key": stored_key,
            "reviewer_id": f"reviewer-{tenant}",
            "decision": "reject",
            "review_status": "rejected",
            "claims_allowed": False,
            "rationale": f"review for {tenant}",
            "created_at": "2026-12-05T00:00:00+00:00",
        }
        record["receipt_sha256"] = compute_params_hash(record)
        return record

    # The same caller-visible key is independently usable by two tenants.
    key = "shared-public-key"
    tenant_a = review("review-a", "tenant-a", stored_key=key)
    tenant_b = review("review-b", "tenant-b", stored_key=key)
    saved_a, replayed_a = repository.save_meaning_review(
        tenant_a, idempotency_key=key, tenant_principal_id="tenant-a"
    )
    saved_b, replayed_b = repository.save_meaning_review(
        tenant_b, idempotency_key=key, tenant_principal_id="tenant-b"
    )
    assert saved_a["idempotency_key"] == saved_b["idempotency_key"] == key
    assert not replayed_a and not replayed_b
    assert repository.save_meaning_review(
        tenant_a, idempotency_key=key, tenant_principal_id="tenant-a"
    )[1]
    assert repository.save_meaning_review(
        tenant_b, idempotency_key=key, tenant_principal_id="tenant-b"
    )[1]

    # Pre-partition rows retain their raw key and remain replayable without rewrite.
    legacy_key = "legacy-public-key"
    legacy = review("legacy-review", "sightline-local-default", stored_key=legacy_key)
    legacy_row = {
        "tenant_principal_id": "sightline-local-default",
        **{key: value for key, value in legacy.items() if key != "parent_bundle_sha256"},
        "bundle_sha256": legacy["parent_bundle_sha256"],
    }
    columns = tuple(legacy_row)
    repository._conn.execute(
        f"INSERT INTO meaning_reviews ({', '.join(columns)}) VALUES ({', '.join('?' for _ in columns)})",
        tuple(legacy_row.values()),
    )
    repository._conn.commit()
    replayed_legacy, was_legacy_replay = repository.save_meaning_review(
        legacy, idempotency_key=legacy_key
    )
    assert replayed_legacy["idempotency_key"] == legacy_key and was_legacy_replay

    # Distinct repository connections racing on the same tenant/key must converge
    # on one append-only receipt, returning one creation and one replay.
    competitor = SqliteRepository(f"sqlite:///{tmp_path / 'tenant-review-idempotency.sqlite'}")
    with ThreadPoolExecutor(max_workers=2) as pool:
        for index in range(20):
            concurrent_key = f"concurrent-review-key-{index:02d}"
            concurrent_review = review(
                f"concurrent-review-{index:02d}", "tenant-c", stored_key=concurrent_key
            )
            barrier = Barrier(2)

            def save(
                repo: SqliteRepository,
                barrier: Barrier = barrier,
                concurrent_review: dict[str, object] = concurrent_review,
                concurrent_key: str = concurrent_key,
            ) -> tuple[dict[str, object], bool]:
                barrier.wait()
                return repo.save_meaning_review(
                    concurrent_review,
                    idempotency_key=concurrent_key,
                    tenant_principal_id="tenant-c",
                )

            first = pool.submit(save, repository)
            second = pool.submit(save, competitor)
            outcomes = [first.result(), second.result()]
            assert sorted(was_replay for _receipt, was_replay in outcomes) == [False, True]
            assert outcomes[0][0]["review_id"] == outcomes[1][0]["review_id"]
    competitor.close()
    repository.close()

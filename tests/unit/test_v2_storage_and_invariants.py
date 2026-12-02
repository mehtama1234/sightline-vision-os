"""Unit tests for v2 Storage (CAS, SQLite, Postgres seam) and Invariants 7 & 8."""

from __future__ import annotations

from pathlib import Path

import pytest

from packages.core.crypto import sha256_bytes
from packages.core.invariants import (
    evaluate_invariant_6,
    evaluate_invariant_7,
    evaluate_invariant_8,
)
from packages.storage.cas import CasBlobStore
from packages.storage.repository import (
    PostgresRepository,
    SqliteRepository,
    create_storage_repository,
)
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
    assert cas.format_uri(sha1) == f"cas://{sha1[:2]}/{sha1}"

    with pytest.raises(ValueError):
        cas.get_path("not-a-valid-sha256")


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

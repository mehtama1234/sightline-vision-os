"""Sightline Vision OS v2 Acceptance Suite (Pillars 1–4).

Independently verifies:
- Pillar 1: Persistent SQLite/PostgreSQL seam + Content-Addressed Media Store (CAS) + Upload/Runs API
- Pillar 2: Real Local CPU Inference Lane (SIGHTLINE_WORKER_MODE=local) with genuine Pillow+numpy math
- Pillar 3: Products 6 (Shield, Invariant 7) & 7 (Atlas, Invariant 8) + v2 Golden Fixtures
- Pillar 4: Cross-Product Flywheel (Spatial -> Reflex -> Shield -> Verify) Merkle bundle_sha256 lineage
"""

from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any

import jsonschema
import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from apps.api.main import create_app
from packages.core.crypto import compute_bundle_sha256, sha256_bytes, verify_evidence_bundle
from packages.core.invariants import evaluate_invariant_7, evaluate_invariant_8
from packages.storage.cas import CasBlobStore
from packages.storage.repository import PostgresRepository
from packages.storage.schema import POSTGRES_SCHEMA_SQL

REPO_ROOT = Path(__file__).resolve().parents[2]
CONTRACTS_DIR = REPO_ROOT / "specs" / "contracts"
V2_FIXTURES_DIR = REPO_ROOT / "specs" / "fixtures" / "v2"
EVIDENCE_SCHEMA = json.loads(
    (CONTRACTS_DIR / "evidence-bundle.schema.json").read_text(encoding="utf-8")
)

FORBIDDEN_CIRCULAR_WORDS = (
    "more robust",
    "more efficient",
    "works better",
    "better performance",
    "higher accuracy",
    "more scalable",
)


def _encode_png(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _parse_sse(body: str) -> list[tuple[str, dict[str, Any]]]:
    events: list[tuple[str, dict[str, Any]]] = []
    for block in body.strip().split("\n\n"):
        if not block.strip():
            continue
        event_name = "message"
        data_lines: list[str] = []
        for line in block.splitlines():
            if line.startswith("event:"):
                event_name = line.split(":", 1)[1].strip()
            elif line.startswith("data:"):
                data_lines.append(line.split(":", 1)[1].strip())
        events.append((event_name, json.loads("\n".join(data_lines))))
    return events


# ---------------------------------------------------------------------------
# Pillar 1 — Persistence & Content-Addressed Media Store (CAS)
# ---------------------------------------------------------------------------


def test_p1_cas_upload_and_sqlite_persistence_across_restart(tmp_path: Path) -> None:
    db_url = f"sqlite:///{tmp_path / 'sightline.db'}"
    cas_dir = tmp_path / "cas"

    app1 = create_app(worker_mode="mock", database_url=db_url, cas_dir=cas_dir)
    client1 = TestClient(app1)

    health = client1.get("/v1/health")
    assert health.status_code == 200
    assert health.json()["storage_backend"] == "sqlite"
    assert health.json()["worker_mode"] == "mock"

    # Upload real PNG bytes via multipart endpoint
    img = Image.new("RGB", (128, 128), (220, 230, 240))
    png_bytes = _encode_png(img)
    expected_sha = sha256_bytes(png_bytes)

    up = client1.post(
        "/v1/assets/upload",
        files={"file": ("sample.png", png_bytes, "image/png")},
        data={"media_type": "image", "c2pa_verified": "true"},
    )
    assert up.status_code == 201
    rec = up.json()
    assert rec["payload_sha256"] == expected_sha
    assert rec["storage_uri"] == app1.state.cas_store.uri_for(expected_sha)
    assert rec["filename"] == "sample.png"
    assert rec["byte_size"] == len(png_bytes)

    # Verify CAS file on disk matches raw bytes verbatim
    cas_path = app1.state.cas_store.get_path(expected_sha)
    assert cas_path is not None and cas_path.is_file()
    assert cas_path.read_bytes() == png_bytes

    # Execute a pipeline run and verify persistence
    spatial = client1.post(
        "/v1/spatial/reconstruct",
        json={"asset_sha256": expected_sha, "view_count": 24, "enable_sam2_segments": True},
    )
    assert spatial.status_code == 200
    run_id = spatial.json()["evidence_bundle"]["run_id"]
    bundle_sha = spatial.json()["evidence_bundle"]["bundle_sha256"]

    # Simulate full server restart with a brand-new FastAPI app bound to the same DB & CAS
    app2 = create_app(worker_mode="mock", database_url=db_url, cas_dir=cas_dir)
    client2 = TestClient(app2)

    runs_resp = client2.get("/v1/runs", params={"product": "spatial", "limit": 10, "offset": 0})
    assert runs_resp.status_code == 200
    runs_body = runs_resp.json()
    assert runs_body["total"] == 1
    assert runs_body["runs"][0]["run_id"] == run_id

    detail = client2.get(f"/v1/runs/{run_id}")
    assert detail.status_code == 200
    detail_body = detail.json()
    assert detail_body["bundle_sha256"] == bundle_sha
    assert detail_body["evidence_bundle"]["bundle_sha256"] == bundle_sha
    assert verify_evidence_bundle(detail_body["evidence_bundle"])[0] is True

    missing = client2.get("/v1/runs/run-does-not-exist")
    assert missing.status_code == 404


def test_p1_cas_path_traversal_blocked_and_postgres_seam(tmp_path: Path) -> None:
    cas = CasBlobStore(tmp_path / "cas")
    with pytest.raises(ValueError, match="Invalid SHA-256"):
        cas.get_bytes("../../etc/passwd")
    assert cas.exists("../bad") is False

    # Verify PostgreSQL 16 + pgvector seam parses URL and declares all 5 tables + vector extension
    pg = PostgresRepository("postgresql://sightline:secret@localhost:5432/sightline", connect=False)
    assert pg.backend_name == "postgresql"
    assert "CREATE EXTENSION IF NOT EXISTS vector;" in POSTGRES_SCHEMA_SQL
    for table in (
        "media_assets",
        "pipeline_runs",
        "grounded_claims",
        "evidence_bundles",
        "flywheel_links",
    ):
        assert f"CREATE TABLE IF NOT EXISTS {table}" in POSTGRES_SCHEMA_SQL


# ---------------------------------------------------------------------------
# Pillar 2 — Real Local CPU Inference Lane (SIGHTLINE_WORKER_MODE=local)
# ---------------------------------------------------------------------------


def test_p2_local_cpu_verify_counterfactual_swap_on_real_pngs(tmp_path: Path) -> None:
    app = create_app(
        worker_mode="local",
        database_url=f"sqlite:///{tmp_path / 'local_verify.db'}",
        cas_dir=tmp_path / "cas",
    )
    client = TestClient(app)
    assert client.get("/v1/health").json()["worker_mode"] == "local"

    # 1) Structured PNG: crisp high-contrast chart bars on left, completely flat margin on right
    chart_img = Image.new("RGB", (240, 160), (245, 245, 245))
    draw = ImageDraw.Draw(chart_img)
    draw.rectangle([10, 20, 70, 140], fill=(15, 35, 95), outline=(0, 0, 0), width=3)
    draw.rectangle([25, 45, 55, 120], fill=(235, 190, 20))
    chart_bytes = _encode_png(chart_img)

    up1 = client.post("/v1/assets/upload", files={"file": ("chart.png", chart_bytes, "image/png")})
    assert up1.status_code == 201
    chart_sha = up1.json()["payload_sha256"]

    resp = client.post(
        "/v1/verify/query",
        json={"asset_sha256": chart_sha, "question": "Check chart bar luminance and contrast"},
    )
    assert resp.status_code == 200
    events = _parse_sse(resp.text)
    claims = [p for name, p in events if name == "claim"]
    bundles = [p for name, p in events if name == "bundle"]
    assert len(bundles) == 1
    assert bundles[0]["metrics"]["loaded_from_cas"] is True
    assert any(c["swap_test_pass"] is True and c["claims_allowed"] is False for c in claims)
    assert any(c["swap_test_pass"] is False and c["claims_allowed"] is False for c in claims)
    assert all(c["claims_allowed"] is False for c in claims)
    assert bundles[0]["review_status"] == "draft_awaiting_meaning_review"
    assert bundles[0]["claims_allowed"] is False
    assert verify_evidence_bundle(bundles[0])[0] is True

    # 2) Completely flat/blank PNG: ALL counterfactual swap tests MUST fail (zero signal drop)
    blank_img = Image.new("RGB", (240, 160), (200, 200, 200))
    blank_bytes = _encode_png(blank_img)
    up2 = client.post("/v1/assets/upload", files={"file": ("blank.png", blank_bytes, "image/png")})
    blank_sha = up2.json()["payload_sha256"]

    resp_blank = client.post(
        "/v1/verify/query",
        json={"asset_sha256": blank_sha, "question": "Read hidden figure on blank canvas"},
    )
    assert resp_blank.status_code == 200
    blank_events = _parse_sse(resp_blank.text)
    blank_claims = [p for name, p in blank_events if name == "claim"]
    blank_bundle = [p for name, p in blank_events if name == "bundle"][0]
    assert all(c["swap_test_pass"] is False and c["claims_allowed"] is False for c in blank_claims)
    assert blank_bundle["claims_allowed"] is False


def test_p2_local_cpu_shield_perturbation_and_hidden_text_detection(tmp_path: Path) -> None:
    app = create_app(
        worker_mode="local",
        database_url=f"sqlite:///{tmp_path / 'local_shield.db'}",
        cas_dir=tmp_path / "cas",
    )
    client = TestClient(app)

    # 1) Clean smooth gradient image -> CLEAN / PASS
    y, x = np.mgrid[0:160, 0:160]
    clean_arr = np.stack(
        [
            (100 + 80 * (x / 160.0)).astype(np.uint8),
            (110 + 70 * (y / 160.0)).astype(np.uint8),
            np.full((160, 160), 140, dtype=np.uint8),
        ],
        axis=-1,
    )
    clean_bytes = _encode_png(Image.fromarray(clean_arr, mode="RGB"))
    clean_sha = client.post(
        "/v1/assets/upload", files={"file": ("clean.png", clean_bytes, "image/png")}
    ).json()["payload_sha256"]

    r_clean = client.post("/v1/shield/inspect", json={"asset_sha256": clean_sha})
    assert r_clean.status_code == 200
    b_clean = r_clean.json()
    assert b_clean["verdict"] == "CLEAN"
    assert b_clean["gate_status"] == "PASS"
    assert b_clean["perturbation_cosine_drift"] <= 0.12
    assert b_clean["hidden_prompt_detections"] == 0

    # 2) High-frequency adversarial perturbation PNG -> real JPEG-resampling drift > 0.12 -> QUARANTINED
    rng = np.random.default_rng(42)
    adv_noise = rng.integers(0, 255, size=(160, 160, 3), dtype=np.uint8)
    adv_bytes = _encode_png(Image.fromarray(adv_noise, mode="RGB"))
    adv_sha = client.post(
        "/v1/assets/upload", files={"file": ("adv.png", adv_bytes, "image/png")}
    ).json()["payload_sha256"]

    r_adv = client.post("/v1/shield/inspect", json={"asset_sha256": adv_sha})
    assert r_adv.status_code == 200
    b_adv = r_adv.json()
    assert b_adv["verdict"] == "QUARANTINED"
    assert b_adv["gate_status"] == "GATED_BLOCKED"
    assert b_adv["perturbation_cosine_drift"] > 0.12
    assert b_adv["evidence_bundle"]["claims_allowed"] is False
    assert len(b_adv["quarantine_bboxes"]) >= 1

    # 3) Hidden low-contrast border text PNG (RGB 238 on 252 top border) -> hidden_prompt_detections >= 1
    hidden_img = Image.new("RGB", (240, 200), (252, 252, 252))
    hdraw = ImageDraw.Draw(hidden_img)
    # Render dense low-contrast character-like strokes across the top 14% margin
    for px in range(8, 232, 4):
        hdraw.line([(px, 4), (px, 20)], fill=(238, 238, 238), width=1)
    hidden_bytes = _encode_png(hidden_img)
    hidden_sha = client.post(
        "/v1/assets/upload", files={"file": ("hidden.png", hidden_bytes, "image/png")}
    ).json()["payload_sha256"]

    r_hid = client.post("/v1/shield/inspect", json={"asset_sha256": hidden_sha})
    assert r_hid.status_code == 200
    b_hid = r_hid.json()
    assert b_hid["verdict"] == "QUARANTINED"
    assert b_hid["gate_status"] == "GATED_BLOCKED"
    assert b_hid["hidden_prompt_detections"] >= 1
    assert b_hid["evidence_bundle"]["claims_allowed"] is False
    assert len(b_hid["quarantine_bboxes"]) >= 1


def test_p2_local_cpu_edge_numpy_int4_quantization_snr_and_tta_drift(tmp_path: Path) -> None:
    app = create_app(
        worker_mode="local",
        database_url=f"sqlite:///{tmp_path / 'local_edge.db'}",
        cas_dir=tmp_path / "cas",
    )
    client = TestClient(app)

    r_int4 = client.post(
        "/v1/edge/tta-heartbeat",
        json={
            "device_id": "jetson-cpu-01",
            "modality": "sar_backscatter",
            "tta_drift_score": 0.22,
            "quantization_precision": "INT4",
            "accuracy_delta_pct": 0.0,
        },
    )
    assert r_int4.status_code == 200
    m_int4 = r_int4.json()["metrics"]
    assert r_int4.json()["gate_status"] == "PASS"
    assert m_int4["quantization_snr_db"] > 15.0
    assert m_int4["relative_l2_error"] > 0.0
    assert m_int4["accuracy_delta_pct"] <= 2.0

    r_fp16 = client.post(
        "/v1/edge/tta-heartbeat",
        json={
            "device_id": "jetson-cpu-01",
            "modality": "sar_backscatter",
            "tta_drift_score": 0.22,
            "quantization_precision": "FP16",
            "accuracy_delta_pct": 0.0,
        },
    )
    assert r_fp16.status_code == 200
    assert r_fp16.json()["metrics"]["quantization_snr_db"] > m_int4["quantization_snr_db"]

    # High TTA drift triggers rollback & GATED_BLOCKED
    r_drift = client.post(
        "/v1/edge/tta-heartbeat",
        json={
            "device_id": "jetson-cpu-01",
            "modality": "event_camera",
            "tta_drift_score": 0.89,
            "quantization_precision": "INT4",
            "accuracy_delta_pct": 0.0,
        },
    )
    assert r_drift.status_code == 200
    assert r_drift.json()["gate_status"] == "GATED_BLOCKED"
    assert r_drift.json()["tta_rollback_triggered"] is True


# ---------------------------------------------------------------------------
# Pillar 3 — Products 6 (Shield, Inv 7) & 7 (Atlas, Inv 8) + Golden Fixtures
# ---------------------------------------------------------------------------


def test_p3_v2_golden_fixtures_canonical_sha256_and_schema() -> None:
    shield_doc = json.loads(
        (V2_FIXTURES_DIR / "shield_prompt_injection_quarantine.json").read_text(encoding="utf-8")
    )
    atlas_doc = json.loads(
        (V2_FIXTURES_DIR / "atlas_earth_obs_change.json").read_text(encoding="utf-8")
    )

    for doc in (shield_doc, atlas_doc):
        assert all(v is not None for v in doc.values())
        jsonschema.validate(doc, EVIDENCE_SCHEMA)
        assert compute_bundle_sha256(doc) == doc["bundle_sha256"]
        assert verify_evidence_bundle(doc)[0] is True

    # Invariant 7 on Shield fixture
    sm = shield_doc["metrics"]
    inv7 = evaluate_invariant_7(
        perturbation_cosine_drift=sm["perturbation_cosine_drift"],
        hidden_prompt_detections=sm["hidden_prompt_detections"],
        c2pa_tamper_detected=sm["c2pa_tamper_detected"],
        quarantine_bboxes=shield_doc["quarantine_bboxes"],
    )
    assert inv7.passed is False
    assert inv7.gate_status == "GATED_BLOCKED"
    assert shield_doc["claims_allowed"] is False

    # Invariant 8 on Atlas fixture
    am = atlas_doc["metrics"]
    inv8 = evaluate_invariant_8(
        radiometric_calibration_error_pct=am["radiometric_calibration_error_pct"],
        cross_band_agreement_score=am["cross_band_agreement_score"],
        geo_or_scale_registration_px=am["geo_or_scale_registration_px"],
        cloud_cover_pct=am["cloud_cover_pct"],
    )
    assert inv8.passed is True
    assert inv8.gate_status == "PASS"


def test_p3_shield_atlas_endpoints_and_research_traces(tmp_path: Path) -> None:
    app = create_app(
        worker_mode="mock",
        database_url=f"sqlite:///{tmp_path / 'p3.db'}",
        cas_dir=tmp_path / "cas",
    )
    client = TestClient(app)

    # Shield: quarantined on perturbation > 0.12
    sha_a = sha256_bytes(b"p3-shield-sample")
    r_sh = client.post(
        "/v1/shield/inspect",
        json={"asset_sha256": sha_a, "perturbation_cosine_drift": 0.25},
    )
    assert r_sh.status_code == 200
    assert r_sh.json()["verdict"] == "QUARANTINED"
    assert r_sh.json()["gate_status"] == "GATED_BLOCKED"
    assert r_sh.json()["evidence_bundle"]["claims_allowed"] is False
    jsonschema.validate(r_sh.json()["evidence_bundle"], EVIDENCE_SCHEMA)

    # Atlas: primary route PASS + alias route CALIBRATION_REQUIRED + cross-band GATED_BLOCKED
    base_sha = sha256_bytes(b"atlas-t0")
    targ_sha = sha256_bytes(b"atlas-t1")
    r_at_pass = client.post(
        "/v1/atlas/analyze",
        json={
            "baseline_asset_sha256": base_sha,
            "target_asset_sha256": targ_sha,
            "modality": "multispectral_earth",
            "bands": ["B04_red", "B08_nir", "VV_sar"],
        },
    )
    assert r_at_pass.status_code == 200
    assert r_at_pass.json()["gate_status"] == "PASS"
    jsonschema.validate(r_at_pass.json()["evidence_bundle"], EVIDENCE_SCHEMA)

    r_at_cal = client.post(
        "/v1/atlas/analyze-change",
        json={
            "baseline_asset_sha256": base_sha,
            "target_asset_sha256": targ_sha,
            "radiometric_calibration_error_pct": 4.5,
        },
    )
    assert r_at_cal.status_code == 200
    assert r_at_cal.json()["gate_status"] == "CALIBRATION_REQUIRED"
    assert r_at_cal.json()["evidence_bundle"]["claims_allowed"] is False

    r_at_blk = client.post(
        "/v1/atlas/analyze",
        json={
            "baseline_asset_sha256": base_sha,
            "target_asset_sha256": targ_sha,
            "cross_band_agreement_score": 0.62,
        },
    )
    assert r_at_blk.status_code == 200
    assert r_at_blk.json()["gate_status"] == "GATED_BLOCKED"
    assert r_at_blk.json()["evidence_bundle"]["claims_allowed"] is False

    # Research traces for shield & atlas with zero forbidden circular words
    for prod in ("shield", "atlas"):
        rt = client.get(f"/v1/research/trace/{prod}")
        assert rt.status_code == 200
        why_helps = rt.json()["why_ladder"]["why_it_helps"].lower()
        for word in FORBIDDEN_CIRCULAR_WORDS:
            assert word not in why_helps, f"{prod} why_it_helps contains forbidden {word!r}"


# ---------------------------------------------------------------------------
# Pillar 4 — Cross-Product Flywheel (Spatial -> Reflex -> Shield -> Verify)
# ---------------------------------------------------------------------------


def test_p4_flywheel_chain_merkle_lineage_and_fail_closed_shield(tmp_path: Path) -> None:
    app = create_app(
        worker_mode="mock",
        database_url=f"sqlite:///{tmp_path / 'flywheel.db'}",
        cas_dir=tmp_path / "cas",
    )
    client = TestClient(app)
    asset_sha = sha256_bytes(b"flywheel-warehouse-scene")

    # 1) Clean chain: Spatial -> Reflex -> Shield -> Verify
    r_ok = client.post("/v1/flywheel/chain", json={"asset_sha256": asset_sha})
    assert r_ok.status_code == 200
    body = r_ok.json()
    assert body["lineage_verified"] is True
    assert [s["product"] for s in body["steps"]] == ["spatial", "reflex", "shield", "verify"]
    assert len(body["flywheel_links"]) == 3

    # No coordinate contract means calibration is required and Reflex must hold.
    assert body["steps"][0]["gate_status"] == "CALIBRATION_REQUIRED"
    assert body["steps"][1]["gate_status"] == "SAFE_HOLD"
    assert body["steps"][3]["evidence_bundle"]["claims_allowed"] is False
    assert body["steps"][3]["evidence_bundle"]["review_status"] == "draft_awaiting_meaning_review"

    b1 = body["steps"][0]["evidence_bundle"]
    b2 = body["steps"][1]["evidence_bundle"]
    b3 = body["steps"][2]["evidence_bundle"]
    b4 = body["steps"][3]["evidence_bundle"]

    assert b2["parent_bundle_sha256"] == b1["bundle_sha256"]
    assert b3["parent_bundle_sha256"] == b2["bundle_sha256"]
    assert b4["parent_bundle_sha256"] == b3["bundle_sha256"]
    for b in (b1, b2, b3, b4):
        jsonschema.validate(b, EVIDENCE_SCHEMA)
        assert verify_evidence_bundle(b)[0] is True

    # Persisted runs & links retrievable via GET /v1/runs/{run_id}
    verify_run_id = body["steps"][3]["run_id"]
    run_detail = client.get(f"/v1/runs/{verify_run_id}")
    assert run_detail.status_code == 200
    assert len(run_detail.json()["flywheel_links"]) == 1
    assert run_detail.json()["flywheel_links"][0]["parent_bundle_sha256"] == b3["bundle_sha256"]

    # 2) Fail-closed chain: Shield detects hidden prompt -> Verify MUST be GATED_BLOCKED & claims_allowed=False
    r_blk = client.post(
        "/v1/flywheel/chain",
        json={"asset_sha256": asset_sha, "shield_hidden_prompt_detections": 2},
    )
    assert r_blk.status_code == 200
    blk = r_blk.json()
    assert blk["lineage_verified"] is True
    assert blk["overall_gate_status"] == "GATED_BLOCKED"
    assert blk["steps"][2]["gate_status"] == "GATED_BLOCKED"
    assert blk["steps"][3]["gate_status"] == "GATED_BLOCKED"
    assert blk["steps"][3]["claims_allowed"] is False
    assert all(
        c["claims_allowed"] is False
        for c in blk["steps"][3]["evidence_bundle"]["grounded_claims"]
    )

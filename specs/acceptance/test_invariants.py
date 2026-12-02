"""Executable Acceptance Suite for Sightline Vision OS.

Verifies all 6 Non-Negotiable Visual OS Invariants defined in AGENTS.md
against specs/contracts/ and specs/fixtures/ deterministically offline
with zero GPUs and zero paid API keys.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURES_DIR = REPO_ROOT / "specs" / "fixtures"
CONTRACTS_DIR = REPO_ROOT / "specs" / "contracts"
DOCS_VISION_DIR = REPO_ROOT / "docs" / "vision"

SHA256_RE = re.compile(r"^[a-f0-9]{64}$")
FUNDAMENTAL_LIMITS = {
    "information",
    "waiting_or_movement",
    "feedback_or_delay",
    "sample_support",
    "boundary_constraint",
    "incentive_or_proxy_gap",
}
EXPECTED_PRODUCTS = {"spatial", "studio", "verify", "reflex", "edge"}


def load_all_fixtures() -> list[tuple[str, dict]]:
    paths = sorted(FIXTURES_DIR.glob("*.json"))
    assert len(paths) == 5, f"Expected 5 golden fixtures, found {len(paths)}"
    return [(p.name, json.loads(p.read_text(encoding="utf-8"))) for p in paths]


def compute_bundle_sha256(doc: dict) -> str:
    payload = {k: v for k, v in doc.items() if k != "bundle_sha256"}
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def test_contracts_and_vision_docs_exist():
    """Verify all required specs, contracts, ADRs, and Signal UI Kit docs exist."""
    for rel in [
        "AGENTS.md",
        "CODEX-PROMPT.md",
        "specs/contracts/openapi.yaml",
        "specs/contracts/ws-telemetry.schema.json",
        "specs/contracts/evidence-bundle.schema.json",
        "specs/EXTENSION-GUIDE.md",
        "docs/vision/PLATFORM-NORTH-STAR.md",
        "docs/vision/PRODUCT-PORTFOLIO.md",
        "docs/vision/SYSTEM-DESIGN-BACKEND.md",
        "docs/vision/SYSTEM-DESIGN-FRONTEND.md",
        "docs/vision/SIGNAL-UI-KIT-EXTENSIONS.md",
        "docs/vision/CODEX-HANDOFF-SPEC.md",
        "knowledge/cvpr-2026/TRACEABILITY-MATRIX.md",
    ]:
        assert (REPO_ROOT / rel).is_file(), f"Missing required artifact: {rel}"

    # Verify JSON schemas parse cleanly
    for schema_name in ["ws-telemetry.schema.json", "evidence-bundle.schema.json"]:
        schema = json.loads((CONTRACTS_DIR / schema_name).read_text(encoding="utf-8"))
        assert "$schema" in schema and "required" in schema


def test_all_five_products_covered_by_fixtures():
    fixtures = load_all_fixtures()
    products = {doc["product"] for _, doc in fixtures}
    assert products == EXPECTED_PRODUCTS


def test_invariant_1_zero_unpinned_pixels_and_sha256_integrity():
    """Invariant 1: Every fixture has valid SHA-256 input, params, and exact bundle hash."""
    for name, doc in load_all_fixtures():
        assert SHA256_RE.match(doc["input_sha256"]), f"{name}: invalid input_sha256"
        assert SHA256_RE.match(doc["params_hash"]), f"{name}: invalid params_hash"
        assert SHA256_RE.match(doc["bundle_sha256"]), f"{name}: invalid bundle_sha256"
        expected = compute_bundle_sha256(doc)
        assert doc["bundle_sha256"] == expected, f"{name}: bundle_sha256 tamper/mismatch"
        assert doc["fundamental_limit"] in FUNDAMENTAL_LIMITS
        assert isinstance(doc["c2pa_verified"], bool)


def test_invariant_2_no_coordinate_no_claim():
    """Invariant 2: Verify claims must have valid [x1,y1,x2,y2] AND swap_test_pass=True to be allowed."""
    doc = json.loads((FIXTURES_DIR / "verify_medical_claim_bundle.json").read_text(encoding="utf-8"))
    claims = doc["grounded_claims"]
    assert len(claims) >= 2, "Golden Verify fixture must test both PASS and BLOCKED claims"

    saw_allowed = False
    saw_blocked = False
    for claim in claims:
        x1, y1, x2, y2 = claim["bbox_norm"]
        valid_box = 0.0 <= x1 < x2 <= 1.0 and 0.0 <= y1 < y2 <= 1.0
        assert valid_box, f"Invalid normalized bbox in {claim['claim_id']}"
        if claim["claims_allowed"]:
            assert claim["swap_test_pass"] is True, "Invariant 2 violation: claim allowed without swap_test_pass"
            saw_allowed = True
        else:
            saw_blocked = True

    assert saw_allowed and saw_blocked, "Fixture must demonstrate both verified and blocked claims"


def test_invariant_3_non_compensatory_50hz_reflex_and_safe_hold():
    """Invariant 3: Any System-1 > 20ms, System-2 > 200ms, or kinematic fault MUST trigger SAFE_HOLD."""
    doc = json.loads((FIXTURES_DIR / "reflex_dual_speed_50hz_trace.json").read_text(encoding="utf-8"))
    samples = doc["telemetry_samples"]
    assert len(samples) >= 3

    saw_nominal = False
    saw_safe_hold = False
    for s in samples:
        breached = (
            s["system1_latency_ms"] > 20.0
            or s["system2_latency_ms"] > 200.0
            or not s["kinematic_bounds_ok"]
        )
        if breached:
            assert s["safety_state"] == "SAFE_HOLD", (
                f"Invariant 3 violation at frame {s['frame_seq']}: breach did not trigger SAFE_HOLD"
            )
            assert s["interlock_reason"], "SAFE_HOLD must declare interlock_reason"
            saw_safe_hold = True
        else:
            assert s["safety_state"] == "NOMINAL"
            saw_nominal = True

    assert saw_nominal and saw_safe_hold


def test_invariant_4_spatial_metric_scale_and_reprojection_gate():
    """Invariant 4: Spatial PASS requires reprojection_error_px <= 2.5 and metric_scale_variance_pct <= 5.0."""
    doc = json.loads((FIXTURES_DIR / "spatial_warehouse_splat.json").read_text(encoding="utf-8"))
    m = doc["metrics"]
    if doc["gate_status"] == "PASS":
        assert m["reprojection_error_px"] <= 2.5
        assert m["metric_scale_variance_pct"] <= 5.0
        assert m["viewport_fps"] >= 60.0


def test_invariant_5_edge_bounded_tta_and_quantization_guard():
    """Invariant 5: Edge PASS requires quantization accuracy_delta_pct <= 2.0 and no TTA collapse."""
    doc = json.loads((FIXTURES_DIR / "edge_sar_event_tta_drift.json").read_text(encoding="utf-8"))
    m = doc["metrics"]
    if doc["gate_status"] == "PASS":
        assert m["accuracy_delta_pct"] <= 2.0
        assert m["tta_rollback_triggered"] is False
        assert doc["c2pa_verified"] is True


def test_invariant_6_signal_desk_ui_vision_extension_contract():
    """Invariant 6: Signal UI Kit spec must pin @mehtama1234/signal-desk-ui, cascade layers, and all 6 primitives."""
    spec = (DOCS_VISION_DIR / "SIGNAL-UI-KIT-EXTENSIONS.md").read_text(encoding="utf-8")
    assert "@mehtama1234/signal-desk-ui" in spec
    assert "@layer sd.components" in spec
    for component in [
        "SplatViewport",
        "CoordEvidenceCanvas",
        "ControlGraphStage",
        "ReflexTelemetryHUD",
        "SensorSpectrumViewer",
        "ProvenanceDrawer",
    ]:
        assert component in spec, f"Missing ./vision component contract: {component}"

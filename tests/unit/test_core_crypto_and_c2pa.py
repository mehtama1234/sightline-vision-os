"""Unit tests for Wave 0 canonical SHA-256 Evidence Bundles, Pydantic contracts & C2PA signer."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from packages.core.c2pa import sign_c2pa_manifest, verify_c2pa_manifest
from packages.core.crypto import (
    build_evidence_bundle,
    compute_bundle_sha256,
    compute_params_hash,
    is_valid_sha256,
    scope_evidence_bundle_to_tenant,
    sha256_bytes,
    verify_evidence_bundle,
)
from packages.core.models import ReflexTelemetryFrame

FIXTURES_DIR = Path(__file__).resolve().parents[2] / "specs" / "fixtures"


def test_canonical_bundle_hash_matches_all_golden_fixtures() -> None:
    paths = sorted(FIXTURES_DIR.glob("*.json"))
    assert len(paths) == 5
    for path in paths:
        doc = json.loads(path.read_text(encoding="utf-8"))
        assert compute_bundle_sha256(doc) == doc["bundle_sha256"]
        ok, errors = verify_evidence_bundle(doc)
        assert ok is True, f"{path.name} failed verification: {errors}"
        assert errors == []


def test_build_and_tamper_detect_evidence_bundle() -> None:
    input_sha = sha256_bytes(b"warehouse-frame-001")
    params_sha = compute_params_hash({"view_count": 24, "enable_sam2_segments": True})

    bundle = build_evidence_bundle(
        {
            "run_id": "run-test-001",
            "product": "spatial",
            "input_sha256": input_sha,
            "fundamental_limit": "information",
            "model_id": "vggt-1.0+gsplat-1.4",
            "params_hash": params_sha,
            "c2pa_verified": True,
            "gate_status": "PASS",
            "review_status": "draft_awaiting_meaning_review",
            "claims_allowed": False,
            "cvpr_trace": {
                "pillar": "02-threed-geometry-splatting",
                "subtheme": "feed-forward-3dgs",
                "lab_receipt": "labs/lab02_threed_geometry_splatting.py",
            },
            "metrics": {"reprojection_error_px": 0.94},
        }
    )
    assert is_valid_sha256(bundle.bundle_sha256)
    ok, errors = verify_evidence_bundle(bundle)
    assert ok is True
    assert errors == []

    # Mutate a single field after signing -> tamper MUST be detected
    tampered = bundle.model_dump(mode="json")
    tampered["metrics"]["reprojection_error_px"] = 0.95
    ok_tampered, tamper_errors = verify_evidence_bundle(tampered)
    assert ok_tampered is False
    assert "bundle_sha256_tamper_mismatch" in tamper_errors


def test_tenant_scoped_bundle_identity_preserves_canonical_hashes() -> None:
    template = build_evidence_bundle(
        {
            "run_id": "run-same-parameters",
            "product": "spatial",
            "input_sha256": sha256_bytes(b"shared-input"),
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
    tenant_a = dict(template)
    tenant_b = dict(template)

    scope_evidence_bundle_to_tenant(tenant_a, "tenant-a")
    scope_evidence_bundle_to_tenant(tenant_b, "tenant-b")
    same_tenant_replay = dict(template)
    scope_evidence_bundle_to_tenant(same_tenant_replay, "tenant-a")

    assert tenant_a["run_id"] != tenant_b["run_id"]
    assert tenant_a["bundle_sha256"] != tenant_b["bundle_sha256"]
    assert tenant_a["run_id"] == same_tenant_replay["run_id"]
    assert tenant_a["bundle_sha256"] == same_tenant_replay["bundle_sha256"]
    assert "tenant-a" not in tenant_a["run_id"]
    assert verify_evidence_bundle(tenant_a) == (True, [])
    assert verify_evidence_bundle(tenant_b) == (True, [])

    re_scoped = dict(tenant_a)
    scope_evidence_bundle_to_tenant(re_scoped, "tenant-b")
    assert re_scoped["run_id"] == tenant_b["run_id"]
    assert re_scoped["bundle_sha256"] == tenant_b["bundle_sha256"]


def test_reflex_telemetry_frame_forbids_extra_fields() -> None:
    valid = ReflexTelemetryFrame(
        frame_seq=0,
        timestamp_ms=0.0,
        system1_latency_ms=14.2,
        system2_latency_ms=118.0,
        tracking_error_mm=0.8,
        safety_state="NOMINAL",
        kinematic_bounds_ok=True,
        interlock_reason=None,
    )
    assert valid.safety_state == "NOMINAL"

    with pytest.raises(ValidationError):
        ReflexTelemetryFrame.model_validate(
            {
                **valid.model_dump(),
                "unexpected_field": "should_fail_additionalProperties_false",
            }
        )


def test_c2pa_mock_signer_deterministic_and_detects_tampering() -> None:
    asset_sha = sha256_bytes(b"studio-hero-shot-v1")
    m1 = sign_c2pa_manifest(
        asset_sha256=asset_sha,
        claim_generator="flux-rectified-4step",
        actions=["c2pa.created"],
        metadata={"steps": 4},
    )
    m2 = sign_c2pa_manifest(
        asset_sha256=asset_sha,
        claim_generator="flux-rectified-4step",
        actions=["c2pa.created"],
        metadata={"steps": 4},
    )
    assert m1.signature_hmac_sha256 == m2.signature_hmac_sha256
    assert verify_c2pa_manifest(m1, expected_asset_sha256=asset_sha) is True

    # Tamper metadata
    tampered_meta = m1.model_dump(mode="json")
    tampered_meta["metadata"]["steps"] = 50
    assert verify_c2pa_manifest(tampered_meta, expected_asset_sha256=asset_sha) is False

    # Tamper signature
    tampered_sig = m1.model_dump(mode="json")
    tampered_sig["signature_hmac_sha256"] = "0" * 64
    assert verify_c2pa_manifest(tampered_sig, expected_asset_sha256=asset_sha) is False

    # Mismatched expected asset SHA
    other_sha = sha256_bytes(b"different-asset")
    assert verify_c2pa_manifest(m1, expected_asset_sha256=other_sha) is False

    # Invalid asset SHA on sign raises ValueError
    with pytest.raises(ValueError, match="64-char"):
        sign_c2pa_manifest(asset_sha256="not-a-sha", claim_generator="test")


def test_c2pa_detects_single_char_manifest_id_tamper() -> None:
    asset_sha = sha256_bytes(b"manifest-id-tamper-test")
    manifest = sign_c2pa_manifest(
        asset_sha256=asset_sha,
        claim_generator="flux-rectified-4step",
        actions=["c2pa.created"],
        metadata={"steps": 4},
    )
    assert verify_c2pa_manifest(manifest, expected_asset_sha256=asset_sha) is True

    tampered = manifest.model_dump(mode="json")
    last_char = tampered["manifest_id"][-1]
    flipped = "0" if last_char != "0" else "1"
    tampered["manifest_id"] = tampered["manifest_id"][:-1] + flipped
    assert verify_c2pa_manifest(tampered, expected_asset_sha256=asset_sha) is False


def test_build_evidence_bundle_strips_explicit_none_fields_for_verification() -> None:
    bundle = build_evidence_bundle(
        {
            "run_id": "run-none-strip-001",
            "product": "spatial",
            "input_sha256": sha256_bytes(b"none-strip-input"),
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
            "metrics": None,
            "grounded_claims": None,
        }
    )
    ok, errors = verify_evidence_bundle(bundle)
    assert ok is True
    assert errors == []

"""Unit tests for all 5 vertical product pipelines and pinned CVPR 2026 research trace loader."""

from __future__ import annotations

import pytest

from packages.core.crypto import is_valid_sha256, sha256_bytes, verify_evidence_bundle
from packages.core.models import (
    FUNDAMENTAL_LIMITS,
    AtlasAnalyzeRequest,
    EdgeTtaHeartbeatRequest,
    RunSummary,
    ShieldInspectRequest,
    SpatialReconstructRequest,
    StudioGenerateRequest,
    VerifyQueryRequest,
)
from packages.orchestrator.dag import DeterministicDagOrchestrator
from packages.products.atlas import AtlasPipeline
from packages.products.edge import EdgePipeline
from packages.products.reflex import ReflexController
from packages.products.research_trace import get_research_trace
from packages.products.shield import ShieldPipeline
from packages.products.spatial import SpatialPipeline
from packages.products.studio import StudioPipeline
from packages.products.verify import VerifyPipeline
from packages.workers.gpu_worker import GpuVisionWorker
from packages.workers.mock_worker import MockVisionWorker
from tests.helpers import valid_spatial_contract

FORBIDDEN_CIRCULAR_WORDS = (
    "more robust",
    "more efficient",
    "works better",
    "better performance",
    "higher accuracy",
    "more scalable",
)


@pytest.mark.parametrize("product", ["surface", "contact", "shader", "motion", "twin"])
def test_run_summaries_accept_internal_flywheel_products(product: str) -> None:
    summary = RunSummary(
        run_id="run-stage-01",
        product=product,
        input_sha256="a" * 64,
        model_id="mock-v1",
        params_hash="b" * 64,
        worker_mode="mock",
        gate_status="PASS",
        review_status="draft_awaiting_meaning_review",
        claims_allowed=False,
        bundle_sha256="c" * 64,
        created_at="2026-12-05T00:00:00Z",
    )

    assert summary.product == product


def _make_orchestrator() -> DeterministicDagOrchestrator:
    return DeterministicDagOrchestrator(MockVisionWorker())


def test_spatial_pipeline_pass_and_calibration_required() -> None:
    pipeline = SpatialPipeline(_make_orchestrator())
    asset_sha = sha256_bytes(b"warehouse-24-views")

    ok_res = pipeline.run(
        SpatialReconstructRequest(
            asset_sha256=asset_sha,
            view_count=24,
            enable_sam2_segments=True,
            spatial_contract=valid_spatial_contract(asset_sha),
        )
    )
    assert ok_res["gate_status"] == "PASS"
    assert len(ok_res["segments"]) >= 2
    assert len(ok_res["point_cloud_preview"]) > 0
    assert verify_evidence_bundle(ok_res["evidence_bundle"])[0] is True

    # Sparse 2-view request triggers CALIBRATION_REQUIRED via Invariant 4
    sparse_res = pipeline.run(
        SpatialReconstructRequest(
            asset_sha256=asset_sha,
            view_count=2,
            enable_sam2_segments=False,
            spatial_contract=valid_spatial_contract(asset_sha),
        )
    )
    assert sparse_res["gate_status"] == "CALIBRATION_REQUIRED"
    assert sparse_res["segments"] == []
    assert verify_evidence_bundle(sparse_res["evidence_bundle"])[0] is True


def test_studio_pipeline_4step_vs_50step_and_c2pa() -> None:
    pipeline = StudioPipeline(_make_orchestrator())
    asset_sha = sha256_bytes(b"product-hero-shot")

    fast = pipeline.run(
        StudioGenerateRequest(
            asset_sha256=asset_sha,
            prompt="Minimal studio lighting on matte headphones",
            steps=4,
            attention_mode="attention_surgery_hybrid",
        )
    )
    slow = pipeline.run(
        StudioGenerateRequest(
            asset_sha256=asset_sha,
            prompt="Minimal studio lighting on matte headphones",
            steps=50,
            attention_mode="full_quadratic",
        )
    )
    assert fast["c2pa_verified"] is True
    assert fast["gate_status"] == "PASS"
    assert fast["inference_latency_ms"] < slow["inference_latency_ms"]
    assert fast["step_reduction_x"] == 12.5
    assert fast["video_compute_cut_x"] == 15.47
    assert verify_evidence_bundle(fast["evidence_bundle"])[0] is True


def test_verify_pipeline_enforces_invariant_2() -> None:
    pipeline = VerifyPipeline(_make_orchestrator())
    asset_sha = sha256_bytes(b"q4-financial-chart")

    res = pipeline.run(
        VerifyQueryRequest(asset_sha256=asset_sha, question="What is Q4 operating margin?")
    )
    claims = res["grounded_claims"]
    assert len(claims) >= 2
    assert all(not c["claims_allowed"] for c in claims)
    assert res["evidence_bundle"]["claims_allowed"] is False
    assert res["evidence_bundle"]["review_status"] == "draft_awaiting_meaning_review"
    assert res["metrics"]["grounded_candidates"] >= 1
    assert any((not c["claims_allowed"]) and (not c["swap_test_pass"]) for c in claims)
    assert verify_evidence_bundle(res["evidence_bundle"])[0] is True


@pytest.mark.parametrize("product", ["shield", "atlas"])
def test_gate_pass_never_substitutes_for_human_meaning_review(product: str) -> None:
    if product == "shield":
        result = ShieldPipeline(_make_orchestrator()).run(
            ShieldInspectRequest(asset_sha256=sha256_bytes(b"review-lock-shield"))
        )
    else:
        result = AtlasPipeline(_make_orchestrator()).run(
            AtlasAnalyzeRequest(
                baseline_asset_sha256=sha256_bytes(b"review-lock-atlas-baseline"),
                target_asset_sha256=sha256_bytes(b"review-lock-atlas-target"),
            )
        )
    bundle = result["evidence_bundle"]
    assert bundle["gate_status"] == "PASS"
    assert bundle["review_status"] == "draft_awaiting_meaning_review"
    assert bundle["claims_allowed"] is False
    assert verify_evidence_bundle(bundle)[0] is True


def test_reflex_controller_50hz_and_fault_interlocks() -> None:
    controller = ReflexController(_make_orchestrator())

    f0 = controller.next_frame()
    assert f0.frame_seq == 0
    assert f0.safety_state == "NOMINAL"
    assert f0.interlock_reason is None

    controller.inject_fault("system2_latency")
    f1 = controller.next_frame()
    assert f1.safety_state == "SAFE_HOLD"
    assert f1.system2_latency_ms > 200.0
    assert f1.interlock_reason is not None

    controller.reset()
    f2 = controller.next_frame()
    assert f2.safety_state == "NOMINAL"
    assert f2.interlock_reason is None

    bundle = controller.build_session_evidence_bundle()
    assert bundle["gate_status"] == "SAFE_HOLD"
    assert bundle["metrics"]["target_loop_hz"] == 50.0
    assert bundle["metrics"]["telemetry_timing"] == "deterministic_model_steps"
    assert "loop_hz" not in bundle["metrics"]
    assert verify_evidence_bundle(bundle)[0] is True


def test_reflex_rejects_gpu_orchestrator() -> None:
    with pytest.raises(ValueError, match="requires a local CPU or deterministic mock"):
        ReflexController(DeterministicDagOrchestrator(GpuVisionWorker()))


def test_edge_pipeline_pass_and_rollback_block() -> None:
    pipeline = EdgePipeline(_make_orchestrator())

    ok = pipeline.run(
        EdgeTtaHeartbeatRequest(
            device_id="jetson-orin-01",
            modality="sar_backscatter",
            tta_drift_score=0.34,
            quantization_precision="INT4",
            accuracy_delta_pct=1.1,
        )
    )
    assert ok["gate_status"] == "PASS"
    assert ok["deployable"] is True
    assert ok["tta_rollback_triggered"] is False
    assert verify_evidence_bundle(ok["evidence_bundle"])[0] is True

    # Accuracy drop > 2.0% -> GATED_BLOCKED
    acc_block = pipeline.run(
        EdgeTtaHeartbeatRequest(
            device_id="jetson-orin-01",
            modality="event_camera",
            tta_drift_score=0.25,
            quantization_precision="FP4",
            accuracy_delta_pct=3.4,
        )
    )
    assert acc_block["gate_status"] == "GATED_BLOCKED"
    assert acc_block["deployable"] is False

    # High TTA drift -> automatic rollback + GATED_BLOCKED
    drift_block = pipeline.run(
        EdgeTtaHeartbeatRequest(
            device_id="jetson-orin-01",
            modality="pathology_wsi",
            tta_drift_score=0.91,
            quantization_precision="INT4",
            accuracy_delta_pct=0.8,
        )
    )
    assert drift_block["tta_rollback_triggered"] is True
    assert drift_block["gate_status"] == "GATED_BLOCKED"


def test_research_trace_all_five_products_and_why_ladder_contract() -> None:
    for product in ("spatial", "studio", "verify", "reflex", "edge"):
        trace = get_research_trace(product)
        assert trace.product == product
        assert is_valid_sha256(trace.source_sha256)
        assert trace.fundamental_limit in FUNDAMENTAL_LIMITS
        assert trace.why_ladder.fundamental_limit == trace.fundamental_limit
        assert trace.review_status == "draft_awaiting_meaning_review"
        assert trace.claims_allowed is False
        # Verify all 5 rungs non-empty and zero circular result-words in why_it_helps
        wl = trace.why_ladder
        assert len(wl.what_changed) > 20
        assert len(wl.why_it_helps) > 20
        assert len(wl.why_that_matters) > 20
        assert len(wl.simple_picture) > 20
        assert len(wl.disproof_test) > 20
        lowered = wl.why_it_helps.lower()
        for banned in FORBIDDEN_CIRCULAR_WORDS:
            assert banned not in lowered, (
                f"{product} why_it_helps contains banned phrase {banned!r}"
            )

    with pytest.raises(KeyError):
        get_research_trace("nonexistent")

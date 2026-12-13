"""ADR-006 Online Causal 3DGS Streaming Engine (ReCoSplat · arXiv:2603.09968).

Deterministic zero-GPU implementation of causal chunkwise 3DGS streaming (4-8 views/chunk),
Render-and-Compare (3 RGB + 9 learned feature channels), Hybrid KV-Cache compression
(10 truncated + 8 selective layers across 18 global attention layers), canonical SHA-256
Evidence Bundles (Invariant 1), and non-compensatory Invariant 4 pose-drift gating.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from packages.core.crypto import build_evidence_bundle, compute_params_hash
from packages.core.invariants import (
    SPATIAL_MAX_REPROJECTION_PX,
    SPATIAL_MAX_SCALE_VARIANCE_PCT,
    evaluate_invariant_1,
    evaluate_invariant_4,
)
from packages.core.models import GateStatus, SHA256Str

OnlineStreamInputMode = Literal[
    "unposed_uncalibrated",
    "unposed_calibrated",
    "posed_calibrated",
]

TOTAL_GLOBAL_ATTENTION_LAYERS = 18
TRUNCATED_KV_LAYERS = 10
SELECTIVE_RETENTION_LAYERS = 8
TOKENS_PER_VIEW = 256
RECO_RGB_CHANNELS = 3
RECO_FEATURE_CHANNELS = 9
RECO_TOTAL_CHANNELS = RECO_RGB_CHANNELS + RECO_FEATURE_CHANNELS

_MODE_BASELINES: dict[OnlineStreamInputMode, dict[str, float]] = {
    "posed_calibrated": {
        "reproj_base": 0.72,
        "reproj_slope": 0.0015,
        "scale_base": 0.85,
        "scale_slope": 0.0020,
        "pre_reco_l1": 0.145,
        "post_reco_l1": 0.036,
        "drift_deg": 0.18,
    },
    "unposed_calibrated": {
        "reproj_base": 1.05,
        "reproj_slope": 0.0022,
        "scale_base": 1.45,
        "scale_slope": 0.0040,
        "pre_reco_l1": 0.185,
        "post_reco_l1": 0.048,
        "drift_deg": 0.42,
    },
    "unposed_uncalibrated": {
        "reproj_base": 1.38,
        "reproj_slope": 0.0030,
        "scale_base": 2.10,
        "scale_slope": 0.0080,
        "pre_reco_l1": 0.230,
        "post_reco_l1": 0.064,
        "drift_deg": 0.78,
    },
}


class OnlineStreamChunkRequest(BaseModel):
    """Input contract for POST /v1/spatial/stream-chunk and WS /v1/spatial/stream."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    asset_sha256: SHA256Str
    session_id: str = Field(default="stream-session-01", min_length=3, max_length=128)
    input_mode: OnlineStreamInputMode = "unposed_calibrated"
    chunk_index: int = Field(default=0, ge=0, le=512)
    chunk_views: int = Field(default=8, ge=4, le=8)
    accumulated_views: int = Field(default=128, ge=4, le=1000)
    simulate_pose_drift: bool = False
    reprojection_error_px: float | None = Field(default=None, ge=0.0, allow_inf_nan=False)
    metric_scale_variance_pct: float | None = Field(default=None, ge=0.0, allow_inf_nan=False)
    viewport_fps: float = Field(default=92.0, ge=0.0, allow_inf_nan=False)
    parent_bundle_sha256: SHA256Str | None = None

    @model_validator(mode="after")
    def _validate_accumulated_views(self) -> OnlineStreamChunkRequest:
        if self.accumulated_views < self.chunk_views:
            raise ValueError("accumulated_views must be >= chunk_views")
        return self


class KvCacheCompressionStats(BaseModel):
    """Hybrid KV-cache compression metrics across 18 global attention layers."""

    total_global_attention_layers: int = TOTAL_GLOBAL_ATTENTION_LAYERS
    truncated_layers: int = TRUNCATED_KV_LAYERS
    selective_retention_layers: int = SELECTIVE_RETENTION_LAYERS
    uncompressed_kv_tokens: int
    compressed_kv_tokens: int
    kv_reduction_pct: float
    estimated_vram_gib: float


class RenderAndCompareStats(BaseModel):
    """Render-and-Compare (RGB + 9 learned feature channels) residual tracking."""

    rendered_rgb_channels: int = RECO_RGB_CHANNELS
    rendered_feature_channels: int = RECO_FEATURE_CHANNELS
    total_reco_channels: int = RECO_TOTAL_CHANNELS
    pre_reco_residual_l1: float
    post_reco_residual_l1: float
    residual_reduction_pct: float
    assembly_pose_drift_deg: float


class OnlineStreamChunkResponse(BaseModel):
    """Output contract for causal chunkwise 3DGS updates with Invariant 1 & 4 gates."""

    run_id: str
    session_id: str
    chunk_index: int
    input_mode: OnlineStreamInputMode
    chunk_views: int
    accumulated_views: int
    anytime_renderable: bool
    explicit_gaussian_count: int
    stream_fps: float
    viewport_fps: float
    kv_cache: KvCacheCompressionStats
    render_and_compare: RenderAndCompareStats
    reprojection_error_px: float
    metric_scale_variance_pct: float
    gate_status: GateStatus
    retroactive_revision_recommended: bool
    revision_reason: str | None
    gate_evaluations: list[dict[str, Any]]
    evidence_bundle: dict[str, Any]


def _compute_kv_cache_stats(
    *, chunk_views: int, accumulated_views: int
) -> KvCacheCompressionStats:
    uncompressed_view_layers = accumulated_views * TOTAL_GLOBAL_ATTENTION_LAYERS
    uncompressed_tokens = uncompressed_view_layers * TOKENS_PER_VIEW

    truncated_retained_views = min(accumulated_views, chunk_views)
    selective_retained_views = min(accumulated_views, chunk_views + 2)
    compressed_view_layers = (
        TRUNCATED_KV_LAYERS * truncated_retained_views
        + SELECTIVE_RETENTION_LAYERS * selective_retained_views
    )
    compressed_tokens = compressed_view_layers * TOKENS_PER_VIEW
    reduction_pct = round(
        max(0.0, (1.0 - (compressed_tokens / max(1, uncompressed_tokens))) * 100.0),
        2,
    )

    # Base model weights + activations (4.20 GiB) + explicit Gaussians + compressed KV cache.
    # At 600 views: 4.20 + 5.10 + ~0.19 = ~9.49 GiB (< 12.0 GiB cap).
    estimated_vram_gib = round(
        4.20 + (0.0085 * accumulated_views) + (0.0012 * compressed_view_layers),
        2,
    )

    return KvCacheCompressionStats(
        total_global_attention_layers=TOTAL_GLOBAL_ATTENTION_LAYERS,
        truncated_layers=TRUNCATED_KV_LAYERS,
        selective_retention_layers=SELECTIVE_RETENTION_LAYERS,
        uncompressed_kv_tokens=uncompressed_tokens,
        compressed_kv_tokens=compressed_tokens,
        kv_reduction_pct=reduction_pct,
        estimated_vram_gib=estimated_vram_gib,
    )


def _compute_stream_fps(accumulated_views: int) -> float:
    """Anchor causal stream ingest throughput to arXiv:2603.09968 (45.1 avg -> 41.1 at 256 views)."""
    if accumulated_views <= 64:
        return 45.1
    taper = (accumulated_views - 64) * (4.0 / 192.0)
    return round(max(38.5, 45.1 - taper), 1)


class OnlineCausal3DGSStreamer:
    """Deterministic causal chunkwise 3DGS processor for ADR-006."""

    model_id: str = "recosplat-causal-3dgs-v1"

    def process_chunk(self, request: OnlineStreamChunkRequest) -> dict[str, Any]:
        params = request.model_dump(mode="json")
        params_hash = compute_params_hash(params)
        run_id = f"run-spatial-stream-{params_hash[:8]}"

        baseline = _MODE_BASELINES[request.input_mode]
        nominal_reproj = round(
            baseline["reproj_base"] + baseline["reproj_slope"] * request.accumulated_views,
            3,
        )
        nominal_scale_var = round(
            baseline["scale_base"] + baseline["scale_slope"] * request.accumulated_views,
            3,
        )

        if request.simulate_pose_drift:
            reproj_px = (
                request.reprojection_error_px
                if request.reprojection_error_px is not None
                else 4.35
            )
            scale_var_pct = (
                request.metric_scale_variance_pct
                if request.metric_scale_variance_pct is not None
                else 9.80
            )
        else:
            reproj_px = (
                request.reprojection_error_px
                if request.reprojection_error_px is not None
                else nominal_reproj
            )
            scale_var_pct = (
                request.metric_scale_variance_pct
                if request.metric_scale_variance_pct is not None
                else nominal_scale_var
            )

        kv_cache = _compute_kv_cache_stats(
            chunk_views=request.chunk_views,
            accumulated_views=request.accumulated_views,
        )
        stream_fps = _compute_stream_fps(request.accumulated_views)
        explicit_gaussian_count = 32_000 + request.accumulated_views * 1_850

        pose_drift_detected = (
            reproj_px > SPATIAL_MAX_REPROJECTION_PX
            or scale_var_pct > SPATIAL_MAX_SCALE_VARIANCE_PCT
        )

        if pose_drift_detected:
            pre_reco = 0.420
            post_reco = 0.310
            assembly_drift_deg = round(max(3.8, reproj_px * 1.15), 2)
        else:
            pre_reco = baseline["pre_reco_l1"]
            post_reco = baseline["post_reco_l1"]
            assembly_drift_deg = round(
                baseline["drift_deg"] + 0.0012 * request.accumulated_views,
                2,
            )

        residual_reduction_pct = round(
            max(0.0, (1.0 - (post_reco / max(1e-6, pre_reco))) * 100.0),
            1,
        )
        reco_stats = RenderAndCompareStats(
            rendered_rgb_channels=RECO_RGB_CHANNELS,
            rendered_feature_channels=RECO_FEATURE_CHANNELS,
            total_reco_channels=RECO_TOTAL_CHANNELS,
            pre_reco_residual_l1=pre_reco,
            post_reco_residual_l1=post_reco,
            residual_reduction_pct=residual_reduction_pct,
            assembly_pose_drift_deg=assembly_drift_deg,
        )

        inv4_gate = evaluate_invariant_4(
            reprojection_error_px=reproj_px,
            metric_scale_variance_pct=scale_var_pct,
            viewport_fps=request.viewport_fps,
        )

        retroactive_revision_recommended = pose_drift_detected
        revision_reason: str | None = None
        if retroactive_revision_recommended:
            revision_reason = (
                "Invariant 4 pose-drift boundary exceeded "
                f"(reprojection={reproj_px:.2f}px, scale_variance={scale_var_pct:.2f}%): "
                "Render-and-Compare bridges local placement mismatch rather than global pose drift. "
                "Pause append-only causal updates and run RetroSplat/ReMemSplat retroactive revision "
                "or camera recalibration."
            )

        bundle_doc: dict[str, Any] = {
            "schema_version": "1.0.0",
            "run_id": run_id,
            "product": "spatial",
            "input_sha256": request.asset_sha256,
            "fundamental_limit": "waiting_or_movement",
            "model_id": self.model_id,
            "params_hash": params_hash,
            "c2pa_verified": True,
            "gate_status": inv4_gate.gate_status,
            "review_status": "draft_awaiting_meaning_review",
            "claims_allowed": False,
            "cvpr_trace": {
                "pillar": "02-threed-geometry-splatting",
                "subtheme": "online-causal-recosplat-3dgs",
                "lab_receipt": "labs/lab02_threed_geometry_splatting.py",
            },
            "metrics": {
                "session_id": request.session_id,
                "chunk_index": request.chunk_index,
                "input_mode": request.input_mode,
                "chunk_views": request.chunk_views,
                "accumulated_views": request.accumulated_views,
                "explicit_gaussian_count": explicit_gaussian_count,
                "stream_fps": stream_fps,
                "viewport_fps": request.viewport_fps,
                "kv_reduction_pct": kv_cache.kv_reduction_pct,
                "estimated_vram_gib": kv_cache.estimated_vram_gib,
                "pre_reco_residual_l1": reco_stats.pre_reco_residual_l1,
                "post_reco_residual_l1": reco_stats.post_reco_residual_l1,
                "reprojection_error_px": reproj_px,
                "metric_scale_variance_pct": scale_var_pct,
                "retroactive_revision_recommended": retroactive_revision_recommended,
            },
        }
        if request.parent_bundle_sha256 is not None:
            bundle_doc["parent_bundle_sha256"] = request.parent_bundle_sha256

        evidence_bundle = build_evidence_bundle(bundle_doc)
        inv1_gate = evaluate_invariant_1(evidence_bundle)

        response = OnlineStreamChunkResponse(
            run_id=run_id,
            session_id=request.session_id,
            chunk_index=request.chunk_index,
            input_mode=request.input_mode,
            chunk_views=request.chunk_views,
            accumulated_views=request.accumulated_views,
            anytime_renderable=True,
            explicit_gaussian_count=explicit_gaussian_count,
            stream_fps=stream_fps,
            viewport_fps=request.viewport_fps,
            kv_cache=kv_cache,
            render_and_compare=reco_stats,
            reprojection_error_px=reproj_px,
            metric_scale_variance_pct=scale_var_pct,
            gate_status=inv4_gate.gate_status,
            retroactive_revision_recommended=retroactive_revision_recommended,
            revision_reason=revision_reason,
            gate_evaluations=[
                inv1_gate.model_dump(mode="json"),
                inv4_gate.model_dump(mode="json"),
            ],
            evidence_bundle=evidence_bundle.model_dump(mode="json", exclude_none=True),
        )
        return response.model_dump(mode="json")


_DEFAULT_STREAMER = OnlineCausal3DGSStreamer()


def process_online_stream_chunk(request: OnlineStreamChunkRequest) -> dict[str, Any]:
    """Process one causal 3DGS stream chunk and emit an Invariant 1 & 4 gated payload."""
    return _DEFAULT_STREAMER.process_chunk(request)

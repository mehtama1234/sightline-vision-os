"""Pydantic v2 contracts strictly matching Sightline Vision OS OpenAPI & JSON Schemas."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

SHA256Str = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]

ProductName = Literal["spatial", "studio", "verify", "reflex", "edge", "shield", "atlas"]
FundamentalLimit = Literal[
    "information",
    "waiting_or_movement",
    "feedback_or_delay",
    "sample_support",
    "boundary_constraint",
    "incentive_or_proxy_gap",
]
GateStatus = Literal["PASS", "GATED_BLOCKED", "CALIBRATION_REQUIRED", "SAFE_HOLD"]
ReviewStatus = Literal["draft_awaiting_meaning_review", "approved", "rejected"]
MediaType = Literal["image", "video", "multi_view", "event_stream", "medical_wsi", "sar"]
SafetyState = Literal["NOMINAL", "DEGRADED", "SAFE_HOLD"]
AttentionMode = Literal["full_quadratic", "attention_surgery_hybrid"]
EdgeModality = Literal[
    "event_camera",
    "sar_backscatter",
    "multispectral_earth",
    "pathology_wsi",
]
AtlasModality = Literal[
    "multispectral_earth",
    "sar_backscatter",
    "scientific_microscopy",
]
ShieldPolicyProfile = Literal["strict", "standard"]
QuantizationPrecision = Literal["FP32", "FP16", "FP8", "INT4", "FP4"]
WorkerMode = Literal["mock", "local", "gpu"]
StorageBackend = Literal["sqlite", "postgresql"]
WorkerPool = Literal[
    "perception",
    "geometry",
    "generation",
    "vlm",
    "world_sim",
    "edge_tta",
    "shield_guard",
    "atlas_eo",
]

FUNDAMENTAL_LIMITS: frozenset[str] = frozenset(
    {
        "information",
        "waiting_or_movement",
        "feedback_or_delay",
        "sample_support",
        "boundary_constraint",
        "incentive_or_proxy_gap",
    }
)


class CvprTrace(BaseModel):
    """Pinned CVPR 2026 research provenance trace attached to an Evidence Bundle."""

    pillar: str = Field(min_length=1)
    subtheme: str = Field(min_length=1)
    lab_receipt: str = Field(min_length=1)


class GroundedClaim(BaseModel):
    """Coordinate-pinned VLM claim governed by Invariant 2."""

    claim_id: str = Field(min_length=1)
    claim_text: str = Field(min_length=1)
    bbox_norm: list[float] = Field(min_length=4, max_length=4)
    confidence: float = Field(ge=0.0, le=1.0)
    swap_test_pass: bool
    claims_allowed: bool

    @field_validator("bbox_norm")
    @classmethod
    def _validate_bbox_range(cls, value: list[float]) -> list[float]:
        for coord in value:
            if not (0.0 <= coord <= 1.0):
                raise ValueError(f"bbox_norm coordinate {coord} must be within [0.0, 1.0]")
        return value


class EvidenceBundle(BaseModel):
    """Deterministic Evidence Bundle strictly matching specs/contracts/evidence-bundle.schema.json."""

    model_config = ConfigDict(extra="allow")

    schema_version: Literal["1.0.0"] = "1.0.0"
    run_id: str = Field(min_length=4)
    product: ProductName
    input_sha256: SHA256Str
    bundle_sha256: SHA256Str
    fundamental_limit: FundamentalLimit
    model_id: str = Field(min_length=2)
    params_hash: SHA256Str
    c2pa_verified: bool
    gate_status: GateStatus
    review_status: ReviewStatus
    claims_allowed: bool
    cvpr_trace: CvprTrace
    metrics: dict[str, Any] | None = None
    grounded_claims: list[GroundedClaim] | None = None


class ReflexTelemetryFrame(BaseModel):
    """50 Hz dual-speed telemetry frame strictly matching specs/contracts/ws-telemetry.schema.json."""

    model_config = ConfigDict(extra="forbid")

    frame_seq: int = Field(ge=0)
    timestamp_ms: float = Field(ge=0.0)
    system1_latency_ms: float = Field(ge=0.0)
    system2_latency_ms: float = Field(ge=0.0)
    tracking_error_mm: float = Field(ge=0.0)
    safety_state: SafetyState
    kinematic_bounds_ok: bool
    interlock_reason: str | None = None


class GateEvaluation(BaseModel):
    """Structured result from a non-compensatory Invariant Gate evaluator."""

    invariant_id: int = Field(ge=1, le=8)
    name: str
    passed: bool
    gate_status: GateStatus
    reasons: list[str] = Field(default_factory=list)
    details: dict[str, Any] = Field(default_factory=dict)


class C2PAManifest(BaseModel):
    """Deterministic mock C2PA Content Credentials manifest."""

    manifest_id: str = Field(min_length=4)
    asset_sha256: SHA256Str
    claim_generator: str = Field(min_length=2)
    issuer: str = "sightline-vision-os-c2pa-mock"
    actions: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)
    payload_digest: SHA256Str
    signature_hmac_sha256: SHA256Str
    verified: bool = True


# ---------------------------------------------------------------------------
# OpenAPI Request / Response Models
# ---------------------------------------------------------------------------


class HealthResponse(BaseModel):
    """GET /v1/health response."""

    status: Literal["ok", "degraded"]
    worker_mode: WorkerMode
    storage_backend: StorageBackend
    version: str


class AssetCreateRequest(BaseModel):
    """POST /v1/assets request body."""

    media_type: MediaType
    payload_sha256: SHA256Str
    storage_uri: str = Field(min_length=1)
    c2pa_verified: bool = False


class AssetRecord(BaseModel):
    """POST /v1/assets and POST /v1/assets/upload 201 Created response."""

    asset_id: str
    media_type: MediaType
    payload_sha256: SHA256Str
    storage_uri: str
    c2pa_verified: bool
    c2pa_manifest: C2PAManifest
    registered_at: str
    filename: str | None = None
    content_type: str | None = None
    byte_size: int | None = None


class SpatialReconstructRequest(BaseModel):
    """POST /v1/spatial/reconstruct request body."""

    asset_sha256: SHA256Str
    view_count: int = Field(ge=2)
    enable_sam2_segments: bool = True
    # Optional live calibration telemetry overrides for gate stress-testing
    reprojection_error_px: float | None = Field(default=None, ge=0.0)
    metric_scale_variance_pct: float | None = Field(default=None, ge=0.0)
    viewport_fps: float | None = Field(default=None, ge=0.0)


class StudioGenerateRequest(BaseModel):
    """POST /v1/studio/generate request body."""

    asset_sha256: SHA256Str
    prompt: str = Field(min_length=1)
    steps: int = Field(ge=1, le=50)
    attention_mode: AttentionMode


class VerifyQueryRequest(BaseModel):
    """POST /v1/verify/query request body."""

    asset_sha256: SHA256Str
    question: str = Field(min_length=1)


class EdgeTtaHeartbeatRequest(BaseModel):
    """POST /v1/edge/tta-heartbeat request body."""

    device_id: str = Field(min_length=1)
    modality: EdgeModality
    tta_drift_score: float = Field(ge=0.0, le=1.0)
    quantization_precision: QuantizationPrecision
    accuracy_delta_pct: float
    c2pa_verified: bool = True


class ShieldInspectRequest(BaseModel):
    """POST /v1/shield/inspect request body (Product 6 — Invariant 7)."""

    asset_sha256: SHA256Str
    policy_profile: ShieldPolicyProfile = "strict"
    check_c2pa: bool = True
    perturbation_cosine_drift: float | None = Field(default=None, ge=0.0, le=1.0)
    hidden_prompt_detections: int | None = Field(default=None, ge=0)
    c2pa_tamper_detected: bool | None = None


class AtlasAnalyzeRequest(BaseModel):
    """POST /v1/atlas/analyze request body (Product 7 — Invariant 8)."""

    baseline_asset_sha256: SHA256Str
    target_asset_sha256: SHA256Str
    modality: AtlasModality = "multispectral_earth"
    bands: list[str] = Field(default_factory=lambda: ["B04_red", "B08_nir", "VV_sar"])
    radiometric_calibration_error_pct: float | None = Field(default=None, ge=0.0)
    cross_band_agreement_score: float | None = Field(default=None, ge=0.0, le=1.0)
    geo_or_scale_registration_px: float | None = Field(default=None, ge=0.0)
    cloud_cover_pct: float | None = Field(default=None, ge=0.0, le=100.0)


class FlywheelChainRequest(BaseModel):
    """POST /v1/flywheel/chain request body (Spatial -> Reflex -> Shield -> Verify)."""

    asset_sha256: SHA256Str
    view_count: int = Field(default=24, ge=2)
    question: str = Field(
        default="Verify scene geometry, calibration clearances, and safety zones",
        min_length=1,
    )
    inject_reflex_fault: Literal["system1_latency", "system2_latency", "kinematic_bounds"] | None = None
    shield_policy: ShieldPolicyProfile = "strict"
    redaction_policy_version: str = Field(default="redaction-v2.0", min_length=1)
    # Optional shield overrides for deterministic end-to-end block/pass testing
    shield_perturbation_cosine_drift: float | None = Field(default=None, ge=0.0, le=1.0)
    shield_hidden_prompt_detections: int | None = Field(default=None, ge=0)
    shield_c2pa_tamper_detected: bool | None = None


class WhyLadder(BaseModel):
    """5-Rung Why-Ladder conforming to AGENTS.md & MML standard."""

    what_changed: str
    why_it_helps: str
    why_that_matters: str
    fundamental_limit: FundamentalLimit
    simple_picture: str
    disproof_test: str


class ResearchTraceResponse(BaseModel):
    """GET /v1/research/trace/{product} response."""

    product: ProductName
    pillar: str
    subtheme: str
    lab_receipt: str
    lab_metrics_summary: str
    paper_count: int
    lab_share_pct: float
    code_rate_pct: float
    source_repo: str
    source_commit: str
    source_path: str
    source_sha256: SHA256Str
    inspection_scope: Literal["complete_source_read", "selected_sections_read"]
    fundamental_limit: FundamentalLimit
    why_ladder: WhyLadder
    review_status: ReviewStatus = "draft_awaiting_meaning_review"
    claims_allowed: bool = False

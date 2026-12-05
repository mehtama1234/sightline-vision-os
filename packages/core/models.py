"""Pydantic v2 contracts strictly matching Sightline Vision OS OpenAPI & JSON Schemas."""

from __future__ import annotations

import hashlib
import math
import struct
from datetime import UTC, datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

SHA256Str = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]

ProductName = Literal["spatial", "studio", "verify", "reflex", "edge", "shield", "atlas"]
RunProductName = Literal[
    "spatial", "studio", "verify", "reflex", "edge", "shield", "atlas",
    "surface", "contact", "shader", "motion", "twin",
]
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
MediaType = Literal[
    "image",
    "video",
    "multi_view",
    "event_stream",
    "medical_wsi",
    "sar",
    "calibration",
]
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


class SiggraphTrace(BaseModel):
    """Pinned SIGGRAPH provenance trace emitted by Lumen graphics stages."""

    pillar: str = Field(min_length=1)
    subtheme: str = Field(min_length=1)
    lab_receipt: str = Field(min_length=1)
    source_sha256: SHA256Str


class GroundedClaim(BaseModel):
    """Coordinate-pinned VLM claim governed by Invariant 2."""

    model_config = ConfigDict(extra="forbid")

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
    product: RunProductName
    input_sha256: SHA256Str
    bundle_sha256: SHA256Str
    fundamental_limit: FundamentalLimit
    model_id: str = Field(min_length=2)
    params_hash: SHA256Str
    c2pa_verified: bool
    gate_status: GateStatus
    review_status: ReviewStatus
    claims_allowed: bool
    cvpr_trace: CvprTrace | None = None
    siggraph_trace: SiggraphTrace | None = None
    metrics: dict[str, Any] | None = None
    grounded_claims: list[GroundedClaim] | None = None

    @model_validator(mode="after")
    def _require_exactly_one_provenance_trace(self) -> EvidenceBundle:
        if (self.cvpr_trace is None) == (self.siggraph_trace is None):
            raise ValueError("EvidenceBundle requires exactly one CVPR or SIGGRAPH trace.")
        return self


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
    meaning_review_available: bool = False


class MeaningReviewRequest(BaseModel):
    """Human decision about one grounded claim; reviewer identity comes from auth configuration."""

    model_config = ConfigDict(extra="forbid")

    bundle_sha256: SHA256Str
    claim_id: str = Field(min_length=1, max_length=128)
    decision: Literal["approve", "revise", "reject"]
    rationale: str = Field(min_length=1, max_length=4000)

    @field_validator("rationale")
    @classmethod
    def _rationale_must_contain_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("rationale must contain non-whitespace text")
        return value


class MeaningReviewReceipt(BaseModel):
    """Append-only receipt binding a human decision to one immutable Verify bundle."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["meaning-review-v1"]
    review_id: str = Field(min_length=1)
    run_id: str = Field(min_length=1)
    claim_id: str = Field(min_length=1, max_length=128)
    parent_bundle_sha256: SHA256Str
    reviewer_id: str = Field(min_length=1, max_length=128)
    decision: Literal["approve", "revise", "reject"]
    review_status: ReviewStatus
    claims_allowed: bool
    rationale: str = Field(min_length=1, max_length=4000)
    idempotency_key: str = Field(min_length=12, max_length=128)
    created_at: str = Field(json_schema_extra={"format": "date-time"})
    receipt_sha256: SHA256Str

    @field_validator("created_at")
    @classmethod
    def _validate_timestamp_without_normalizing(cls, value: str) -> str:
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("created_at must be an ISO 8601 timestamp") from exc
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError("created_at must include a timezone offset")
        return value


class MeaningReviewResponse(BaseModel):
    """Typed Meaning Review result, including whether an idempotent receipt was replayed."""

    model_config = ConfigDict(extra="forbid")

    review_receipt: MeaningReviewReceipt
    idempotent_replay: bool


class LearningConsentGrantRequest(BaseModel):
    """Tenant data-controller request to grant one claim-specific learning use."""

    model_config = ConfigDict(extra="forbid")

    consent_id: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
    bundle_sha256: SHA256Str
    claim_id: str = Field(min_length=1, max_length=128)
    use_scope: Literal["training", "calibration"]
    purpose: str = Field(min_length=8, max_length=512)
    policy_revision: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")

    @field_validator("purpose")
    @classmethod
    def _purpose_must_contain_text(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 8:
            raise ValueError("purpose must contain at least eight non-whitespace characters")
        return value


class LearningDataHandlingPolicyDeclaration(BaseModel):
    """Tenant-controller policy fields that the API will bind to verified identity."""

    model_config = ConfigDict(extra="forbid")

    legal_basis_reference: str = Field(min_length=1, max_length=256)
    allowed_use_scopes: list[Literal["training", "calibration"]] = Field(
        min_length=1, max_length=2
    )
    source_categories: list[
        Literal[
            "source_image",
            "source_video",
            "multi_view_capture",
            "event_stream",
            "medical_wsi",
            "sar_capture",
            "calibration_evidence",
            "derived_geometry",
            "simulation_result",
            "grounded_claim",
        ]
    ] = Field(min_length=1, max_length=10)
    retention_anchor: Literal["asset_registered_at"]
    retention_days: int = Field(strict=True, ge=1, le=36500)
    expiry_action: Literal["block_future_learning_use"]
    redaction_profile_sha256: SHA256Str
    differential_privacy_profile_sha256: SHA256Str

    @field_validator("allowed_use_scopes", "source_categories")
    @classmethod
    def _list_values_must_be_unique(cls, value: list[str]) -> list[str]:
        if len(set(value)) != len(value):
            raise ValueError("policy list values must not contain duplicates")
        return value


class LearningConsentGrantV2Request(BaseModel):
    """Policy-bound grant request for the additive v2 consent contract."""

    model_config = ConfigDict(extra="forbid")

    consent_id: str = Field(
        min_length=1,
        max_length=128,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$",
    )
    bundle_sha256: SHA256Str
    claim_id: str = Field(min_length=1, max_length=128)
    use_scope: Literal["training", "calibration"]
    purpose: str = Field(min_length=8, max_length=512)
    policy_revision: str = Field(
        min_length=1,
        max_length=128,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$",
    )
    data_handling_policy: LearningDataHandlingPolicyDeclaration

    @field_validator("purpose")
    @classmethod
    def _purpose_must_contain_text(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 8:
            raise ValueError("purpose must contain at least eight non-whitespace characters")
        return value

    @model_validator(mode="after")
    def _scope_must_be_allowed(self) -> LearningConsentGrantV2Request:
        if self.use_scope not in self.data_handling_policy.allowed_use_scopes:
            raise ValueError("data handling policy does not allow this consent use_scope")
        return self


class LearningDatasetAdmissionRequest(BaseModel):
    """Admit one active consent into a new immutable dataset revision."""

    model_config = ConfigDict(extra="forbid")

    consent_id: str = Field(
        min_length=1,
        max_length=128,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$",
    )


class LearningEvaluationGateResult(BaseModel):
    """One immutable hard-gate result in a learning evaluation receipt."""

    model_config = ConfigDict(extra="forbid")

    invariant_id: int = Field(ge=1, le=8)
    passed: bool
    gate_status: Literal["PASS", "GATED_BLOCKED", "CALIBRATION_REQUIRED", "SAFE_HOLD"]
    metric_digest: SHA256Str


class LearningEvaluationSubmission(BaseModel):
    """Evaluation receipt fields supplied by an authorized evaluation runner."""

    model_config = ConfigDict(extra="forbid")

    evaluation_id: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
    dataset_id: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
    dataset_revision_sha256: SHA256Str
    candidate_model_sha256: SHA256Str
    baseline_model_sha256: SHA256Str
    suite_revision: str = Field(min_length=1, max_length=128)
    runner_image_sha256: SHA256Str
    gate_results: list[LearningEvaluationGateResult] = Field(min_length=8, max_length=8)
    decision: Literal["PASS", "FAIL"]
    created_at: str = Field(json_schema_extra={"format": "date-time"})


class LearningEvaluationRunnerAttestation(BaseModel):
    """Ed25519 identity and signature of an isolated evaluation runner."""

    model_config = ConfigDict(extra="forbid")

    runner_id: str = Field(min_length=1, max_length=128)
    key_id: str = Field(min_length=1, max_length=128)
    public_key_base64: str = Field(min_length=40, max_length=64, pattern=r"^[A-Za-z0-9+/]+={0,2}$")
    signature_base64: str = Field(min_length=80, max_length=100, pattern=r"^[A-Za-z0-9+/]+={0,2}$")


class LearningEvaluationSubmissionV2(LearningEvaluationSubmission):
    """Tenant-bound evaluation submission signed by a trusted runner key."""

    model_config = ConfigDict(extra="forbid")

    tenant_binding_sha256: SHA256Str
    runner_attestation: LearningEvaluationRunnerAttestation


class RunSummary(BaseModel):
    """Stable index fields for product runs and internal flywheel stages."""

    model_config = ConfigDict(extra="forbid")

    run_id: str = Field(min_length=1)
    product: RunProductName
    input_sha256: SHA256Str
    model_id: str = Field(min_length=1)
    params_hash: SHA256Str
    worker_mode: WorkerMode
    gate_status: GateStatus
    review_status: ReviewStatus
    claims_allowed: bool
    bundle_sha256: SHA256Str
    created_at: str = Field(json_schema_extra={"format": "date-time"})


class RunsListResponse(BaseModel):
    """Paginated run summaries with the unpaginated result count."""

    model_config = ConfigDict(extra="forbid")

    runs: list[RunSummary]
    total: int = Field(ge=0)


class FlywheelLink(BaseModel):
    """Indexed causal edge between two product runs."""

    model_config = ConfigDict(extra="forbid")

    link_id: str = Field(min_length=1)
    chain_id: str = Field(min_length=1)
    step_index: int = Field(ge=0)
    source_product: RunProductName
    target_product: RunProductName
    parent_bundle_sha256: SHA256Str
    child_bundle_sha256: SHA256Str
    source_run_id: str = Field(min_length=1)
    target_run_id: str = Field(min_length=1)
    redaction_policy_version: str = Field(min_length=1)
    created_at: str = Field(json_schema_extra={"format": "date-time"})


class RunDetail(RunSummary):
    """Digest-verified evidence, claims, review receipts, and causal links for one run."""

    evidence_bundle: EvidenceBundle
    grounded_claims: list[GroundedClaim]
    flywheel_links: list[FlywheelLink]
    meaning_reviews: list[MeaningReviewReceipt]
    response: dict[str, Any]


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


class SpatialTransformToTaskFrame(BaseModel):
    """Content-addressed affine transform, encoded as 16 little-endian float64 values."""

    model_config = ConfigDict(extra="forbid")

    encoding: Literal["4x4-row-major-f64-le"]
    matrix: list[float] = Field(min_length=16, max_length=16)
    sha256: SHA256Str
    direction: Literal["source_to_task"]

    @field_validator("matrix", mode="before")
    @classmethod
    def _finite_matrix_values(cls, value: Any) -> Any:
        if not isinstance(value, list) or any(
            not isinstance(item, (int, float)) or isinstance(item, bool) or not math.isfinite(item)
            for item in value
        ):
            raise ValueError("transform matrix must contain finite numeric values")
        return value

    @model_validator(mode="after")
    def _check_digest_and_invertibility(self) -> SpatialTransformToTaskFrame:
        encoded = struct.pack("<16d", *self.matrix)
        actual = hashlib.sha256(encoded).hexdigest()
        if actual != self.sha256:
            raise ValueError("transform matrix bytes do not match sha256")
        if any(
            abs(a - b) > 1e-9 for a, b in zip(self.matrix[12:16], [0.0, 0.0, 0.0, 1.0], strict=True)
        ):
            raise ValueError("transform matrix must be affine with final row [0, 0, 0, 1]")
        rows = [self.matrix[index : index + 4] for index in (0, 4, 8, 12)]
        work = [row[:] for row in rows]
        determinant = 1.0
        for col in range(4):
            pivot = max(range(col, 4), key=lambda row: abs(work[row][col]))
            if abs(work[pivot][col]) < 1e-12:
                raise ValueError("transform matrix must be invertible")
            if pivot != col:
                work[col], work[pivot] = work[pivot], work[col]
                determinant *= -1.0
            value = work[col][col]
            determinant *= value
            for row in range(col + 1, 4):
                factor = work[row][col] / value
                for index in range(col + 1, 4):
                    work[row][index] -= factor * work[col][index]
        if not math.isfinite(determinant) or abs(determinant) < 1e-12:
            raise ValueError("transform matrix must be invertible")
        return self


class PixelGridTransformToCapture(BaseModel):
    """Content-addressed affine mapping from a derived pixel grid to its capture grid."""

    model_config = ConfigDict(extra="forbid")

    encoding: Literal["3x3-row-major-f64-le"]
    matrix: list[float] = Field(min_length=9, max_length=9)
    sha256: SHA256Str
    direction: Literal["grid_to_capture_pixel"]

    @field_validator("matrix", mode="before")
    @classmethod
    def _finite_pixel_matrix_values(cls, value: Any) -> Any:
        if not isinstance(value, list) or any(
            not isinstance(item, (int, float)) or isinstance(item, bool) or not math.isfinite(item)
            for item in value
        ):
            raise ValueError("pixel grid transform must contain finite numeric values")
        return value

    @model_validator(mode="after")
    def _check_pixel_transform_digest_and_invertibility(self) -> PixelGridTransformToCapture:
        if hashlib.sha256(struct.pack("<9d", *self.matrix)).hexdigest() != self.sha256:
            raise ValueError("pixel grid transform bytes do not match sha256")
        if any(
            abs(a - b) > 1e-9 for a, b in zip(self.matrix[6:9], [0.0, 0.0, 1.0], strict=True)
        ):
            raise ValueError("pixel grid transform must be affine with final row [0, 0, 1]")
        if abs(self.matrix[0] * self.matrix[4] - self.matrix[1] * self.matrix[3]) < 1e-12:
            raise ValueError("pixel grid transform must be invertible")
        return self


class PixelGridProvenance(BaseModel):
    model_config = ConfigDict(extra="forbid")

    grid_asset_sha256: SHA256Str
    grid_pixel_dimensions: list[int] = Field(min_length=2, max_length=2)
    grid_to_capture_pixel: PixelGridTransformToCapture

    @field_validator("grid_pixel_dimensions", mode="before")
    @classmethod
    def _positive_grid_dimensions(cls, value: Any) -> Any:
        if (
            not isinstance(value, list)
            or len(value) != 2
            or any(type(dimension) is not int or dimension <= 0 for dimension in value)
        ):
            raise ValueError("grid_pixel_dimensions must contain positive width and height")
        return value


class SpatialCoordinateContract(BaseModel):
    """Required calibration and coordinate metadata for metric/action-grade spatial output."""

    model_config = ConfigDict(extra="forbid")

    contract_version: Literal["fleet-spatial-v1", "fleet-spatial-v2"]
    source_asset_sha256: SHA256Str
    pixel_dimensions: list[int] = Field(min_length=2, max_length=2)
    frame_id: str = Field(min_length=1)
    task_frame_id: str = Field(min_length=1)
    up_axis: Literal["X", "Y", "Z"]
    handedness: Literal["left", "right"]
    meters_per_unit: float = Field(gt=0.0, allow_inf_nan=False)
    transform_to_task_frame: SpatialTransformToTaskFrame
    calibration_id: str = Field(min_length=1)
    calibration_uncertainty_m: float = Field(ge=0.0, allow_inf_nan=False)
    calibration_valid_until_utc: datetime
    capture_timestamp_value: float = Field(ge=0.0, allow_inf_nan=False)
    capture_timestamp_unit: Literal["ms", "s"]
    clock_domain: Literal["device_monotonic", "utc"]
    clock_id: str = Field(min_length=1)
    synchronization_uncertainty_ms: float = Field(ge=0.0, allow_inf_nan=False)
    calibration_evidence_sha256: SHA256Str | None = None
    pixel_grid_provenance: PixelGridProvenance | None = None

    @field_validator("pixel_dimensions", mode="before")
    @classmethod
    def _positive_dimensions(cls, value: Any) -> Any:
        if (
            not isinstance(value, list)
            or len(value) != 2
            or any(type(dimension) is not int or dimension <= 0 for dimension in value)
        ):
            raise ValueError("pixel_dimensions must contain positive width and height")
        return value

    @field_validator(
        "meters_per_unit",
        "calibration_uncertainty_m",
        "capture_timestamp_value",
        "synchronization_uncertainty_ms",
        mode="before",
    )
    @classmethod
    def _finite_physical_values(cls, value: Any) -> Any:
        if (
            not isinstance(value, (int, float))
            or isinstance(value, bool)
            or not math.isfinite(value)
        ):
            raise ValueError("spatial physical values must be finite numbers")
        return value

    @field_validator("calibration_valid_until_utc")
    @classmethod
    def _timezone_aware_expiration(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("calibration_valid_until_utc must include a timezone")
        return value.astimezone(UTC)

    @model_validator(mode="after")
    def _require_v2_provenance(self) -> SpatialCoordinateContract:
        if self.contract_version == "fleet-spatial-v2":
            if self.calibration_evidence_sha256 is None or self.pixel_grid_provenance is None:
                raise ValueError("fleet-spatial-v2 requires calibration and pixel grid provenance")
        elif self.calibration_evidence_sha256 is not None or self.pixel_grid_provenance is not None:
            raise ValueError("v2 provenance fields require contract_version fleet-spatial-v2")
        return self


class SpatialReconstructRequest(BaseModel):
    """POST /v1/spatial/reconstruct request body."""

    asset_sha256: SHA256Str
    view_count: int = Field(ge=2)
    spatial_contract: SpatialCoordinateContract | None = None
    enable_sam2_segments: bool = True
    # Optional live calibration telemetry overrides for gate stress-testing
    reprojection_error_px: float | None = Field(default=None, ge=0.0)
    metric_scale_variance_pct: float | None = Field(default=None, ge=0.0)
    viewport_fps: float | None = Field(default=None, ge=0.0)

    @model_validator(mode="after")
    def _contract_matches_asset(self) -> SpatialReconstructRequest:
        if self.spatial_contract is not None:
            if self.spatial_contract.contract_version == "fleet-spatial-v2":
                provenance = self.spatial_contract.pixel_grid_provenance
                if provenance is None or provenance.grid_asset_sha256 != self.asset_sha256:
                    raise ValueError("spatial_contract.pixel_grid_provenance.grid_asset_sha256 must match asset_sha256")
            elif self.spatial_contract.source_asset_sha256 != self.asset_sha256:
                raise ValueError("spatial_contract.source_asset_sha256 must match asset_sha256")
        return self


class SpatialPixelGridDeriveRequest(BaseModel):
    """Explicit image-adapter operations used to derive a v2 reconstruction grid."""

    model_config = ConfigDict(extra="forbid")

    source_asset_sha256: SHA256Str
    crop_xyxy: list[int] = Field(min_length=4, max_length=4)
    resized_pixel_dimensions: list[int] = Field(min_length=2, max_length=2)
    clockwise_quarter_turns: int = Field(default=0, ge=0, le=3)

    @field_validator("crop_xyxy", "resized_pixel_dimensions", mode="before")
    @classmethod
    def _integer_pixels(cls, value: Any) -> Any:
        if not isinstance(value, list) or any(type(item) is not int for item in value):
            raise ValueError("pixel operation values must be integers")
        return value

    @model_validator(mode="after")
    def _validate_lengths_and_dimensions(self) -> SpatialPixelGridDeriveRequest:
        if len(self.crop_xyxy) != 4:
            raise ValueError("crop_xyxy must contain exactly four coordinates")
        if len(self.resized_pixel_dimensions) != 2 or any(
            dimension <= 0 for dimension in self.resized_pixel_dimensions
        ):
            raise ValueError("resized_pixel_dimensions must contain positive width and height")
        return self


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
    spatial_contract: SpatialCoordinateContract | None = None

    @model_validator(mode="after")
    def _contract_matches_verify_asset(self) -> VerifyQueryRequest:
        if self.spatial_contract is not None:
            if self.spatial_contract.contract_version == "fleet-spatial-v2":
                provenance = self.spatial_contract.pixel_grid_provenance
                if provenance is None or provenance.grid_asset_sha256 != self.asset_sha256:
                    raise ValueError("spatial contract pixel grid digest must match Verify asset_sha256")
            elif self.spatial_contract.source_asset_sha256 != self.asset_sha256:
                raise ValueError("spatial contract source digest must match Verify asset_sha256")
        return self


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
    spatial_contract: SpatialCoordinateContract | None = None
    question: str = Field(
        default="Verify scene geometry, calibration clearances, and safety zones",
        min_length=1,
    )
    inject_reflex_fault: (
        Literal["system1_latency", "system2_latency", "kinematic_bounds"] | None
    ) = None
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

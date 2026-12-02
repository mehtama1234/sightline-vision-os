import type {
  ControlGuide,
  FundamentalLimit,
  SplatSegment,
} from '@mehtama1234/signal-vision-ui/vision';

export type ProductName = 'spatial' | 'studio' | 'verify' | 'reflex' | 'edge';

export type GateStatus = 'PASS' | 'GATED_BLOCKED' | 'CALIBRATION_REQUIRED' | 'SAFE_HOLD';

export type ReviewStatus = 'draft_awaiting_meaning_review' | 'approved' | 'rejected';

export type MediaType =
  | 'image'
  | 'video'
  | 'multi_view'
  | 'event_stream'
  | 'medical_wsi'
  | 'sar';

export type AttentionMode = 'full_quadratic' | 'attention_surgery_hybrid';

export type EdgeModality =
  | 'event_camera'
  | 'sar_backscatter'
  | 'multispectral_earth'
  | 'pathology_wsi';

export type QuantizationPrecision = 'FP32' | 'FP16' | 'FP8' | 'INT4' | 'FP4';

export type SafetyState = 'NOMINAL' | 'DEGRADED' | 'SAFE_HOLD';

export interface HealthResponse {
  status: 'ok' | 'degraded';
  worker_mode: 'mock' | 'gpu';
  version: string;
}

export interface GateEvaluation {
  invariant_id: number;
  name: string;
  passed: boolean;
  gate_status: GateStatus;
  reasons: string[];
  details: Record<string, unknown>;
}

export interface CvprTrace {
  pillar: string;
  subtheme: string;
  lab_receipt: string;
}

export interface VerifyGroundedClaim {
  claim_id: string;
  claim_text: string;
  bbox_norm: [number, number, number, number];
  confidence: number;
  swap_test_pass: boolean;
  claims_allowed: boolean;
}

export interface EvidenceBundle {
  schema_version: '1.0.0';
  run_id: string;
  product: ProductName;
  input_sha256: string;
  bundle_sha256: string;
  fundamental_limit: FundamentalLimit;
  model_id: string;
  params_hash: string;
  c2pa_verified: boolean;
  gate_status: GateStatus;
  review_status: ReviewStatus;
  claims_allowed: boolean;
  cvpr_trace: CvprTrace;
  metrics?: Record<string, unknown>;
  grounded_claims?: VerifyGroundedClaim[];
}

export interface AssetCreateRequest {
  media_type: MediaType;
  payload_sha256: string;
  storage_uri: string;
  c2pa_verified: boolean;
}

export interface AssetRecord {
  asset_id: string;
  media_type: MediaType;
  payload_sha256: string;
  storage_uri: string;
  c2pa_verified: boolean;
  registered_at: string;
}

export interface ApiPointCloudPoint {
  x: number;
  y: number;
  z: number;
  colorToken: string;
}

export interface SpatialReconstructRequest {
  asset_sha256: string;
  view_count: number;
  enable_sam2_segments: boolean;
}

export interface SpatialReconstructResponse {
  splat_uri: string;
  segments: SplatSegment[];
  point_cloud_preview: ApiPointCloudPoint[];
  metrics: {
    view_count: number;
    feedforward_preview_ms: number;
    splat_refine_s: number;
    reprojection_error_px: number;
    metric_scale_variance_pct: number;
    viewport_fps: number;
    splat_count: number;
  };
  gate_status: GateStatus;
  gate_evaluations: GateEvaluation[];
  cache_hit: boolean;
  evidence_bundle: EvidenceBundle;
}

export interface StudioGenerateRequest {
  asset_sha256: string;
  prompt: string;
  steps: number;
  attention_mode: AttentionMode;
}

export interface StudioGenerateResponse {
  generated_uri: string;
  steps_used: number;
  baseline_steps: number;
  step_reduction_x: number;
  inference_latency_ms: number;
  attention_mode: AttentionMode;
  video_compute_cut_x: number;
  guides: ControlGuide[];
  c2pa_verified: boolean;
  gate_status: GateStatus;
  gate_evaluations: GateEvaluation[];
  cache_hit: boolean;
  evidence_bundle: EvidenceBundle;
}

export interface VerifyQueryRequest {
  asset_sha256: string;
  question: string;
}

export interface EdgeTtaHeartbeatRequest {
  device_id: string;
  modality: EdgeModality;
  tta_drift_score: number;
  quantization_precision: QuantizationPrecision;
  accuracy_delta_pct: number;
  c2pa_verified: boolean;
}

export interface EdgeTtaHeartbeatResponse {
  device_id: string;
  modality: EdgeModality;
  gate_status: GateStatus;
  verdict: 'deployable' | 'rollback_required';
  deployable: boolean;
  tta_rollback_triggered: boolean;
  quantization: {
    precision: QuantizationPrecision;
    accuracy_delta_pct: number;
    weight_compression_x: number;
    npu_latency_ms: number;
  };
  channels: string[];
  metrics: {
    modality: EdgeModality;
    tta_drift_score: number;
    tta_rollback_triggered: boolean;
    quantization_precision: QuantizationPrecision;
    accuracy_delta_pct: number;
    npu_latency_ms: number;
    weight_compression_x: number;
  };
  gate_evaluations: GateEvaluation[];
  cache_hit: boolean;
  evidence_bundle: EvidenceBundle;
}

export interface ApiWhyLadder {
  what_changed: string;
  why_it_helps: string;
  why_that_matters: string;
  fundamental_limit: FundamentalLimit;
  simple_picture: string;
  disproof_test: string;
}

export interface ResearchTraceResponse {
  product: ProductName;
  pillar: string;
  subtheme: string;
  lab_receipt: string;
  lab_metrics_summary: string;
  paper_count: number;
  lab_share_pct: number;
  code_rate_pct: number;
  source_repo: string;
  source_commit: string;
  source_path: string;
  source_sha256: string;
  inspection_scope: 'complete_source_read' | 'selected_sections_read';
  fundamental_limit: FundamentalLimit;
  why_ladder: ApiWhyLadder;
  review_status: ReviewStatus;
  claims_allowed: boolean;
}

export interface ReflexWsFrame {
  frame_seq: number;
  timestamp_ms: number;
  system1_latency_ms: number;
  system2_latency_ms: number;
  tracking_error_mm: number;
  safety_state: SafetyState;
  kinematic_bounds_ok: boolean;
  interlock_reason: string | null;
}

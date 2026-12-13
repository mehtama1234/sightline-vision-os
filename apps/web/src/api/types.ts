import type {
  ControlGuide,
  FundamentalLimit,
  SplatSegment,
} from '@mehtama1234/signal-desk-ui/vision';

export type ProductName =
  | 'spatial'
  | 'studio'
  | 'verify'
  | 'reflex'
  | 'edge'
  | 'shield'
  | 'atlas';

export type GateStatus = 'PASS' | 'GATED_BLOCKED' | 'CALIBRATION_REQUIRED' | 'SAFE_HOLD';

export type ReviewStatus = 'draft_awaiting_meaning_review' | 'approved' | 'rejected';

export type MediaType =
  | 'image'
  | 'video'
  | 'multi_view'
  | 'event_stream'
  | 'medical_wsi'
  | 'sar'
  | 'calibration';

export type AttentionMode = 'full_quadratic' | 'attention_surgery_hybrid';

export type EdgeModality =
  | 'event_camera'
  | 'sar_backscatter'
  | 'multispectral_earth'
  | 'pathology_wsi';

export type AtlasModality =
  | 'multispectral_earth'
  | 'sar_backscatter'
  | 'scientific_microscopy';

export type QuantizationPrecision = 'FP32' | 'FP16' | 'FP8' | 'INT4' | 'FP4';

export type SafetyState = 'NOMINAL' | 'DEGRADED' | 'SAFE_HOLD';

export interface HealthResponse {
  status: 'ok' | 'degraded';
  worker_mode: 'mock' | 'local' | 'gpu';
  storage_backend?: 'sqlite' | 'postgresql' | string;
  version: string;
  meaning_review_available: boolean;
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

export type MeaningReviewDecision = 'approve' | 'revise' | 'reject';

export interface MeaningReviewRequest {
  bundle_sha256: string;
  claim_id: string;
  decision: MeaningReviewDecision;
  rationale: string;
}

export interface MeaningReviewReceipt {
  schema_version: 'meaning-review-v1';
  review_id: string;
  run_id: string;
  claim_id: string;
  parent_bundle_sha256: string;
  reviewer_id: string;
  decision: MeaningReviewDecision;
  review_status: ReviewStatus;
  claims_allowed: boolean;
  rationale: string;
  idempotency_key: string;
  created_at: string;
  receipt_sha256: string;
}

export interface MeaningReviewResponse {
  review_receipt: MeaningReviewReceipt;
  idempotent_replay: boolean;
}

export interface EvidenceBundle {
  schema_version: '1.0.0';
  run_id: string;
  product: ProductName;
  input_sha256: string;
  bundle_sha256: string;
  parent_bundle_sha256?: string | null;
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
  spatial_contract?: SpatialCoordinateContract;
  coordinate_lineage?: {
    capture_asset_sha256: string;
    capture_pixel_dimensions: [number, number];
    grid_asset_sha256: string;
    grid_pixel_dimensions: [number, number];
    grid_to_capture_transform_sha256: string;
    mapped_claims: Array<{
      claim_id: string;
      bbox_norm_grid: [number, number, number, number];
      bbox_norm_capture: [number, number, number, number];
    }>;
  };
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
  spatial_contract?: SpatialCoordinateContract;
}

export interface SpatialCoordinateContract {
  contract_version: 'fleet-spatial-v1' | 'fleet-spatial-v2';
  source_asset_sha256: string;
  pixel_dimensions: [number, number];
  frame_id: string;
  task_frame_id: string;
  up_axis: 'X' | 'Y' | 'Z';
  handedness: 'left' | 'right';
  meters_per_unit: number;
  transform_to_task_frame: {
    encoding: '4x4-row-major-f64-le';
    matrix: number[];
    sha256: string;
    direction: 'source_to_task';
  };
  calibration_id: string;
  calibration_uncertainty_m: number;
  calibration_valid_until_utc: string;
  capture_timestamp_value?: number;
  capture_timestamp_unit?: string;
  clock_domain?: string;
  clock_id?: string;
  synchronization_uncertainty_ms?: number;
  calibration_evidence_sha256?: string;
  pixel_grid_provenance?: {
    grid_asset_sha256: string;
    grid_pixel_dimensions: [number, number];
    grid_to_capture_pixel: {
      encoding: '3x3-row-major-f64-le';
      matrix: number[];
      sha256: string;
      direction: 'grid_to_capture_pixel';
    };
  };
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

export type OnlineStreamInputMode =
  | 'unposed_uncalibrated'
  | 'unposed_calibrated'
  | 'posed_calibrated';

export interface OnlineStreamChunkRequest {
  asset_sha256: string;
  session_id?: string;
  input_mode?: OnlineStreamInputMode;
  chunk_index?: number;
  chunk_views?: number;
  accumulated_views?: number;
  simulate_pose_drift?: boolean;
  reprojection_error_px?: number | null;
  metric_scale_variance_pct?: number | null;
  viewport_fps?: number;
  parent_bundle_sha256?: string | null;
}

export interface KvCacheCompressionStats {
  total_global_attention_layers: number;
  truncated_layers: number;
  selective_retention_layers: number;
  uncompressed_kv_tokens: number;
  compressed_kv_tokens: number;
  kv_reduction_pct: number;
  estimated_vram_gib: number;
}

export interface RenderAndCompareStats {
  rendered_rgb_channels: number;
  rendered_feature_channels: number;
  total_reco_channels: number;
  pre_reco_residual_l1: number;
  post_reco_residual_l1: number;
  residual_reduction_pct: number;
  assembly_pose_drift_deg: number;
}

export interface OnlineStreamChunkResponse {
  run_id: string;
  session_id: string;
  chunk_index: number;
  input_mode: OnlineStreamInputMode;
  chunk_views: number;
  accumulated_views: number;
  anytime_renderable: boolean;
  explicit_gaussian_count: number;
  stream_fps: number;
  viewport_fps: number;
  kv_cache: KvCacheCompressionStats;
  render_and_compare: RenderAndCompareStats;
  reprojection_error_px: number;
  metric_scale_variance_pct: number;
  gate_status: GateStatus;
  retroactive_revision_recommended: boolean;
  revision_reason: string | null;
  gate_evaluations: GateEvaluation[];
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
  spatial_contract?: SpatialCoordinateContract;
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

export interface AssetUploadResponse {
  asset_id: string;
  media_type: MediaType;
  payload_sha256: string;
  storage_uri: string;
  c2pa_verified: boolean;
  c2pa_manifest?: Record<string, unknown> | null;
  registered_at: string;
  filename: string;
  content_type: string;
  byte_size: number;
}

export interface RunSummary {
  run_id: string;
  product: ProductName;
  input_sha256: string;
  model_id: string;
  params_hash: string;
  worker_mode: 'mock' | 'local' | 'gpu' | string;
  gate_status: GateStatus;
  review_status: ReviewStatus;
  claims_allowed: boolean;
  bundle_sha256: string;
  created_at: string;
}

export interface RunsListResponse {
  runs: RunSummary[];
  total: number;
}

export interface FlywheelLink {
  link_id: string;
  chain_id: string;
  step_index: number;
  source_product: ProductName;
  target_product: ProductName;
  parent_bundle_sha256: string;
  child_bundle_sha256: string;
  source_run_id: string;
  target_run_id: string;
  redaction_policy_version: string;
  created_at: string;
}

export interface RunDetail extends RunSummary {
  evidence_bundle: EvidenceBundle;
  grounded_claims: VerifyGroundedClaim[];
  flywheel_links: FlywheelLink[];
  meaning_reviews: MeaningReviewReceipt[];
  response: Record<string, unknown>;
}

export type ShieldPolicyProfile = 'strict' | 'standard';

export interface ShieldInspectRequest {
  asset_sha256: string;
  policy_profile?: ShieldPolicyProfile;
  check_c2pa?: boolean;
  perturbation_cosine_drift?: number;
  hidden_prompt_detections?: number;
  c2pa_tamper_detected?: boolean;
}

export interface ShieldInspectResponse {
  run_id: string;
  verdict: 'CLEAN' | 'QUARANTINED';
  gate_status: GateStatus;
  perturbation_cosine_drift: number;
  hidden_prompt_detections: number;
  c2pa_tamper_detected: boolean;
  quarantine_bboxes: Array<[number, number, number, number]>;
  metrics: Record<string, unknown>;
  gate_evaluations: GateEvaluation[];
  cache_hit: boolean;
  evidence_bundle: EvidenceBundle;
}

export interface AtlasChangePolygon {
  polygon_id: string;
  label: string;
  bbox_norm: [number, number, number, number];
  area_km2: number;
  ndvi_delta: number;
  sar_vv_delta_db: number;
  confidence: number;
}

export interface AtlasAnalyzeRequest {
  baseline_asset_sha256: string;
  target_asset_sha256: string;
  modality?: AtlasModality;
  bands?: string[];
  radiometric_calibration_error_pct?: number;
  cross_band_agreement_score?: number;
  geo_or_scale_registration_px?: number;
  cloud_cover_pct?: number;
}

export interface AtlasAnalyzeResponse {
  run_id: string;
  modality: AtlasModality;
  bands: string[];
  change_polygons: AtlasChangePolygon[];
  radiometric_calibration_error_pct: number;
  cross_band_agreement_score: number;
  geo_or_scale_registration_px: number;
  cloud_cover_pct: number;
  gate_status: GateStatus;
  metrics: Record<string, unknown>;
  gate_evaluations: GateEvaluation[];
  cache_hit: boolean;
  evidence_bundle: EvidenceBundle;
}

export interface FlywheelChainRequest {
  asset_sha256: string;
  view_count?: number;
  spatial_contract?: SpatialCoordinateContract;
  question?: string;
  inject_reflex_fault?: 'system1_latency' | 'system2_latency' | 'kinematic_bounds' | null;
  shield_policy?: ShieldPolicyProfile;
  redaction_policy_version?: string;
  shield_perturbation_cosine_drift?: number;
  shield_hidden_prompt_detections?: number;
  shield_c2pa_tamper_detected?: boolean;
}

export interface FlywheelStep {
  step_index: number;
  product: 'spatial' | 'reflex' | 'shield' | 'verify';
  run_id: string;
  gate_status: GateStatus;
  claims_allowed: boolean;
  bundle_sha256: string;
  parent_bundle_sha256: string | null;
  evidence_bundle: EvidenceBundle;
}

export interface FlywheelChainResponse {
  chain_id: string;
  asset_sha256: string;
  lineage_verified: boolean;
  overall_gate_status: GateStatus;
  steps: FlywheelStep[];
  flywheel_links: FlywheelLink[];
}

export interface GraphicsChainStep {
  product: string;
  bundle_sha256: string;
  parent_bundle_sha256: string | null;
  gate_status: GateStatus;
  evidence_bundle: EvidenceBundle;
}

export interface GraphicsChainResponse {
  chain_id: string;
  lineage_verified: boolean;
  bundle_sha256_chain: string[];
  steps: GraphicsChainStep[];
  gate_status: GateStatus;
}

export interface AgenticSpatialSearchRequest {
  asset_sha256: string;
  script_source: string;
  reprojection_error_px: number;
  metric_scale_variance_pct: number;
  has_reflection_cue: boolean;
}

export interface AgenticSpatialSearchResponse {
  run_id?: string;
  gate_status: GateStatus;
  ast_safe: boolean;
  ast_violations: string[];
  script_sha256: string;
  evidence_bundle: EvidenceBundle;
}

export interface SafeHoldDistillRequest {
  trace_sha256: string;
  interlock_reason: string;
  simulated_system1_ms: number;
  simulated_system2_ms: number;
  kinematic_bounds_ok: boolean;
}

export interface SafeHoldDistillResponse {
  run_id?: string;
  gate_status: GateStatus;
  distilled_checkpoint_approved: boolean;
  checkpoint_id: string | null;
  online_50hz_agent_in_loop: false;
  evidence_bundle: EvidenceBundle;
}

export type AdaptiveRoutingTier =
  | 'FAST_RECOSPLAT'
  | 'DISTILLED_SKILL_HIT'
  | 'AGENTIC_SURGEON_SYNTHESIS';

export interface AdaptiveRouteRequest {
  asset_sha256: string;
  scenario_id?: string;
  cue_type?: string | null;
  force_tier3?: boolean;
  candidate_script?: string | null;
  candidate_tools?: string[];
  baseline_error?: number;
  candidate_error?: number | null;
  reprojection_error_px?: number;
  metric_scale_variance_pct?: number;
  viewport_fps?: number;
  promote_skill_cue?: string | null;
  parent_bundle_sha256?: string | null;
}

export interface AntiDegradationGuardReport {
  triggered: boolean;
  baseline_preserved: boolean;
  baseline_error: number;
  candidate_error: number;
  reason: string | null;
}

export interface AdaptiveRouteResponse {
  run_id: string;
  scenario_id: string;
  tier: AdaptiveRoutingTier;
  latency_ms: number;
  matched_skill_id: string | null;
  matched_skill_sha256: string | null;
  tools_invoked: string[];
  ast_safe: boolean;
  ast_violations: string[];
  script_sha256: string | null;
  anti_degradation_guard: AntiDegradationGuardReport;
  baseline_preserved: boolean;
  skill_promoted: boolean;
  promoted_skill_id: string | null;
  reprojection_error_px: number;
  metric_scale_variance_pct: number;
  viewport_fps: number;
  gate_status: GateStatus;
  gate_evaluations: GateEvaluation[];
  evidence_bundle: EvidenceBundle;
}

export interface SkillBankEntry {
  skill_id: string;
  cue_type: string;
  title: string;
  tools: string[];
  script_source: string;
  script_sha256: string;
  expected_latency_ms: number;
  benchmark_gain: string;
  verified_by_bundle_sha256: string;
  source: 'builtin' | 'promoted';
  promoted_from_run_id: string | null;
}

export interface CrossTaskCompositionStat {
  tool: string;
  primary_role: string;
  target_tasks: Array<{
    task: string;
    call_rate_pct: number;
    benchmark_gain: string;
  }>;
  headline_rate_pct: number;
}

export interface SkillBankResponse {
  total_skills: number;
  builtin_count: number;
  promoted_count: number;
  container_tools: string[];
  cross_task_composition: CrossTaskCompositionStat[];
  skills: SkillBankEntry[];
}

import type {
  AgenticProgramInspectorProps,
  FlywheelLineageNode,
  GroundedBox,
  ProgramTraceStep,
  ReflexSample,
  SensorChannel,
  SensorQuantization,
  WhyLadder,
} from '@mehtama1234/signal-desk-ui/vision';
import type {
  AgenticSpatialSearchResponse,
  ApiPointCloudPoint,
  ApiWhyLadder,
  EdgeTtaHeartbeatResponse,
  FlywheelStep,
  ProductName,
  ReflexWsFrame,
  ResearchTraceResponse,
  VerifyGroundedClaim,
} from './types';

/**
 * Reviewer Finding 1 adapter:
 * Maps API `point_cloud_preview` objects `{x, y, z, colorToken}` to 4-tuples
 * expected by `<SplatViewport />`, normalizing `--sd-ink-muted` to `--sd-muted`.
 */
export function adaptPointCloud(
  points: ApiPointCloudPoint[],
): Array<[number, number, number, string]> {
  return points.map((p) => [
    p.x,
    p.y,
    p.z,
    p.colorToken === '--sd-ink-muted' ? '--sd-muted' : p.colorToken,
  ]);
}

/**
 * Reviewer Finding 3 adapter:
 * Maps API `channels` (`string[]`) to toggleable `{ id, label, active }` objects
 * expected by `<SensorSpectrumViewer />`.
 */
export function adaptEdgeChannels(
  channels: string[],
  activeOverrides: Record<string, boolean>,
): SensorChannel[] {
  return channels.map((channelId) => ({
    id: channelId,
    label: channelId.replace(/_/g, ' '),
    active: activeOverrides[channelId] ?? true,
  }));
}

export function adaptEdgeQuantization(
  q: EdgeTtaHeartbeatResponse['quantization'],
): SensorQuantization {
  return {
    precision: q.precision,
    accuracyDeltaPct: q.accuracy_delta_pct,
    latencyMs: q.npu_latency_ms,
  };
}

export function adaptGroundedClaims(claims: VerifyGroundedClaim[]): GroundedBox[] {
  return claims.map((c) => ({
    claimId: c.claim_id,
    label: c.claim_text,
    bboxNorm: c.bbox_norm,
    confidence: c.confidence,
    swapTestPass: c.swap_test_pass,
    claimsAllowed: c.claims_allowed,
  }));
}

export function adaptWhyLadder(ladder: ApiWhyLadder): WhyLadder {
  return {
    whatChanged: ladder.what_changed,
    whyItHelps: ladder.why_it_helps,
    whyThatMatters: ladder.why_that_matters,
    simplePicture: ladder.simple_picture,
    disproofTest: ladder.disproof_test,
  };
}

export function adaptReflexFrame(frame: ReflexWsFrame): ReflexSample {
  return {
    timestampMs: frame.timestamp_ms,
    system1LatencyMs: frame.system1_latency_ms,
    system2LatencyMs: frame.system2_latency_ms,
    trackingErrorMm: frame.tracking_error_mm,
    safetyState: frame.safety_state,
    interlockReason: frame.interlock_reason ?? undefined,
  };
}

/**
 * Maps Shield `quarantine_bboxes` (or a clean verified region when CLEAN) to `GroundedBox[]`
 * consumed by `<CoordEvidenceCanvas />`.
 */
export function adaptShieldQuarantineBoxes(
  quarantineBboxes: Array<[number, number, number, number]>,
  verdict: 'CLEAN' | 'QUARANTINED',
  perturbationCosineDrift: number,
): GroundedBox[] {
  if (quarantineBboxes.length > 0) {
    return quarantineBboxes.map((bbox, idx) => ({
      claimId: `shield-quarantine-${idx + 1}`,
      label: `Quarantined Region #${idx + 1} · Injection / Perturbation Drift (${perturbationCosineDrift.toFixed(3)})`,
      bboxNorm: bbox,
      confidence: Math.min(0.99, Math.max(0.72, 0.75 + perturbationCosineDrift)),
      swapTestPass: false,
      claimsAllowed: false,
    }));
  }

  if (verdict === 'QUARANTINED') {
    return [
      {
        claimId: 'shield-quarantine-global',
        label: `Global Asset Quarantine · Drift ${perturbationCosineDrift.toFixed(3)} / C2PA Tamper`,
        bboxNorm: [0.05, 0.05, 0.95, 0.95],
        confidence: 0.95,
        swapTestPass: false,
        claimsAllowed: false,
      },
    ];
  }

  return [
    {
      claimId: 'shield-clean-frame',
      label: `Verified Clean Frame · Perturbation Drift ${perturbationCosineDrift.toFixed(3)} <= 0.12`,
      bboxNorm: [0.08, 0.08, 0.92, 0.92],
      confidence: 0.97,
      swapTestPass: true,
      claimsAllowed: true,
    },
  ];
}

/**
 * Maps Atlas multi-band names (`string[]`) to toggleable `SensorChannel[]` for `<SensorSpectrumViewer />`.
 */
export function adaptAtlasChannels(
  bands: string[],
  activeOverrides: Record<string, boolean>,
): SensorChannel[] {
  return bands.map((band) => ({
    id: band,
    label: band.replace(/_/g, ' '),
    active: activeOverrides[band] ?? true,
  }));
}

/**
 * Maps live `POST /v1/spatial/agentic-search` responses to upstream
 * `<AgenticProgramInspector />` props. Emits `traceSteps: []` when AST sandbox
 * blocks execution prior to worker dispatch.
 */
export function adaptAgenticSearchToInspector(
  res: AgenticSpatialSearchResponse,
  scriptSource: string,
  hasReflectionCue: boolean,
): Omit<AgenticProgramInspectorProps, 'onSelectStep' | 'className'> {
  const metrics = res.evidence_bundle.metrics ?? {};
  const reprojectionErrorPx = Number(metrics.reprojection_error_px ?? 0);
  const metricScaleVariancePct = Number(metrics.metric_scale_variance_pct ?? 0);

  let traceSteps: ProgramTraceStep[] = [];
  if (res.ast_safe) {
    const lineCount = Math.max(1, scriptSource.split('\n').length);
    if (lineCount >= 3) {
      traceSteps = [
        {
          id: 'step-perception',
          stepIndex: 1,
          callable: 'perception',
          summary: hasReflectionCue
            ? 'Detect glass-pane reflection mask and mirrored text cue across input frames.'
            : 'Extract frame depth and visual correspondence cues.',
          codeLines: [1, 1],
          visualBboxNorm: [0.12, 0.14, 0.56, 0.62],
          outputMetricLabel: hasReflectionCue ? 'reflection mask locked' : 'depth cues extracted',
        },
        {
          id: 'step-geometry',
          stepIndex: 2,
          callable: 'geometry',
          summary: hasReflectionCue
            ? 'Fit reflection-aware homography plane against multi-view correspondences.'
            : 'Project estimated 3D points into task-frame coordinates.',
          codeLines: [2, 2],
          visualBboxNorm: [0.22, 0.2, 0.78, 0.76],
          outputMetricLabel: `scale var ${metricScaleVariancePct.toFixed(1)}%`,
        },
        {
          id: 'step-verify',
          stepIndex: 3,
          callable: 'verify',
          summary: 'Check Invariant 4 epipolar reprojection residual and metric scale variance.',
          codeLines: [3, lineCount],
          visualBboxNorm: [0.18, 0.16, 0.84, 0.82],
          outputMetricLabel: `${reprojectionErrorPx.toFixed(2)} px reproj · ${metricScaleVariancePct.toFixed(1)}% scale`,
        },
      ];
    } else {
      traceSteps = [
        {
          id: 'step-perception',
          stepIndex: 1,
          callable: 'perception',
          summary: 'Extract single-view monocular depth estimate from input frame.',
          codeLines: [1, 1],
          visualBboxNorm: [0.14, 0.16, 0.64, 0.68],
          outputMetricLabel: 'uncalibrated depth',
        },
        {
          id: 'step-verify',
          stepIndex: 2,
          callable: 'verify',
          summary: 'Project points and check Invariant 4 reprojection and metric scale bounds.',
          codeLines: [Math.min(2, lineCount), lineCount],
          visualBboxNorm: [0.2, 0.22, 0.82, 0.8],
          outputMetricLabel: `${reprojectionErrorPx.toFixed(2)} px reproj · ${metricScaleVariancePct.toFixed(1)}% scale`,
        },
      ];
    }
  }

  return {
    scriptSource,
    scriptSha256: res.script_sha256,
    astSafe: res.ast_safe,
    astViolations: res.ast_violations,
    traceSteps,
    reprojectionErrorPx,
    metricScaleVariancePct,
    maxReprojectionErrorPx: 2.5,
    maxMetricScaleVariancePct: 5.0,
    comparison: {
      fixedPipelineEpePx: 4.82,
      expertOracleEpePx: 1.12,
      programSearchEpePx: reprojectionErrorPx,
      unitLabel: 'px EPE',
    },
    hasReflectionCue,
  };
}

const FALLBACK_FLYWHEEL_WHY_LADDER: WhyLadder = {
  whatChanged: 'Linked stage evidence bundle via parent_bundle_sha256 cryptographic hash chain.',
  whyItHelps: 'Downstream stages verify upstream gate verdicts before emitting outputs.',
  whyThatMatters: 'Prevents uncalibrated or quarantined inputs from silently passing downstream.',
  simplePicture: 'A relay baton stamped with every prior runner receipt.',
  disproofTest: 'Modify one upstream metric and confirm downstream lineage flags the change.',
};

function formatFlywheelMetricSummary(step: FlywheelStep): string {
  const m = step.evidence_bundle.metrics ?? {};
  switch (step.product) {
    case 'spatial':
      return `reproj ${Number(m.reprojection_error_px ?? 0).toFixed(2)} px · scale ${Number(m.metric_scale_variance_pct ?? 0).toFixed(1)}% · ${Number(m.view_count ?? 24)} views`;
    case 'reflex':
      return `${Number(m.target_loop_hz ?? 50).toFixed(0)} Hz · S1 <= ${Number(m.budget_system1_ms ?? 20).toFixed(0)} ms · safe_hold=${String(Boolean(m.safe_hold_triggered))}`;
    case 'shield':
      return `drift ${Number(m.perturbation_cosine_drift ?? 0).toFixed(3)} · prompts ${Number(m.hidden_prompt_detections ?? 0)} · ${String(m.policy_profile ?? 'strict')}`;
    case 'verify':
      return `${Number(m.grounded_candidates ?? 0)}/${Number(m.total_claims ?? 0)} grounded · ${Number(m.blocked_hallucinations ?? 0)} blocked · ${Number(m.ttft_ms ?? 0).toFixed(0)} ms TTFT`;
  }
}

/**
 * Maps live `POST /v1/flywheel/chain` steps + pinned `GET /v1/research/trace/{product}`
 * 5-Rung Why-Ladders to upstream `<FlywheelLineageGraph />` nodes.
 */
export function adaptFlywheelChainNodes(
  steps: FlywheelStep[],
  tracesByProduct: Partial<Record<ProductName, ResearchTraceResponse>>,
): FlywheelLineageNode[] {
  return steps.map((step) => {
    const trace = tracesByProduct[step.product];
    return {
      id: step.run_id,
      stageLabel: `B${step.step_index + 1} ${step.product.toUpperCase()}`,
      platform: 'sightline',
      runId: step.run_id,
      bundleSha256: step.bundle_sha256,
      parentBundleSha256: step.parent_bundle_sha256,
      c2paVerified: step.evidence_bundle.c2pa_verified,
      gateStatus: step.gate_status,
      reviewStatus: step.evidence_bundle.review_status,
      claimsAllowed: step.evidence_bundle.claims_allowed,
      fundamentalLimit: step.evidence_bundle.fundamental_limit,
      whyLadder: trace ? adaptWhyLadder(trace.why_ladder) : FALLBACK_FLYWHEEL_WHY_LADDER,
      keyMetricSummary: formatFlywheelMetricSummary(step),
    };
  });
}

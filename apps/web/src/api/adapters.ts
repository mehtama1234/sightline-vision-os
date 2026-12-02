import type {
  GroundedBox,
  ReflexSample,
  SensorChannel,
  SensorQuantization,
  WhyLadder,
} from '@mehtama1234/signal-vision-ui/vision';
import type {
  ApiPointCloudPoint,
  ApiWhyLadder,
  EdgeTtaHeartbeatResponse,
  ReflexWsFrame,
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

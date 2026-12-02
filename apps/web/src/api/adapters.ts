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

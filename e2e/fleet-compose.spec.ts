import { expect, test, type Page } from '@playwright/test';
import { execFileSync } from 'node:child_process';
import { createHash, randomUUID } from 'node:crypto';

const matrix = [
  { width: 1280, height: 800, theme: 'research-light' },
  { width: 1280, height: 800, theme: 'research-dark' },
  { width: 390, height: 844, theme: 'research-light' },
  { width: 390, height: 844, theme: 'research-dark' },
];

function spatialContract(sourceAssetSha256: string, calibrationEvidenceSha256: string) {
  const transform = [
    1, 0, 0, 0,
    0, 1, 0, 0,
    0, 0, 1, 0,
    0, 0, 0, 1,
  ];
  const bytes = Buffer.alloc(16 * 8);
  transform.forEach((value, index) => bytes.writeDoubleLE(value, index * 8));
  const pixelTransform = [1, 0, 0, 0, 1, 0, 0, 0, 1];
  const pixelBytes = Buffer.alloc(9 * 8);
  pixelTransform.forEach((value, index) => pixelBytes.writeDoubleLE(value, index * 8));
  return {
    contract_version: 'fleet-spatial-v2',
    source_asset_sha256: sourceAssetSha256,
    pixel_dimensions: [1920, 1080],
    frame_id: 'capture/camera-01',
    task_frame_id: 'robot/base',
    up_axis: 'Z',
    handedness: 'right',
    meters_per_unit: 1,
    transform_to_task_frame: {
      encoding: '4x4-row-major-f64-le',
      matrix: transform,
      sha256: createHash('sha256').update(bytes).digest('hex'),
      direction: 'source_to_task',
    },
    calibration_id: 'cal-e2e-01',
    calibration_uncertainty_m: 0.001,
    calibration_valid_until_utc: '2099-01-01T00:00:00Z',
    capture_timestamp_value: 0,
    capture_timestamp_unit: 'ms',
    clock_domain: 'device_monotonic',
    clock_id: 'camera-01-monotonic',
    synchronization_uncertainty_ms: 0.25,
    calibration_evidence_sha256: calibrationEvidenceSha256,
    pixel_grid_provenance: {
      grid_asset_sha256: sourceAssetSha256,
      grid_pixel_dimensions: [1920, 1080],
      grid_to_capture_pixel: {
        encoding: '3x3-row-major-f64-le',
        matrix: pixelTransform,
        sha256: createHash('sha256').update(pixelBytes).digest('hex'),
        direction: 'grid_to_capture_pixel',
      },
    },
  } as const;
}

const baseAssetSha256 = 'a'.repeat(64);
const injectedGateFault = process.env.FLEET_EXPECT_GATE_FAULT;
const graphicsChainAssetSha256 = injectedGateFault
  ? createHash('sha256')
    .update(`fleet-gate-matrix:${process.env.FLEET_GATE_RUN_ID ?? 'manual'}:${injectedGateFault}`)
    .digest('hex')
  : baseAssetSha256;

async function exerciseStudio(
  page: Page,
  route: string,
  heading: string,
): Promise<void> {
  const errors: string[] = [];
  page.on('pageerror', (error) => errors.push(error.message));
  page.on('console', (message) => {
    if (message.type() === 'error') errors.push(message.text());
  });

  for (const viewport of matrix) {
    await page.setViewportSize({ width: viewport.width, height: viewport.height });
    await page.goto(route);
    await expect(page.getByRole('heading', { name: heading })).toBeVisible();
    if ((await page.locator('html').getAttribute('data-theme')) !== viewport.theme) {
      await page.getByTestId('theme-toggle').click();
    }
    await expect(page.locator('html')).toHaveAttribute('data-theme', viewport.theme);
    await expect(page.getByTestId('studio-center-stage')).toBeVisible();
  }

  expect(errors).toEqual([]);
}

test('Sightline and Lumen routes work through the unified gateway', async ({ page, request }) => {
  const gateway = process.env.FLEET_COMPOSE_BASE_URL ?? 'http://127.0.0.1:3000';
  const [gatewayHealth, sightlineHealth, lumenHealth] = await Promise.all([
    request.get(`${gateway}/healthz`),
    request.get(`${gateway}/sightline-api/v1/health`),
    request.get(`${gateway}/lumen-api/v1/health`),
  ]);
  expect(gatewayHealth.ok()).toBeTruthy();
  expect(sightlineHealth.ok()).toBeTruthy();
  expect(lumenHealth.ok()).toBeTruthy();
  expect(sightlineHealth.status()).toBe(200);
  expect(lumenHealth.status()).toBe(200);

  const calibrationEvidence = await request.post(`${gateway}/sightline-api/v1/assets/upload`, {
    multipart: {
      file: {
        name: 'camera-calibration.json',
        mimeType: 'application/json',
        buffer: Buffer.from('{"camera":"camera-01","version":1}'),
      },
      media_type: 'calibration',
    },
  });
  expect(calibrationEvidence.status()).toBe(201);
  const calibrationAsset = await calibrationEvidence.json();

  const graphicsChain = await request.post(`${gateway}/sightline-api/v1/flywheel/graphics-chain`, {
    data: {
      asset_sha256: graphicsChainAssetSha256,
      view_count: 24,
      spatial_contract: spatialContract(graphicsChainAssetSha256, calibrationAsset.payload_sha256),
    },
  });
  expect(graphicsChain.ok()).toBeTruthy();
  const chain = await graphicsChain.json();
  expect(chain.lineage_verified).toBe(true);
  if (injectedGateFault) {
    const failedGate = chain.steps.find((step: { product: string }) => step.product === injectedGateFault);
    expect(failedGate, `expected injected ${injectedGateFault} gate failure`).toBeTruthy();
    expect(failedGate.gate_status).not.toBe('PASS');
    expect(chain.gate_status).toBe('SAFE_HOLD');
    const reflex = chain.steps.find((step: { product: string }) => step.product === 'reflex');
    expect(reflex.gate_status).toBe('SAFE_HOLD');
    expect(reflex.evidence_bundle.metrics.safe_hold_triggered).toBe(true);
    const faultVerify = chain.steps.find((step: { product: string }) => step.product === 'verify');
    expect(faultVerify.evidence_bundle.claims_allowed).toBe(false);
    expect(faultVerify.evidence_bundle.review_status).toBe('draft_awaiting_meaning_review');
  } else {
    expect(chain.gate_status).toBe('PASS');
  }
  expect(chain.steps.map((step: { product: string }) => step.product)).toEqual([
    'spatial', 'surface', 'contact', 'shader', 'motion', 'twin', 'reflex', 'shield', 'verify',
  ]);
  expect(chain.bundle_sha256_chain).toHaveLength(9);
  for (const step of chain.steps as Array<{ product: string; evidence_bundle: { run_id: string } }>) {
    const runDetail = await request.get(
      `${gateway}/sightline-api/v1/runs/${step.evidence_bundle.run_id}`,
    );
    expect(runDetail.status(), `run detail for ${step.product}`).toBe(200);
    const detail = await runDetail.json();
    expect(detail.product).toBe(step.product);
    expect(detail.evidence_bundle.product).toBe(step.product);
  }
  const nominalVerify = chain.steps.find((step: { product: string }) => step.product === 'verify');
  expect(nominalVerify.evidence_bundle.review_status).toBe('draft_awaiting_meaning_review');
  expect(nominalVerify.evidence_bundle.claims_allowed).toBe(false);
  expect(nominalVerify.evidence_bundle.grounded_claims.length).toBeGreaterThan(0);
  expect(nominalVerify.evidence_bundle.grounded_claims.every((claim: { claims_allowed: boolean }) => !claim.claims_allowed)).toBe(true);
  expect(nominalVerify.evidence_bundle.coordinate_lineage.grid_asset_sha256).toBe(graphicsChainAssetSha256);
  expect(nominalVerify.evidence_bundle.coordinate_lineage.mapped_claims).toHaveLength(
    nominalVerify.evidence_bundle.grounded_claims.length,
  );
  expect(nominalVerify.evidence_bundle.coordinate_lineage.mapped_claims[0].bbox_norm_capture).toEqual(
    nominalVerify.evidence_bundle.coordinate_lineage.mapped_claims[0].bbox_norm_grid,
  );

  const standaloneVerify = await request.post(`${gateway}/sightline-api/v1/verify/query`, {
    data: {
      asset_sha256: baseAssetSha256,
      question: 'Check the chart and its footnote',
    },
  });
  expect(standaloneVerify.ok()).toBeTruthy();
  expect(standaloneVerify.headers()['content-type']).toContain('text/event-stream');
  const verifyEvents = (await standaloneVerify.text()).split('\n\n').filter(Boolean).map((frame) => {
    const event = frame.match(/^event: (.+)$/m)?.[1];
    const payload = frame.match(/^data: (.+)$/m)?.[1];
    return { event, payload: payload ? JSON.parse(payload) as Record<string, unknown> : undefined };
  });
  const standaloneClaims = verifyEvents
    .filter((item) => item.event === 'claim')
    .map((item) => item.payload as { claims_allowed: boolean; swap_test_pass: boolean });
  const standaloneBundle = verifyEvents.find((item) => item.event === 'bundle')?.payload as
    | { claims_allowed: boolean; review_status: string; metrics: { grounded_candidates: number } }
    | undefined;
  expect(standaloneClaims.length).toBeGreaterThan(0);
  expect(standaloneClaims.some((claim) => claim.swap_test_pass)).toBe(true);
  expect(standaloneClaims.every((claim) => !claim.claims_allowed)).toBe(true);
  expect(standaloneBundle?.review_status).toBe('draft_awaiting_meaning_review');
  expect(standaloneBundle?.claims_allowed).toBe(false);
  expect(standaloneBundle?.metrics.grounded_candidates).toBeGreaterThan(0);

  const reviewToken = process.env.SIGHTLINE_MEANING_REVIEW_TOKEN;
  const reviewerId = process.env.SIGHTLINE_MEANING_REVIEWER_ID;
  const reviewClaim = nominalVerify.evidence_bundle.grounded_claims.find(
    (claim: { swap_test_pass: boolean }) => claim.swap_test_pass,
  );
  expect(reviewClaim, 'a passing chain should contain a grounded candidate').toBeTruthy();
  const reviewPath = `${gateway}/sightline-api/v1/runs/${nominalVerify.evidence_bundle.run_id}/meaning-review`;
  const reviewPayload = {
    bundle_sha256: nominalVerify.bundle_sha256,
    claim_id: reviewClaim.claim_id,
    decision: 'approve',
    rationale: 'Compose verification confirms this grounded claim can be reviewed.',
  };
  const reviewHeaders = {
    'Idempotency-Key': `fleet-compose-meaning-review-e2e-${randomUUID()}`,
    ...(reviewToken ? { Authorization: `Bearer ${reviewToken}` } : {}),
  };
  const review = await request.post(reviewPath, { data: reviewPayload, headers: reviewHeaders });
  if (injectedGateFault) {
    expect(review.status()).toBe(409);
    expect((await review.json()).detail).toContain('every upstream gate pass');
  } else if (reviewToken && reviewerId) {
    expect(review.status()).toBe(200);
    const receipt = await review.json();
    expect(receipt.idempotent_replay).toBe(false);
    expect(receipt.review_receipt.claims_allowed).toBe(true);
    expect(receipt.review_receipt.reviewer_id).toBe(reviewerId);
    expect(receipt.review_receipt.parent_bundle_sha256).toBe(nominalVerify.bundle_sha256);
    const reviewReplay = await request.post(reviewPath, { data: reviewPayload, headers: reviewHeaders });
    expect(reviewReplay.status()).toBe(200);
    expect((await reviewReplay.json()).idempotent_replay).toBe(true);
    const reviewedRun = await request.get(
      `${gateway}/sightline-api/v1/runs/${nominalVerify.evidence_bundle.run_id}`,
    );
    expect(reviewedRun.ok()).toBeTruthy();
    const reviewedRecord = await reviewedRun.json();
    expect(reviewedRecord.evidence_bundle.bundle_sha256).toBe(nominalVerify.bundle_sha256);
    expect(reviewedRecord.evidence_bundle.claims_allowed).toBe(false);
    expect(reviewedRecord.meaning_reviews).toContainEqual(receipt.review_receipt);
  } else {
    expect(review.status()).toBe(503);
  }

  const surfaceStep = chain.steps.find((step: { product: string }) => step.product === 'surface');
  const lumenToken = process.env.LUMEN_INTEROP_TOKEN ?? 'local-fleet-demo-token-change-before-deploy';
  const persistedLumenBundle = await request.get(
    `${gateway}/lumen-api/v1/interop/evidence-bundles/${surfaceStep.bundle_sha256}`,
    { headers: { Authorization: `Bearer ${lumenToken}` } },
  );
  expect(persistedLumenBundle.ok()).toBeTruthy();
  expect(await persistedLumenBundle.json()).toEqual(surfaceStep.evidence_bundle);
  const lumenAssetBytes = 'durable-composed-openusd-scene';
  const lumenAssetResponse = await request.post(`${gateway}/lumen-api/v1/assets`, {
    data: { name: 'Compose CAS Scene', kind: 'scene', payload_text: lumenAssetBytes },
  });
  expect(lumenAssetResponse.status()).toBe(201);
  const lumenAsset = await lumenAssetResponse.json();
  expect(lumenAsset.storage_uri).toMatch(/^(cas|s3):\/\//);
  const protectedAssetResponse = await request.get(
    `${gateway}/lumen-api/v1/assets/${lumenAsset.payload_sha256}/content`,
  );
  expect(protectedAssetResponse.status()).toBe(401);
  const lumenAssetContent = await request.get(
    `${gateway}/lumen-api/v1/assets/${lumenAsset.payload_sha256}/content`,
    { headers: { Authorization: `Bearer ${lumenToken}` } },
  );
  expect(lumenAssetContent.ok()).toBeTruthy();
  expect(await lumenAssetContent.text()).toBe(lumenAssetBytes);
  const uncalibratedChain = await request.post(`${gateway}/sightline-api/v1/flywheel/graphics-chain`, {
    data: { asset_sha256: 'd'.repeat(64), view_count: 24 },
  });
  expect(uncalibratedChain.status()).toBe(409);
  expect((await uncalibratedChain.json()).detail).toContain('Spatial gate blocked');
  const replayedChainResponse = await request.post(`${gateway}/sightline-api/v1/flywheel/graphics-chain`, {
    data: {
      asset_sha256: graphicsChainAssetSha256,
      view_count: 24,
      spatial_contract: spatialContract(graphicsChainAssetSha256, calibrationAsset.payload_sha256),
    },
  });
  expect(replayedChainResponse.ok()).toBeTruthy();
  const replayedChain = await replayedChainResponse.json();
  expect(replayedChain.bundle_sha256_chain).toEqual(chain.bundle_sha256_chain);
  const persistedRuns = await request.get(`${gateway}/sightline-api/v1/runs?limit=20`);
  expect(persistedRuns.ok()).toBeTruthy();
  const products = (await persistedRuns.json()).runs.map((run: { product: string }) => run.product);
  for (const product of ['spatial', 'surface', 'contact', 'shader', 'motion', 'twin', 'reflex', 'shield', 'verify']) {
    expect(products).toContain(product);
  }

  const reflexFaultResponse = await request.post(`${gateway}/sightline-api/v1/flywheel/graphics-chain`, {
    data: {
      asset_sha256: 'b'.repeat(64),
      view_count: 24,
      spatial_contract: spatialContract('b'.repeat(64), calibrationAsset.payload_sha256),
      inject_reflex_fault: 'system1_latency',
    },
  });
  expect(reflexFaultResponse.ok()).toBeTruthy();
  const reflexFault = await reflexFaultResponse.json();
  expect(reflexFault.gate_status).toBe('SAFE_HOLD');
  expect(reflexFault.steps.find((step: { product: string }) => step.product === 'reflex').gate_status).toBe('SAFE_HOLD');

  const shieldFaultResponse = await request.post(`${gateway}/sightline-api/v1/flywheel/graphics-chain`, {
    data: {
      asset_sha256: 'c'.repeat(64),
      view_count: 24,
      spatial_contract: spatialContract('c'.repeat(64), calibrationAsset.payload_sha256),
      shield_hidden_prompt_detections: 1,
    },
  });
  expect(shieldFaultResponse.ok()).toBeTruthy();
  const shieldFault = await shieldFaultResponse.json();
  const verifyStep = shieldFault.steps.find((step: { product: string }) => step.product === 'verify');
  expect(shieldFault.gate_status).toBe('GATED_BLOCKED');
  expect(verifyStep.evidence_bundle.claims_allowed).toBe(false);
  expect(verifyStep.evidence_bundle.review_status).toBe('draft_awaiting_meaning_review');

  await exerciseStudio(page, '/vision/spatial', 'Sightline Vision OS');
  await exerciseStudio(page, '/graphics/surface', 'Lumen Studio');

  const composeProject = process.env.FLEET_COMPOSE_PROJECT ?? 'visual-graphics-fleet';
  execFileSync(
    'docker',
    ['compose', '-f', 'docker-compose.yml', '--project-name', composeProject, 'restart', 'lumen-api'],
    { stdio: 'pipe' },
  );
  let lumenReady = false;
  for (let attempt = 0; attempt < 30; attempt += 1) {
    const response = await request.get(`${gateway}/lumen-api/v1/health`);
    if (response.ok()) {
      lumenReady = true;
      break;
    }
    await new Promise((resolve) => setTimeout(resolve, 1000));
  }
  expect(lumenReady).toBe(true);
  const persistedBundleAfterRestart = await request.get(
    `${gateway}/lumen-api/v1/interop/evidence-bundles/${surfaceStep.bundle_sha256}`,
    { headers: { Authorization: `Bearer ${lumenToken}` } },
  );
  expect(persistedBundleAfterRestart.ok()).toBeTruthy();
  expect(await persistedBundleAfterRestart.json()).toEqual(surfaceStep.evidence_bundle);
  const durableAssetAfterRestart = await request.get(
    `${gateway}/lumen-api/v1/assets/${lumenAsset.payload_sha256}/content`,
    { headers: { Authorization: `Bearer ${lumenToken}` } },
  );
  expect(durableAssetAfterRestart.ok()).toBeTruthy();
  expect(await durableAssetAfterRestart.text()).toBe(lumenAssetBytes);
});

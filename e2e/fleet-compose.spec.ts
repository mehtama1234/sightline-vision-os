import { expect, test, type Page } from '@playwright/test';

const matrix = [
  { width: 1280, height: 800, theme: 'research-light' },
  { width: 1280, height: 800, theme: 'research-dark' },
  { width: 390, height: 844, theme: 'research-light' },
  { width: 390, height: 844, theme: 'research-dark' },
];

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

  const graphicsChain = await request.post(`${gateway}/sightline-api/v1/flywheel/graphics-chain`, {
    data: { asset_sha256: 'a'.repeat(64), view_count: 24 },
  });
  expect(graphicsChain.ok()).toBeTruthy();
  const chain = await graphicsChain.json();
  expect(chain.lineage_verified).toBe(true);
  expect(chain.steps.map((step: { product: string }) => step.product)).toEqual([
    'spatial', 'surface', 'contact', 'shader', 'motion', 'twin', 'reflex', 'shield', 'verify',
  ]);
  expect(chain.bundle_sha256_chain).toHaveLength(9);
  const nominalVerify = chain.steps.find((step: { product: string }) => step.product === 'verify');
  expect(nominalVerify.evidence_bundle.review_status).toBe('draft_awaiting_meaning_review');
  expect(nominalVerify.evidence_bundle.claims_allowed).toBe(false);
  expect(nominalVerify.evidence_bundle.grounded_claims.length).toBeGreaterThan(0);
  expect(nominalVerify.evidence_bundle.grounded_claims.every((claim: { claims_allowed: boolean }) => !claim.claims_allowed)).toBe(true);
  const surfaceStep = chain.steps.find((step: { product: string }) => step.product === 'surface');
  const lumenToken = process.env.LUMEN_INTEROP_TOKEN ?? 'local-fleet-demo-token-change-before-deploy';
  const persistedLumenBundle = await request.get(
    `${gateway}/lumen-api/v1/interop/evidence-bundles/${surfaceStep.bundle_sha256}`,
    { headers: { Authorization: `Bearer ${lumenToken}` } },
  );
  expect(persistedLumenBundle.ok()).toBeTruthy();
  expect(await persistedLumenBundle.json()).toEqual(surfaceStep.evidence_bundle);
  const replayedChainResponse = await request.post(`${gateway}/sightline-api/v1/flywheel/graphics-chain`, {
    data: { asset_sha256: 'a'.repeat(64), view_count: 24 },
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
    data: { asset_sha256: 'b'.repeat(64), view_count: 24, inject_reflex_fault: 'system1_latency' },
  });
  expect(reflexFaultResponse.ok()).toBeTruthy();
  const reflexFault = await reflexFaultResponse.json();
  expect(reflexFault.gate_status).toBe('SAFE_HOLD');
  expect(reflexFault.steps.find((step: { product: string }) => step.product === 'reflex').gate_status).toBe('SAFE_HOLD');

  const shieldFaultResponse = await request.post(`${gateway}/sightline-api/v1/flywheel/graphics-chain`, {
    data: { asset_sha256: 'c'.repeat(64), view_count: 24, shield_hidden_prompt_detections: 1 },
  });
  expect(shieldFaultResponse.ok()).toBeTruthy();
  const shieldFault = await shieldFaultResponse.json();
  const verifyStep = shieldFault.steps.find((step: { product: string }) => step.product === 'verify');
  expect(shieldFault.gate_status).toBe('GATED_BLOCKED');
  expect(verifyStep.evidence_bundle.claims_allowed).toBe(false);
  expect(verifyStep.evidence_bundle.review_status).toBe('draft_awaiting_meaning_review');

  await exerciseStudio(page, '/vision/spatial', 'Sightline Vision OS');
  await exerciseStudio(page, '/graphics/surface', 'Lumen Studio');
});

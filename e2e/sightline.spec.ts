import { expect, test, type Page, type Request, type Response } from '@playwright/test';

interface RuntimeGuards {
  consoleErrors: string[];
  pageErrors: string[];
  failedRequests: string[];
  assertClean: () => void;
}

function attachRuntimeGuards(page: Page): RuntimeGuards {
  const consoleErrors: string[] = [];
  const pageErrors: string[] = [];
  const failedRequests: string[] = [];

  page.on('console', (msg) => {
    if (msg.type() === 'error') {
      consoleErrors.push(msg.text());
    }
  });

  page.on('pageerror', (err) => {
    pageErrors.push(err.message);
  });

  page.on('response', (res: Response) => {
    if (res.status() >= 400) {
      failedRequests.push(`HTTP ${res.status()} ${res.url()}`);
    }
  });

  page.on('requestfailed', (req: Request) => {
    const url = req.url();
    const reason = req.failure()?.errorText ?? 'unknown';
    // Exclude intentional WebSocket or SSE aborts triggered during route navigation/unmount
    if (
      reason.includes('ERR_ABORTED') &&
      (url.includes('/v1/reflex/stream') || url.includes('/v1/verify/query'))
    ) {
      return;
    }
    failedRequests.push(`FAILED (${reason}) ${url}`);
  });

  return {
    consoleErrors,
    pageErrors,
    failedRequests,
    assertClean: () => {
      expect(consoleErrors, `Unexpected console.error: ${consoleErrors.join(' | ')}`).toEqual([]);
      expect(pageErrors, `Unexpected pageerror: ${pageErrors.join(' | ')}`).toEqual([]);
      expect(failedRequests, `Unexpected failed requests: ${failedRequests.join(' | ')}`).toEqual(
        [],
      );
    },
  };
}

const ROUTES = [
  { path: '/spatial', title: 'Spatial', testId: 'spatial-page', readySelector: '[data-testid="splat-gate-pill"]' },
  { path: '/studio', title: 'Studio', testId: 'studio-page', readySelector: '[data-testid="studio-c2pa-pill"]' },
  {
    path: '/verify',
    title: 'Verify',
    testId: 'verify-page',
    readySelector: '[data-testid="verify-claim-list"] li',
  },
  {
    path: '/reflex',
    title: 'Reflex',
    testId: 'reflex-page',
    readySelector: '[data-testid="reflex-safety-pill"]',
  },
  { path: '/edge', title: 'Edge', testId: 'edge-page', readySelector: '[data-testid="sensor-tta-pill"]' },
  { path: '/shield', title: 'Shield', testId: 'shield-page', readySelector: '[data-testid="shield-verdict-pill"]' },
  { path: '/atlas', title: 'Atlas', testId: 'atlas-page', readySelector: '[data-testid="atlas-gate-pill"]' },
  {
    path: '/flywheel',
    title: 'Flywheel',
    testId: 'flywheel-page',
    readySelector: '[data-testid="flywheel-stage-verify"]',
  },
  {
    path: '/agentic',
    title: 'Agentic ADR-005',
    testId: 'agentic-page',
    readySelector: '[data-testid="agentic-search-gate-pill"]',
  },
] as const;

const VIEWPORTS = [
  { name: 'desktop', width: 1280, height: 800 },
  { name: 'mobile', width: 390, height: 844 },
] as const;

const THEMES = ['research-light', 'research-dark'] as const;

test.describe('Sightline Vision OS — Route, Viewport, and Theme Matrix', () => {
  for (const viewport of VIEWPORTS) {
    for (const theme of THEMES) {
      test(`all 9 routes (7 products + Flywheel + Agentic ADR-005) render cleanly on ${viewport.name} (${viewport.width}x${viewport.height}) in ${theme}`, async ({
        page,
      }) => {
        const guards = attachRuntimeGuards(page);
        await page.setViewportSize({ width: viewport.width, height: viewport.height });
        await page.goto('/spatial', { waitUntil: 'load' });
        await expect(page.getByTestId('spatial-page')).toBeVisible();

        if (theme === 'research-dark') {
          await page.getByTestId('theme-toggle').click();
        }

        for (const route of ROUTES) {
          await test.step(`${route.path} (${viewport.name}, ${theme})`, async () => {
            await page.getByTestId(`nav-${route.path.slice(1)}`).click();
            await expect(page).toHaveURL(new RegExp(`${route.path}$`));
            await expect(page.getByTestId(route.testId)).toBeVisible();
            await expect(page.locator(route.readySelector).first()).toBeVisible();
            await expect(
              page.getByRole('heading', { level: 2, name: route.title }),
            ).toHaveCount(1);

            const productKey = route.path.slice(1);
            await expect(page.getByTestId(`mml-intro-${productKey}`)).toBeVisible();
            const svgBox = await page.getByTestId(`mml-svg-${productKey}`).boundingBox();
            expect(svgBox, `Missing MML SVG boundingBox on ${route.path}`).not.toBeNull();
            expect(svgBox!.width).toBeGreaterThan(0);
            expect(svgBox!.height).toBeGreaterThan(0);

            const activeTheme = await page.evaluate(
              () => document.documentElement.dataset.theme ?? '',
            );
            expect(activeTheme).toBe(theme);

            if (route.path === '/reflex') {
              await expect(page.getByTestId('reflex-ws-status')).toContainText('connected');
            }

            const overflow = await page.evaluate(() => ({
              scrollWidth: document.documentElement.scrollWidth,
              clientWidth: document.documentElement.clientWidth,
            }));
            expect(
              overflow.scrollWidth,
              `Horizontal overflow on ${route.path} (${viewport.name}, ${theme}): scrollWidth=${overflow.scrollWidth} > clientWidth=${overflow.clientWidth}`,
            ).toBeLessThanOrEqual(overflow.clientWidth);

            guards.assertClean();
          });
        }
      });
    }
  }
});

test.describe('Sightline Vision OS — Mobile Inspector Drawer (390x844)', () => {
  test('opens Right Inspector drawer via mobile-inspector-toggle and shows ProvenanceDrawer content', async ({
    page,
  }) => {
    const guards = attachRuntimeGuards(page);
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto('/spatial', { waitUntil: 'domcontentloaded' });

    await expect(page.getByTestId('splat-gate-pill')).toBeVisible();

    const toggle = page.getByTestId('mobile-inspector-toggle');
    await expect(toggle).toBeVisible();
    await toggle.click();

    const inspector = page.getByTestId('right-inspector');
    await expect(inspector).toHaveClass(/sl-inspector--open/);
    await expect(page.getByTestId('provenance-c2pa-badge')).toBeVisible();
    await expect(page.getByTestId('provenance-c2pa-badge')).toHaveText('C2PA VERIFIED');
    await expect(page.getByTestId('provenance-bundle-sha')).toHaveText(/^[0-9a-f]{64}$/);
    await expect(page.getByTestId('provenance-why-ladder').locator('li')).toHaveCount(5);

    await page.getByTestId('mobile-inspector-close').click();
    await expect(inspector).not.toHaveClass(/sl-inspector--open/);

    guards.assertClean();
  });
});

test.describe('Sightline Vision OS — Interactive Live API, SSE & 50 Hz WS Flows', () => {
  test('/spatial: SplatViewport renders METRIC VERIFIED and 2-view sparse preset triggers CALIBRATION REQUIRED', async ({
    page,
  }) => {
    const guards = attachRuntimeGuards(page);
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.goto('/spatial', { waitUntil: 'domcontentloaded' });

    await expect(page.getByTestId('splat-gate-pill')).toContainText('METRIC VERIFIED');
    await expect(page.getByRole('switch', { name: 'SAM 2 3D Segments' })).toBeAttached();

    await page.getByTestId('spatial-sparse-preset').click();
    await expect(page.getByTestId('splat-gate-pill')).toContainText('CALIBRATION REQUIRED');

    guards.assertClean();
  });

  test('/spatial: Online Causal Stream (ReCoSplat ADR-006) switches modes, exceeds 90% KV compression, and blocks pose drift via Invariant 4', async ({
    page,
  }) => {
    const guards = attachRuntimeGuards(page);

    for (const cfg of [
      { width: 1280, height: 800, dark: false },
      { width: 390, height: 844, dark: true },
    ]) {
      await page.setViewportSize({ width: cfg.width, height: cfg.height });
      await page.goto('/spatial', { waitUntil: 'domcontentloaded' });

      if (cfg.dark) {
        await page.getByTestId('theme-toggle').click();
        await expect(page.locator('html')).toHaveAttribute('data-theme', 'research-dark');
      } else {
        await expect(page.locator('html')).toHaveAttribute('data-theme', 'research-light');
      }

      const panel = page.getByTestId('recosplat-stream-panel');
      await expect(panel).toBeVisible();
      await expect(page.getByTestId('recosplat-gate-pill')).toContainText('PASS');

      // Mode switching across all 3 ReCoSplat input modes
      for (const modeTestId of [
        'recosplat-mode-unposed-uncalibrated',
        'recosplat-mode-posed-calibrated',
        'recosplat-mode-unposed-calibrated',
      ]) {
        await page.getByTestId(modeTestId).click();
        await expect(page.getByTestId(modeTestId)).toHaveAttribute('aria-pressed', 'true');
      }

      // Progressive chunk stepper 32 -> 64 -> 128 -> 256
      for (const step of [32, 64, 128, 256]) {
        await page.getByTestId(`recosplat-chunk-${step}`).click();
        await expect(page.getByTestId('recosplat-view-count')).toContainText(`${step} views`);
      }

      // Verify >90% Hybrid KV-cache compression bar, ReCo residual, FPS & VRAM pills at 256 views
      const kvBar = page.getByTestId('recosplat-kv-bar');
      await expect(kvBar).toHaveAttribute('role', 'progressbar');
      expect(Number(await kvBar.getAttribute('aria-valuenow'))).toBeGreaterThan(90);
      await expect(page.getByTestId('recosplat-kv-pct')).toContainText(/9\d(\.\d+)?%/);
      await expect(page.getByTestId('recosplat-reco-residual')).toContainText('3 RGB + 9ch');
      await expect(page.getByTestId('recosplat-fps-pill')).toContainText('41.1 FPS');
      await expect(page.getByTestId('recosplat-vram-pill')).toContainText('GiB VRAM');
      await expect(page.getByTestId('recosplat-splats-pill')).toContainText('explicit splats');

      // Simulate Pose Drift -> Invariant 4 CALIBRATION_REQUIRED + retroactive_revision_recommended: true
      await page.getByTestId('recosplat-pose-drift-btn').click();
      await expect(page.getByTestId('recosplat-gate-pill')).toContainText('CALIBRATION_REQUIRED');
      const driftAlert = page.getByTestId('recosplat-drift-alert');
      await expect(driftAlert).toBeVisible();
      await expect(driftAlert).toContainText('retroactive_revision_recommended: true');

      // Ensure zero horizontal overflow
      const overflow = await page.evaluate(() => ({
        scrollWidth: document.documentElement.scrollWidth,
        clientWidth: document.documentElement.clientWidth,
      }));
      expect(overflow.scrollWidth).toBeLessThanOrEqual(overflow.clientWidth);
    }

    guards.assertClean();
  });

  test('/studio: ControlGraphStage renders C2PA SIGNED badge and toggling a guide lock updates state', async ({
    page,
  }) => {
    const guards = attachRuntimeGuards(page);
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.goto('/studio', { waitUntil: 'domcontentloaded' });

    await expect(page.getByTestId('studio-c2pa-pill')).toHaveText('C2PA SIGNED');
    await expect(page.getByLabel('Control Graph Prompt')).toBeVisible();
    await expect(page.getByTestId('studio-steps-4')).toHaveAttribute('aria-pressed', 'true');

    const guideGroup = page.getByRole('group', { name: 'Spatial Control Guide Locks' });
    const firstGuideBtn = guideGroup.locator('button').first();
    await expect(firstGuideBtn).toBeVisible();

    const initialPressed = await firstGuideBtn.getAttribute('aria-pressed');
    await firstGuideBtn.click();
    const updatedPressed = await firstGuideBtn.getAttribute('aria-pressed');
    expect(updatedPressed).not.toBe(initialPressed);

    guards.assertClean();
  });

  test('/verify: live POST /v1/verify/query SSE keeps grounded candidates draft-only pending human review', async ({
    page,
  }) => {
    const guards = attachRuntimeGuards(page);
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.goto('/verify', { waitUntil: 'domcontentloaded' });
    await expect(page.getByLabel('Coordinate-Grounded Verification Query (POST SSE)')).toBeVisible();

    const canvas = page.getByRole('region', {
      name: 'CoordEvidenceCanvas Pixel Grounding Inspector',
    });
    await expect(canvas).toContainText(/Meaning-Approved Claims/i);
    await expect(canvas).toContainText(/Draft or Gate-Breached/i);

    const claimList = page.getByTestId('verify-claim-list');
    await expect(claimList).toContainText('GROUNDED CANDIDATE · REVIEW REQUIRED');
    await expect(claimList).toContainText('BLOCKED: PRIOR HALLUCINATION');
    await expect(page.locator('.sl-status-banner').first()).toContainText('authenticated human meaning review');
    await expect(page.getByText('Grounded Candidates')).toBeVisible();

    const reviewPanel = page.getByTestId('meaning-review-panel');
    await expect(reviewPanel.getByLabel('Reviewer Credential')).toBeVisible();
    await expect(reviewPanel.getByLabel('Decision')).toHaveValue('approve');
    const reviewerToken = process.env.SIGHTLINE_MEANING_REVIEW_TOKEN;
    const reviewerId = process.env.SIGHTLINE_MEANING_REVIEWER_ID;
    if (reviewerToken && reviewerId) {
      await reviewPanel.getByLabel('Reviewer Credential').fill(reviewerToken);
      await reviewPanel.getByLabel('Rationale').fill('The claim matches the cited region and units.');
      await expect(reviewPanel.getByTestId('meaning-review-submit')).toBeEnabled();
      await reviewPanel.getByTestId('meaning-review-submit').click();
      const receipt = reviewPanel.getByTestId('meaning-review-receipt');
      await expect(receipt).toContainText(reviewerId);
      await expect(receipt).toContainText('claims allowed: yes');
      await expect(receipt).toContainText('Source bundle remains draft_awaiting_meaning_review');
    } else {
      await expect(reviewPanel.getByTestId('meaning-review-unavailable')).toBeVisible();
      await expect(reviewPanel.getByTestId('meaning-review-submit')).toBeDisabled();
      await expect(reviewPanel.getByTestId('meaning-review-receipt')).toHaveCount(0);
    }

    guards.assertClean();
  });

  test('/reflex: live WS /v1/reflex/stream streams frames, Emergency SAFE_HOLD engages banner, and Reset restores NOMINAL', async ({
    page,
  }) => {
    const guards = attachRuntimeGuards(page);
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.goto('/reflex', { waitUntil: 'domcontentloaded' });

    await expect(page.getByTestId('reflex-ws-status')).toContainText(/connected · frame #[1-9]\d*/);
    await expect(page.getByTestId('reflex-safety-pill')).toHaveText('NOMINAL');
    await expect(page.getByTestId('reflex-safe-hold-banner')).toHaveCount(0);

    await page.getByTestId('reflex-emergency-btn').click();
    await expect(page.getByTestId('reflex-safety-pill')).toHaveText('SAFE_HOLD');
    await expect(page.getByTestId('reflex-safe-hold-banner')).toBeVisible();
    await expect(page.getByTestId('reflex-safe-hold-banner')).toContainText('SAFE_HOLD');

    await page.getByTestId('reflex-reset-btn').click();
    await expect(page.getByTestId('reflex-safety-pill')).toHaveText('NOMINAL');
    await expect(page.getByTestId('reflex-safe-hold-banner')).toHaveCount(0);

    guards.assertClean();
  });

  test('/edge: SensorSpectrumViewer renders channels, toggles channel state, and high drift triggers TTA rollback & blocks deployment', async ({
    page,
  }) => {
    const guards = attachRuntimeGuards(page);
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.goto('/edge', { waitUntil: 'domcontentloaded' });

    await expect(page.getByTestId('sensor-tta-pill')).toHaveText('TTA DRIFT BOUNDED');
    await expect(page.getByLabel('Sensor Modality')).toHaveValue('sar_backscatter');
    await expect(page.getByLabel('Quantization')).toHaveValue('INT4');

    const channelMixer = page.getByRole('group', { name: 'Sensor Channel Mixer' });
    const firstChannelBtn = channelMixer.locator('button').first();
    await expect(firstChannelBtn).toBeVisible();
    const initialPressed = await firstChannelBtn.getAttribute('aria-pressed');
    await firstChannelBtn.click();
    expect(await firstChannelBtn.getAttribute('aria-pressed')).not.toBe(initialPressed);

    // Trigger high TTA drift (> 0.75 threshold) to verify non-compensatory rollback & deployment block
    const driftSlider = page.getByTestId('edge-drift-slider');
    await driftSlider.fill('0.9');

    await expect(page.getByTestId('sensor-tta-pill')).toHaveText('TTA ROLLBACK TRIGGERED');
    await expect(page.getByTestId('sensor-rollback-alert')).toBeVisible();
    await expect(page.getByTestId('edge-verdict')).toContainText(/BLOCKED|ROLLBACK/i);

    guards.assertClean();
  });

  test('ProvenanceDrawer displays SHA-256 hashes, C2PA verified badge, and live CVPR 2026 5-Rung Why-Ladder', async ({
    page,
  }) => {
    const guards = attachRuntimeGuards(page);
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.goto('/spatial', { waitUntil: 'domcontentloaded' });

    await expect(page.getByTestId('provenance-c2pa-badge')).toHaveText('C2PA VERIFIED');
    await expect(page.getByTestId('provenance-input-sha')).toHaveText(/^[0-9a-f]{64}$/);
    await expect(page.getByTestId('provenance-bundle-sha')).toHaveText(/^[0-9a-f]{64}$/);
    await expect(page.getByTestId('provenance-subtheme-badge')).toContainText('CVPR 2026:');

    const ladderItems = page.getByTestId('provenance-why-ladder').locator('li');
    await expect(ladderItems).toHaveCount(5);
    await expect(ladderItems.first()).not.toContainText('Loading pinned CVPR 2026');

    guards.assertClean();
  });

  test('/shield: Invariant 7 clean vs quarantined toggle, real multipart CAS file upload, and persisted run history', async ({
    page,
  }) => {
    const guards = attachRuntimeGuards(page);
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.goto('/shield', { waitUntil: 'domcontentloaded' });

    await expect(page.getByTestId('shield-verdict-pill')).toHaveText('CLEAN');
    await expect(page.getByLabel('Policy Profile')).toHaveValue('strict');
    await expect(page.getByRole('checkbox', { name: 'Verify C2PA Manifest' })).toBeChecked();
    await expect(page.getByTestId('topbar-gate-status')).toContainText('PASS');

    // Trigger Prompt-Injection / Tamper scenario (Invariant 7 fail-closed)
    await page.getByTestId('shield-preset-injection').click();
    await expect(page.getByTestId('shield-verdict-pill')).toHaveText('QUARANTINED');
    await expect(page.getByTestId('topbar-gate-status')).toContainText('GATED_BLOCKED');

    const canvas = page.getByRole('region', {
      name: 'CoordEvidenceCanvas Pixel Grounding Inspector',
    });
    await expect(canvas).toContainText('BLOCKED: INJECTION DETECTED');

    // Real multipart upload to POST /v1/assets/upload
    const minimalPngBytes = Buffer.from(
      '89504e470d0a1a0a0000000d4948445200000001000000010802000000907753de0000000c49444154789c63f8cfc000000301010018dd8d0b0000000049454e44ae426082',
      'hex',
    );
    await page.getByTestId('shield-file-upload').setInputFiles({
      name: 'e2e-shield-sample.png',
      mimeType: 'image/png',
      buffer: minimalPngBytes,
    });

    await expect(page.getByTestId('shield-upload-status')).toContainText('e2e-shield-sample.png');
    await expect(page.getByTestId('shield-run-history')).toContainText(/run-shield-/);

    guards.assertClean();
  });

  test('/atlas: SensorSpectrumViewer band toggle and Invariant 8 calibrated pass vs calibration/cloud breach', async ({
    page,
  }) => {
    const guards = attachRuntimeGuards(page);
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.goto('/atlas', { waitUntil: 'domcontentloaded' });

    await expect(page.getByTestId('atlas-gate-pill')).toHaveText('PASS');
    await expect(page.getByLabel('Instrument Modality')).toHaveValue('multispectral_earth');
    await expect(page.getByTestId('sensor-tta-pill')).toHaveText('CALIBRATION PASS');
    await expect(page.getByTestId('atlas-change-list')).toContainText('regions');

    const channelMixer = page.getByRole('group', { name: 'Sensor Channel Mixer' });
    const firstBandBtn = channelMixer.locator('button').first();
    await expect(firstBandBtn).toBeVisible();
    const initialPressed = await firstBandBtn.getAttribute('aria-pressed');
    await firstBandBtn.click();
    expect(await firstBandBtn.getAttribute('aria-pressed')).not.toBe(initialPressed);

    // Trigger Calibration / Cloud Breach (Invariant 8)
    await page.getByTestId('atlas-preset-breach').click();
    await expect(page.getByTestId('atlas-gate-pill')).toHaveText(
      /CALIBRATION_REQUIRED|GATED_BLOCKED/,
    );
    await expect(page.getByTestId('sensor-rollback-alert')).toBeVisible();

    guards.assertClean();
  });

  test('/flywheel: one-click 4-stage chain preserves parent_bundle_sha256 lineage in ProvenanceDrawer and persists run history', async ({
    page,
  }) => {
    const guards = attachRuntimeGuards(page);
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.goto('/flywheel', { waitUntil: 'domcontentloaded' });

    await expect(page.getByTestId('flywheel-stage-spatial')).toBeVisible();
    await expect(page.getByTestId('flywheel-stage-reflex')).toBeVisible();
    await expect(page.getByTestId('flywheel-stage-shield')).toBeVisible();
    await expect(page.getByTestId('flywheel-stage-verify')).toBeVisible();
    await expect(page.getByTestId('flywheel-lineage-verified')).toHaveText('VERIFIED');

    // Trigger an explicit one-click chain re-run
    await page.getByTestId('flywheel-run-btn').click();
    await expect(page.getByTestId('flywheel-lineage-verified')).toHaveText('VERIFIED');

    // Verify B1 -> B2 -> B3 -> B4 cryptographic lineage continuity
    const b1 = (await page.getByTestId('flywheel-stage-spatial-bundle').textContent())?.trim();
    const b2Parent = (await page.getByTestId('flywheel-stage-reflex-parent').textContent())?.trim();
    const b2 = (await page.getByTestId('flywheel-stage-reflex-bundle').textContent())?.trim();
    const b3Parent = (await page.getByTestId('flywheel-stage-shield-parent').textContent())?.trim();
    const b3 = (await page.getByTestId('flywheel-stage-shield-bundle').textContent())?.trim();
    const b4Parent = (await page.getByTestId('flywheel-stage-verify-parent').textContent())?.trim();

    expect(b1).toMatch(/^[0-9a-f]{64}$/);
    expect(b2Parent).toBe(b1);
    expect(b3Parent).toBe(b2);
    expect(b4Parent).toBe(b3);

    // Click downstream Shield stage and verify ProvenanceDrawer shows parent_bundle_sha256
    await page.getByTestId('flywheel-stage-shield').click();
    await expect(page.getByTestId('provenance-parent-bundle-sha')).toHaveText(b2!);

    // Verify GET /v1/runs history renders persisted runs
    await expect(page.getByTestId('flywheel-runs-history')).toContainText(/run-/);

    // Verify live upstream <FlywheelLineageGraph /> driven by POST /v1/flywheel/chain
    const lineageGraph = page.getByRole('region', { name: 'Flywheel Merkle Lineage Graph' });
    await expect(lineageGraph).toBeVisible();
    await expect(lineageGraph.getByTestId('flywheel-merkle-pill')).toHaveText('UPSTREAM GATE HALT');

    const stageGroup = lineageGraph.getByRole('group', { name: 'Select Merkle lineage stage' });
    const stageButtons = stageGroup.locator('button');
    await expect(stageButtons).toHaveCount(4);

    // Click Reflex stage (index 1) and verify SHA-256 Evidence Bundle, C2PA badge, 5-Rung Why-Ladder, and ProvenanceDrawer sync
    await stageButtons.nth(1).click();
    await expect(stageButtons.nth(1)).toHaveAttribute('aria-pressed', 'true');
    const nodeDetail = lineageGraph.getByTestId('flywheel-node-detail');
    await expect(nodeDetail).toBeVisible();
    await expect(nodeDetail).toContainText('C2PA VERIFIED');
    await expect(nodeDetail).toContainText(b2!);
    await expect(nodeDetail).toContainText(b1!);
    await expect(nodeDetail.locator('.sd-vis__ladder-list li')).toHaveCount(5);
    await expect(page.getByTestId('provenance-parent-bundle-sha')).toHaveText(b1!);

    // Verify Drag-and-Drop CAS Asset Upload on FlywheelPage (unique payload to avoid CAS dedup with /shield test)
    const flywheelPayloadBytes = Buffer.from(
      'sightline-flywheel-cas-upload-v3-2026-12-07',
      'utf-8',
    );
    await page.getByTestId('flywheel-dropzone-input').setInputFiles({
      name: 'e2e-flywheel-drop.bin',
      mimeType: 'application/octet-stream',
      buffer: flywheelPayloadBytes,
    });
    await expect(page.getByTestId('flywheel-dropzone-receipt')).toContainText(
      'e2e-flywheel-drop.bin',
    );
    await expect(page.getByTestId('flywheel-dropzone-sha')).toHaveText(/^[0-9a-f]{64}$/);

    guards.assertClean();
  });

  test('Global Cmd+K Command Palette & CVPR 2026 9-Pillar Research Drawer (including Survey 09)', async ({
    page,
  }) => {
    const guards = attachRuntimeGuards(page);
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.goto('/spatial', { waitUntil: 'domcontentloaded' });
    await expect(page.getByTestId('spatial-page')).toBeVisible();

    // Open Command Palette via keyboard shortcut (ControlOrMeta+k)
    await page.keyboard.press('ControlOrMeta+k');
    await expect(page.getByTestId('cmdk-dialog')).toBeVisible();
    await page.getByTestId('cmdk-search-input').fill('Agentic');
    await page.keyboard.press('Enter');

    await expect(page).toHaveURL(/\/agentic$/);
    await expect(page.getByTestId('agentic-page')).toBeVisible();
    await expect(page.getByTestId('cmdk-dialog')).toHaveCount(0);

    // Open CVPR 2026 9-Pillar Research Drawer via topbar trigger
    await page.getByTestId('research-drawer-trigger').click();
    await expect(page.getByTestId('research-drawer')).toBeVisible();
    await expect(page.getByTestId('research-pillar-list').locator('button')).toHaveCount(9);

    // Inspect Pillar 09 (Survey 09) and verify MML intro SVG + 5-Rung Why-Ladder
    await page.getByTestId('research-pillar-09').click();
    await expect(page.getByTestId('research-pillar-detail')).toContainText(
      '09-cross-field-agentic-procedure-search',
    );
    await expect(page.getByTestId('mml-intro-drawer-pillar-09')).toBeVisible();
    const drawerSvgBox = await page
      .getByTestId('mml-intro-drawer-pillar-09')
      .getByTestId('mml-svg-pillar-09')
      .boundingBox();
    expect(drawerSvgBox).not.toBeNull();
    expect(drawerSvgBox!.width).toBeGreaterThan(0);
    expect(drawerSvgBox!.height).toBeGreaterThan(0);
    await expect(page.getByTestId('research-drawer-why-ladder').locator('li')).toHaveCount(5);

    // Verify lazy-loaded SOTA Atlas renders subtopics, core problems, 2026 approaches, and failure boundaries
    const sotaAtlas = page.getByTestId('research-sota-atlas');
    await expect(sotaAtlas).toBeVisible();
    const sotaSummary = sotaAtlas.locator('summary').first();
    if ((await sotaAtlas.getAttribute('open')) === null) {
      await sotaSummary.click();
    }
    await expect(sotaAtlas).toHaveAttribute('open', '');
    await expect(sotaAtlas).toContainText(/Core Research Problem/i);
    await expect(sotaAtlas).toContainText(/2026 Frontier Approaches/i);
    await expect(sotaAtlas).toContainText(/Failure Boundary/i);
    await expect(sotaAtlas).toContainText(/SpatialClaw|2612\.06322|2612\.05579|TTHE/);
    await expect(sotaAtlas.getByTestId('research-sota-item').first()).toBeVisible();
    expect(await sotaAtlas.getByTestId('research-sota-item').count()).toBeGreaterThanOrEqual(4);

    // Switch to Pillar 02 (3D Geometry & Splatting) and verify SOTA Atlas updates reactively
    await page.getByTestId('research-pillar-02').click();
    await expect(page.getByTestId('research-pillar-detail')).toContainText('Pillar 02');
    await expect(sotaAtlas).toContainText(/VGGT|gsplat|3DGS/i);
    await expect(sotaAtlas).toContainText(/ReCoSplat.*2603\.09968/);
    await expect(sotaAtlas).toContainText(/RetroSplat/);
    await expect(sotaAtlas).toContainText(/ReMemSplat/);
    expect(await sotaAtlas.getByTestId('research-sota-item').count()).toBeGreaterThanOrEqual(6);

    // Restore Pillar 09 so mobile re-open assertion stays deterministic
    await page.getByTestId('research-pillar-09').click();
    await expect(page.getByTestId('mml-intro-drawer-pillar-09')).toBeVisible();

    await page.getByTestId('research-drawer-close').click();
    await expect(page.getByTestId('research-drawer')).toHaveCount(0);

    // Verify Cmd+K & ResearchDrawer on mobile (390x844) in dark theme with zero overflow
    await page.setViewportSize({ width: 390, height: 844 });
    await page.getByTestId('theme-toggle').click();
    await expect(page.locator('html')).toHaveAttribute('data-theme', 'research-dark');

    await page.getByTestId('cmdk-trigger').click();
    await expect(page.getByTestId('cmdk-dialog')).toBeVisible();
    let overflow = await page.evaluate(() => ({
      scrollWidth: document.documentElement.scrollWidth,
      clientWidth: document.documentElement.clientWidth,
    }));
    expect(overflow.scrollWidth).toBeLessThanOrEqual(overflow.clientWidth);
    await page.getByTestId('cmdk-close').click();
    await expect(page.getByTestId('cmdk-dialog')).toHaveCount(0);

    await page.getByTestId('research-drawer-trigger').click();
    await expect(page.getByTestId('research-drawer')).toBeVisible();
    await expect(page.getByTestId('mml-intro-drawer-pillar-09')).toBeVisible();
    const mobileAtlas = page.getByTestId('research-sota-atlas');
    await expect(mobileAtlas).toBeVisible();
    if ((await mobileAtlas.getAttribute('open')) === null) {
      await mobileAtlas.locator('summary').first().click();
    }
    await expect(mobileAtlas).toHaveAttribute('open', '');
    await expect(mobileAtlas.getByTestId('research-sota-item').first()).toBeVisible();
    overflow = await page.evaluate(() => ({
      scrollWidth: document.documentElement.scrollWidth,
      clientWidth: document.documentElement.clientWidth,
    }));
    expect(overflow.scrollWidth).toBeLessThanOrEqual(overflow.clientWidth);
    await page.getByTestId('research-drawer-close').click();
    await expect(page.getByTestId('research-drawer')).toHaveCount(0);

    guards.assertClean();
  });

  test('/agentic: live ADR-005 3 presets (PASS, CALIBRATION_REQUIRED, GATED_BLOCKED), Offline SAFE_HOLD distillation & Lab 09 toy', async ({
    page,
  }) => {
    const guards = attachRuntimeGuards(page);
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.goto('/agentic', { waitUntil: 'domcontentloaded' });
    await expect(page.getByTestId('agentic-page')).toBeVisible();

    // Preset 1: Reflection Homography Pass (initial auto-run)
    await expect(page.getByTestId('agentic-search-gate-pill')).toHaveText('PASS');
    await expect(page.getByTestId('agentic-ast-safe')).toHaveText('AST SAFE');
    await expect(page.getByTestId('provenance-bundle-sha')).toHaveText(/^[0-9a-f]{64}$/);

    const inspector = page.getByRole('region', { name: 'Agentic Program Search Inspector' });
    await expect(inspector).toBeVisible();
    await expect(inspector.getByTestId('agentic-ast-badge')).toHaveText('AST SANDBOX PASS');
    await expect(inspector.getByTestId('agentic-gate-badge')).toHaveText('INVARIANT 4 PASS');
    const traceGroup = inspector.getByRole('group', { name: 'Program trace steps' });
    const traceButtons = traceGroup.locator('button');
    expect(await traceButtons.count()).toBeGreaterThanOrEqual(2);
    await traceButtons.nth(1).click();
    await expect(traceButtons.nth(1)).toHaveAttribute('aria-pressed', 'true');
    await expect(inspector.locator('li.sd-vis__code-line[data-active="true"]').first()).toBeVisible();

    // Preset 2: Single-View Scale Failure (Invariant 4 Block)
    await page.getByTestId('agentic-preset-scale-fail').click();
    await expect(page.getByTestId('agentic-search-gate-pill')).toHaveText('CALIBRATION_REQUIRED');
    await expect(page.getByTestId('agentic-gate-reason')).toContainText(
      'invariant4_metric_or_reprojection_breach',
    );
    await expect(inspector.getByTestId('agentic-ast-badge')).toHaveText('AST SANDBOX PASS');
    await expect(inspector.getByTestId('agentic-gate-badge')).toHaveText('CALIBRATION_REQUIRED');

    // Preset 3: Malicious Import (AST Sandbox Block)
    await page.getByTestId('agentic-preset-malicious-import').click();
    await expect(page.getByTestId('agentic-search-gate-pill')).toHaveText('GATED_BLOCKED');
    await expect(page.getByTestId('agentic-ast-safe')).toContainText('forbidden_import');
    await expect(inspector.getByTestId('agentic-ast-badge')).toContainText(/AST BLOCKED/);
    await expect(inspector.getByTestId('agentic-gate-badge')).toHaveText('GATED_BLOCKED');
    await expect(inspector.getByRole('alert')).toContainText('AST Sandbox Blocked');

    // Part B: Offline SAFE_HOLD Distillation Pass & Breach
    await expect(page.getByTestId('distill-online-badge')).toContainText(
      'online_50hz_agent_in_loop: false',
    );
    await page.getByTestId('distill-preset-pass').click();
    await expect(page.getByTestId('distill-gate-pill')).toHaveText('PASS');
    await expect(page.getByTestId('distill-approved-val')).toHaveText('APPROVED');
    await expect(page.getByTestId('distill-checkpoint-id')).toContainText('ckpt-distilled-');

    await page.getByTestId('distill-preset-breach').click();
    await expect(page.getByTestId('distill-gate-pill')).toHaveText('SAFE_HOLD');
    await expect(page.getByTestId('distill-approved-val')).toHaveText('REJECTED');

    // Part C: Interactive CVPR Zero-GPU Lab 09 Toy & 5-Rung Why-Ladder cards
    await expect(page.getByTestId('cvpr-lab-toys')).toBeVisible();
    const initialFixedEpe = await page.getByTestId('lab09-fixed-epe').textContent();
    await page.getByTestId('lab09-bias-slider').fill('30');
    await expect(page.getByTestId('lab09-fixed-epe')).not.toHaveText(initialFixedEpe ?? '');
    await expect(page.getByTestId('lab-why-ladder-cards').locator('li')).toHaveCount(5);

    guards.assertClean();
  });

  test('/agentic: Adaptive Geometric Surgeon & Skill Bank (ADR-007) 3-tier routing, Anti-Degradation Guard & SVG across desktop/mobile light/dark', async ({
    page,
  }) => {
    const configs = [
      { width: 1280, height: 800, dark: false },
      { width: 390, height: 844, dark: true },
    ];

    for (const cfg of configs) {
      await page.setViewportSize({ width: cfg.width, height: cfg.height });
      const guards = attachRuntimeGuards(page);

      await page.goto('/agentic');
      await expect(page.getByTestId('agentic-page')).toBeVisible();
      await expect(page.getByTestId('adaptive-surgeon-panel')).toBeVisible();

      if (cfg.dark) {
        const currentTheme = await page.evaluate(() => document.documentElement.dataset.theme);
        if (currentTheme !== 'research-dark') {
          await page.getByTestId('theme-toggle').click();
        }
        await expect(page.locator('html')).toHaveAttribute('data-theme', 'research-dark');
      } else {
        const currentTheme = await page.evaluate(() => document.documentElement.dataset.theme);
        if (currentTheme !== 'research-light') {
          await page.getByTestId('theme-toggle').click();
        }
        await expect(page.locator('html')).toHaveAttribute('data-theme', 'research-light');
      }

      // Tier 1: Routine Corridor -> FAST_RECOSPLAT (22 ms)
      await page.getByTestId('adaptive-scenario-routine').click();
      await expect(page.getByTestId('adaptive-scenario-routine')).toHaveAttribute(
        'aria-pressed',
        'true',
      );
      await expect(page.getByTestId('adaptive-tier-pill')).toHaveText('FAST_RECOSPLAT');
      await expect(page.getByTestId('adaptive-gate-pill')).toHaveText('PASS');
      await expect(page.getByTestId('adaptive-latency-pill')).toContainText('22 ms');
      await expect(page.getByTestId('adaptive-guard-alert')).toHaveCount(0);

      // Tier 2: Glass Reflection -> DISTILLED_SKILL_HIT (5.8x)
      await page.getByTestId('adaptive-scenario-glass').click();
      await expect(page.getByTestId('adaptive-scenario-glass')).toHaveAttribute(
        'aria-pressed',
        'true',
      );
      await expect(page.getByTestId('adaptive-tier-pill')).toHaveText('DISTILLED_SKILL_HIT');
      await expect(page.getByTestId('adaptive-gate-pill')).toHaveText('PASS');
      await expect(page.getByTestId('adaptive-surgeon-panel')).toContainText('SAM 3');
      await expect(page.getByTestId('adaptive-surgeon-panel')).toContainText('AllTracker');

      // Tier 3: Non-Overlapping Buildings -> AGENTIC_SURGEON_SYNTHESIS (2.8 deg vs 65.7 deg)
      await page.getByTestId('adaptive-scenario-nonoverlap').click();
      await expect(page.getByTestId('adaptive-scenario-nonoverlap')).toHaveAttribute(
        'aria-pressed',
        'true',
      );
      await expect(page.getByTestId('adaptive-tier-pill')).toHaveText('AGENTIC_SURGEON_SYNTHESIS');
      await expect(page.getByTestId('adaptive-gate-pill')).toHaveText('PASS');
      await expect(page.getByTestId('adaptive-surgeon-panel')).toContainText('65.70 → 2.80');

      // Anti-Degradation Guard: Single-View Metric Depth (HAMMER 0.96x)
      await page.getByTestId('adaptive-scenario-singleview').click();
      await expect(page.getByTestId('adaptive-scenario-singleview')).toHaveAttribute(
        'aria-pressed',
        'true',
      );
      await expect(page.getByTestId('adaptive-gate-pill')).toHaveText('CALIBRATION_REQUIRED');
      await expect(page.getByTestId('adaptive-guard-badge')).toContainText('BASELINE PRESERVED');
      await expect(page.getByTestId('adaptive-guard-alert')).toBeVisible();
      await expect(page.getByTestId('adaptive-guard-alert')).toContainText(
        'baseline_preserved: true',
      );
      await expect(page.getByTestId('adaptive-guard-alert')).toContainText('CALIBRATION_REQUIRED');

      // Bespoke token-styled Cross-Task Composition SVG
      const compSvg = page.getByTestId('adaptive-composition-svg');
      await expect(compSvg).toBeVisible();
      const svgBox = await compSvg.boundingBox();
      expect(svgBox && svgBox.width > 0 && svgBox.height > 0).toBe(true);
      await expect(compSvg).toContainText('GeoCalib');
      await expect(compSvg).toContainText('99%');
      await expect(compSvg).toContainText('FoundationStereo');
      await expect(compSvg).toContainText('100%');
      await expect(compSvg).toContainText('AllTracker');
      await expect(compSvg).toContainText('57%');
      await expect(compSvg).toContainText('MediaPipe');
      await expect(compSvg).toContainText('84%');

      // Live Cross-Task Skill Bank listing
      const skillList = page.getByTestId('adaptive-skill-bank-list');
      await expect(skillList).toBeVisible();
      expect(await skillList.locator('li').count()).toBeGreaterThanOrEqual(4);
      await expect(skillList).toContainText('glass_reflection');
      await expect(skillList).toContainText('non_overlapping_views');
      await expect(skillList).toContainText('sparse_view_synthesis');
      await expect(skillList).toContainText('egocentric_2d_tracking');

      // Zero horizontal overflow
      const hasOverflow = await page.evaluate(
        () => document.documentElement.scrollWidth > document.documentElement.clientWidth,
      );
      expect(hasOverflow).toBe(false);

      guards.assertClean();
    }
  });
});

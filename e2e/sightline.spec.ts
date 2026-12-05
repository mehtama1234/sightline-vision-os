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
] as const;

const VIEWPORTS = [
  { name: 'desktop', width: 1280, height: 800 },
  { name: 'mobile', width: 390, height: 844 },
] as const;

const THEMES = ['research-light', 'research-dark'] as const;

test.describe('Sightline Vision OS — Route, Viewport, and Theme Matrix', () => {
  for (const viewport of VIEWPORTS) {
    for (const theme of THEMES) {
      test(`all 8 routes (7 products + Flywheel) render cleanly on ${viewport.name} (${viewport.width}x${viewport.height}) in ${theme}`, async ({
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

    guards.assertClean();
  });
});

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
  { path: '/spatial', testId: 'spatial-page', readySelector: '[data-testid="splat-gate-pill"]' },
  { path: '/studio', testId: 'studio-page', readySelector: '[data-testid="studio-c2pa-pill"]' },
  {
    path: '/verify',
    testId: 'verify-page',
    readySelector: '[data-testid="verify-claim-list"] li',
  },
  {
    path: '/reflex',
    testId: 'reflex-page',
    readySelector: '[data-testid="reflex-safety-pill"]',
  },
  { path: '/edge', testId: 'edge-page', readySelector: '[data-testid="sensor-tta-pill"]' },
] as const;

const VIEWPORTS = [
  { name: 'desktop', width: 1280, height: 800 },
  { name: 'mobile', width: 390, height: 844 },
] as const;

const THEMES = ['research-light', 'research-dark'] as const;

test.describe('Sightline Vision OS — Route, Viewport, and Theme Matrix', () => {
  for (const viewport of VIEWPORTS) {
    for (const theme of THEMES) {
      test(`all 5 routes render cleanly on ${viewport.name} (${viewport.width}x${viewport.height}) in ${theme}`, async ({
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

    const guideGroup = page.getByRole('group', { name: 'Spatial Control Guide Locks' });
    const firstGuideBtn = guideGroup.locator('button').first();
    await expect(firstGuideBtn).toBeVisible();

    const initialPressed = await firstGuideBtn.getAttribute('aria-pressed');
    await firstGuideBtn.click();
    const updatedPressed = await firstGuideBtn.getAttribute('aria-pressed');
    expect(updatedPressed).not.toBe(initialPressed);

    guards.assertClean();
  });

  test('/verify: live POST /v1/verify/query SSE renders both SWAP-TEST PASS and BLOCKED: PRIOR HALLUCINATION claims', async ({
    page,
  }) => {
    const guards = attachRuntimeGuards(page);
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.goto('/verify', { waitUntil: 'domcontentloaded' });

    const canvas = page.getByRole('region', {
      name: 'CoordEvidenceCanvas Pixel Grounding Inspector',
    });
    await expect(canvas).toContainText(/SWAP-TEST PASS/i);
    await expect(canvas).toContainText(/BLOCKED: PRIOR HALLUCINATION/i);

    const claimList = page.getByTestId('verify-claim-list');
    await expect(claimList).toContainText('SWAP-TEST PASS');
    await expect(claimList).toContainText('BLOCKED: PRIOR HALLUCINATION');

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
});

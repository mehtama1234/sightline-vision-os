import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';

const API = 'http://127.0.0.1:8000';
const SPATIAL_SHA = '45724fb388c0f04928debe373d754b4101762f8fd91dd5916def67188d39e8d2';

/** Smallest rendered font size (px) of the <text> nodes inside an SVG, given its scale. */
async function minRenderedLabelPx(page: Page, selector: string): Promise<number> {
  return page.locator(selector).first().evaluate((svg) => {
    const el = svg as SVGSVGElement;
    const scale = el.getBoundingClientRect().width / el.viewBox.baseVal.width;
    const sizes = Array.from(el.querySelectorAll('g.lbl text')).map(
      (t) => Number(t.getAttribute('font-size')) * scale,
    );
    return sizes.length ? Math.min(...sizes) : Infinity;
  });
}

async function expectNoAxeViolations(page: Page, state: string) {
  const results = await new AxeBuilder({ page })
    .include('[data-testid="guide-root"]')
    .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'])
    .analyze();
  const findings = results.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(' ')).join(', ')}`);
  expect(findings, `axe violations in ${state}`).toEqual([]);
}

interface RuntimeGuardOptions {
  allowStatuses?: number[];
}

function attachRuntimeGuards(page: Page, options: RuntimeGuardOptions = {}) {
  const allowStatuses = new Set(options.allowStatuses ?? []);
  const consoleErrors: string[] = [];
  const pageErrors: string[] = [];
  const failedRequests: string[] = [];
  const badResponses: string[] = [];

  page.on('console', (msg) => {
    if (msg.type() === 'error') {
      const text = msg.text();
      if (allowStatuses.size > 0 && /status of 503|503/.test(text)) {
        return;
      }
      consoleErrors.push(text);
    }
  });
  page.on('pageerror', (err) => {
    pageErrors.push(err.message);
  });
  page.on('requestfailed', (req) => {
    const errText = req.failure()?.errorText ?? 'unknown';
    if (errText.includes('ERR_ABORTED')) return;
    failedRequests.push(`${req.method()} ${req.url()} (${errText})`);
  });
  page.on('response', (res) => {
    if (res.status() >= 400 && !allowStatuses.has(res.status())) {
      badResponses.push(`${res.status()} ${res.url()}`);
    }
  });

  return {
    assertClean() {
      expect(consoleErrors, `console.error: ${consoleErrors.join(' | ')}`).toEqual([]);
      expect(pageErrors, `pageerror: ${pageErrors.join(' | ')}`).toEqual([]);
      expect(failedRequests, `requestfailed: ${failedRequests.join(' | ')}`).toEqual([]);
      expect(badResponses, `HTTP >= 400: ${badResponses.join(' | ')}`).toEqual([]);
    },
  };
}

const GUIDE_MATRIX_ROUTES = ['/guide', '/guide/how', '/guide/evidence', '/guide/board', '/guide/deck'] as const;
const GUIDE_VIEWPORTS = [
  { name: 'desktop', width: 1280, height: 800 },
  { name: 'mobile', width: 390, height: 844 },
] as const;
const GUIDE_THEMES = ['research-light', 'research-dark'] as const;

test.describe('scale-model routes', () => {
  test.beforeEach(async ({ page }) => {
    await page.emulateMedia({ reducedMotion: 'reduce' });
  });

  test('home: model leaders never cross faces, labels >= 13px, explode toggle', async ({ page }) => {
    const guards = attachRuntimeGuards(page);
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto('/guide');
    const model = page.getByTestId('guide-model-desktop');
    await expect(model).toBeVisible();
    await expect(model).toHaveAttribute('data-cross', '0');
    expect(await minRenderedLabelPx(page, '[data-testid="guide-model-desktop"]')).toBeGreaterThanOrEqual(12.99);
    await expect(model.locator('g.part.focus[data-part="gate"]')).toHaveCount(1);

    const toggle = page.getByTestId('guide-explode-toggle');
    await toggle.click();
    await expect(toggle).toHaveAttribute('aria-pressed', 'true');
    await expect(toggle).toContainText('exploded');
    await expect(model).toHaveAttribute('data-cross', '0');
    expect(await minRenderedLabelPx(page, '[data-testid="guide-model-desktop"]')).toBeGreaterThanOrEqual(12.99);
    await expect(page.getByTestId('guide-ghost-learning')).toBeVisible();
    await expectNoAxeViolations(page, 'home desktop');
    guards.assertClean();
  });

  test('home on a phone: overview plus a 2x detail crop of the focus part', async ({ page }) => {
    const guards = attachRuntimeGuards(page);
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto('/guide');
    const crop = page.getByTestId('guide-model-crop');
    await expect(crop).toBeVisible();
    await expect(page.getByTestId('guide-model-desktop')).toBeHidden();
    await expect(crop).toHaveAttribute('data-cross', '0');
    expect(await minRenderedLabelPx(page, '[data-testid="guide-model-crop"]')).toBeGreaterThanOrEqual(12.99);
    const noHorizontalScroll = await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth);
    expect(noHorizontalScroll).toBe(true);
    await page.getByTestId('guide-menu-btn').click();
    await expect(page.getByTestId('guide-nav-board')).toBeVisible();
    guards.assertClean();
  });

  test('how it works: each step turns its part rust', async ({ page }) => {
    const guards = attachRuntimeGuards(page);
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto('/guide/how');
    const expected = ['ingest', 'dag', 'workers', 'gate', 'bundle', 'review'];
    for (let i = 0; i < expected.length; i += 1) {
      await page.getByTestId(`guide-step-${i + 1}`).click();
      await expect(page.getByTestId(`guide-step-${i + 1}`)).toHaveAttribute('aria-expanded', 'true');
      const model = page.getByTestId('guide-model-desktop');
      await expect(model.locator(`g.part.focus[data-part="${expected[i]}"]`)).toHaveCount(1);
      await expect(model).toHaveAttribute('data-cross', '0');
    }
    await expect(page.getByTestId('guide-how-part')).toHaveText('Meaning review desk');
    await page.getByTestId('guide-step-4').focus();
    await page.keyboard.press('Enter');
    await expect(page.getByText('packages/orchestrator/dag.py:96-98', { exact: false })).toBeVisible();
    guards.assertClean();
  });

  test('evidence: a row shows its value, source and note', async ({ page }) => {
    const guards = attachRuntimeGuards(page);
    await page.goto('/guide/evidence');
    await page.getByTestId('guide-claim-C-17').click();
    const ins = page.getByTestId('guide-inspector');
    await expect(ins).toContainText('docs/vision/SECURITY-AND-RECOVERY.md:94');
    await expect(page.getByTestId('guide-corrected').locator('li')).toHaveCount(5);
    await expectNoAxeViolations(page, 'evidence');
    guards.assertClean();
  });

  test('gate board: loading skeleton, then populated from GET /v1/runs and a run detail', async ({ page, request }) => {
    const guards = attachRuntimeGuards(page);
    const created = await request.post(`${API}/v1/spatial/reconstruct`, {
      data: { asset_sha256: SPATIAL_SHA, view_count: 24, enable_sam2_segments: true },
    });
    expect(created.ok()).toBe(true);

    let release: () => void = () => undefined;
    const gate = new Promise<void>((r) => {
      release = r;
    });
    await page.route('**/v1/runs?*', async (route) => {
      await gate;
      await route.continue();
    });
    await page.goto('/guide/board');
    await expect(page.getByTestId('guide-board-loading')).toBeVisible();
    await expect(page.getByTestId('guide-board')).toHaveAttribute('aria-busy', 'true');
    release();

    await expect(page.getByTestId('guide-runs-table')).toBeVisible();
    await expect(page.getByTestId('guide-board')).toHaveAttribute('data-state', 'populated');
    await expect(page.getByTestId('guide-kpi-worker')).toHaveText('mock');
    await expect(page.getByTestId('guide-ghost-limits-kpi')).toBeVisible();

    await page.getByTestId('guide-run-row').first().click();
    const detail = page.getByTestId('guide-run-detail');
    await expect(detail.getByTestId('guide-checks-table')).toBeVisible();
    await expect(detail).toContainText('reprojection_error_px');
    await expect(detail.getByTestId('guide-ghost-limit').first()).toContainText('packages/core/invariants.py:23');
    await expectNoAxeViolations(page, 'gate board populated');

    await page.getByTestId('guide-board-search').fill('no-such-run-xyz');
    await expect(page.getByTestId('guide-board-nomatch')).toBeVisible();
    guards.assertClean();
  });

  test('gate board: error state recovers with Retry', async ({ page }) => {
    const guards = attachRuntimeGuards(page, { allowStatuses: [503] });
    let fail = true;
    await page.route('**/v1/runs?*', (route) =>
      fail ? route.fulfill({ status: 503, body: 'down for test' }) : route.continue(),
    );
    await page.goto('/guide/board');
    const err = page.getByTestId('guide-board-error');
    await expect(err).toBeVisible({ timeout: 20_000 });
    await expect(err).toContainText('API 503');
    fail = false;
    await page.getByTestId('guide-board-error-retry').click();
    await expect(page.getByTestId('guide-board')).toHaveAttribute('data-state', /populated|empty/);
    guards.assertClean();
  });

  test('gate board: empty state offers to start a real run', async ({ page }) => {
    const guards = attachRuntimeGuards(page);
    let empty = true;
    await page.route('**/v1/runs?*', (route) =>
      empty ? route.fulfill({ status: 200, contentType: 'application/json', body: '{"runs":[],"total":0}' }) : route.continue(),
    );
    await page.goto('/guide/board');
    await expect(page.getByTestId('guide-board-empty')).toBeVisible();
    empty = false;
    await page.getByTestId('guide-start-run').click();
    await expect(page.getByTestId('guide-runs-table')).toBeVisible();
    await expect(page.getByTestId('guide-run-detail')).toBeVisible();
    guards.assertClean();
  });

  test('deck: arrow keys, 16:9 stage, phone slide text, full screen', async ({ page }) => {
    const guards = attachRuntimeGuards(page);
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto('/guide/deck');
    const count = page.getByTestId('guide-deck-count');
    await expect(count).toHaveText('1 / 5');
    await page.keyboard.press('ArrowRight');
    await expect(count).toHaveText('2 / 5');
    await page.keyboard.press('ArrowLeft');
    await expect(count).toHaveText('1 / 5');
    const box = await page.getByTestId('guide-deck-stage').boundingBox();
    expect(box).not.toBeNull();
    expect(Math.abs((box!.width / box!.height) - 16 / 9)).toBeLessThan(0.01);
    await page.getByTestId('guide-deck-full').click();
    await expect(page.getByTestId('guide-deck-full')).toHaveAttribute('aria-pressed', 'true');
    await page.keyboard.press('Escape');
    await expect(page.getByTestId('guide-deck-full')).toHaveAttribute('aria-pressed', 'false');

    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto('/guide/deck#s4');
    await expect(count).toHaveText('4 / 5');
    await expect(page.getByTestId('guide-deck-notes')).toBeVisible();
    await expect(page.getByTestId('guide-deck-notes')).toContainText('What is not proven');
    guards.assertClean();
  });

  test('unknown Guide path shows the ghost 404 and Studio routes are untouched', async ({ page }) => {
    const guards = attachRuntimeGuards(page);
    await page.goto('/guide/nope');
    await expect(page.getByTestId('guide-notfound')).toBeVisible();
    await page.goto('/spatial');
    await expect(page.getByTestId('spatial-page')).toBeVisible();
    await expect(page.getByTestId('guide-root')).toHaveCount(0);
    guards.assertClean();
  });

  for (const viewport of GUIDE_VIEWPORTS) {
    for (const theme of GUIDE_THEMES) {
      test(`Guide matrix: all 5 routes render cleanly on ${viewport.name} (${viewport.width}x${viewport.height}) in ${theme}`, async ({
        page,
      }) => {
        const guards = attachRuntimeGuards(page);
        await page.setViewportSize({ width: viewport.width, height: viewport.height });

        for (const route of GUIDE_MATRIX_ROUTES) {
          await test.step(`${route} (${viewport.name}, ${theme})`, async () => {
            await page.goto(route, { waitUntil: 'domcontentloaded' });
            await page.evaluate((t) => {
              document.documentElement.dataset.theme = t;
            }, theme);
            await expect(page.getByTestId('guide-root')).toBeVisible();
            const overflow = await page.evaluate(() => ({
              scrollWidth: document.documentElement.scrollWidth,
              clientWidth: document.documentElement.clientWidth,
            }));
            expect(
              overflow.scrollWidth,
              `Horizontal overflow on ${route} (${viewport.name}, ${theme}): ${overflow.scrollWidth} > ${overflow.clientWidth}`,
            ).toBeLessThanOrEqual(overflow.clientWidth);
            guards.assertClean();
          });
        }
      });
    }
  }
});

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
    .include('[data-testid="s2s-root"]')
    .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'])
    .analyze();
  const findings = results.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(' ')).join(', ')}`);
  expect(findings, `axe violations in ${state}`).toEqual([]);
}

test.describe('S2S scale-model routes', () => {
  test.beforeEach(async ({ page }) => {
    await page.emulateMedia({ reducedMotion: 'reduce' });
  });

  test('home: model leaders never cross faces, labels >= 13px, explode toggle', async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto('/s2s');
    const model = page.getByTestId('s2s-model-desktop');
    await expect(model).toBeVisible();
    await expect(model).toHaveAttribute('data-cross', '0');
    expect(await minRenderedLabelPx(page, '[data-testid="s2s-model-desktop"]')).toBeGreaterThanOrEqual(12.99);
    await expect(model.locator('g.part.focus[data-part="gate"]')).toHaveCount(1);

    const toggle = page.getByTestId('s2s-explode-toggle');
    await toggle.click();
    await expect(toggle).toHaveAttribute('aria-pressed', 'true');
    await expect(toggle).toContainText('exploded');
    await expect(model).toHaveAttribute('data-cross', '0');
    expect(await minRenderedLabelPx(page, '[data-testid="s2s-model-desktop"]')).toBeGreaterThanOrEqual(12.99);
    await expect(page.getByTestId('s2s-ghost-learning')).toBeVisible();
    await expectNoAxeViolations(page, 'home desktop');
  });

  test('home on a phone: overview plus a 2x detail crop of the focus part', async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto('/s2s');
    const crop = page.getByTestId('s2s-model-crop');
    await expect(crop).toBeVisible();
    await expect(page.getByTestId('s2s-model-desktop')).toBeHidden();
    await expect(crop).toHaveAttribute('data-cross', '0');
    expect(await minRenderedLabelPx(page, '[data-testid="s2s-model-crop"]')).toBeGreaterThanOrEqual(12.99);
    const noHorizontalScroll = await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth);
    expect(noHorizontalScroll).toBe(true);
    await page.getByTestId('s2s-menu-btn').click();
    await expect(page.getByTestId('s2s-nav-board')).toBeVisible();
  });

  test('how it works: each step turns its part rust', async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto('/s2s/how');
    const expected = ['ingest', 'dag', 'workers', 'gate', 'bundle', 'review'];
    for (let i = 0; i < expected.length; i += 1) {
      await page.getByTestId(`s2s-step-${i + 1}`).click();
      await expect(page.getByTestId(`s2s-step-${i + 1}`)).toHaveAttribute('aria-expanded', 'true');
      const model = page.getByTestId('s2s-model-desktop');
      await expect(model.locator(`g.part.focus[data-part="${expected[i]}"]`)).toHaveCount(1);
      await expect(model).toHaveAttribute('data-cross', '0');
    }
    await expect(page.getByTestId('s2s-how-part')).toHaveText('Meaning review desk');
    await page.getByTestId('s2s-step-4').focus();
    await page.keyboard.press('Enter');
    await expect(page.getByText('packages/orchestrator/dag.py:96-98', { exact: false })).toBeVisible();
  });

  test('evidence: a row shows its value, source and note', async ({ page }) => {
    await page.goto('/s2s/evidence');
    await page.getByTestId('s2s-claim-C-17').click();
    const ins = page.getByTestId('s2s-inspector');
    await expect(ins).toContainText('docs/vision/SECURITY-AND-RECOVERY.md:94');
    await expect(page.getByTestId('s2s-corrected').locator('li')).toHaveCount(5);
    await expectNoAxeViolations(page, 'evidence');
  });

  test('gate board: loading skeleton, then populated from GET /v1/runs and a run detail', async ({ page, request }) => {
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
    await page.goto('/s2s/board');
    await expect(page.getByTestId('s2s-board-loading')).toBeVisible();
    await expect(page.getByTestId('s2s-board')).toHaveAttribute('aria-busy', 'true');
    release();

    await expect(page.getByTestId('s2s-runs-table')).toBeVisible();
    await expect(page.getByTestId('s2s-board')).toHaveAttribute('data-state', 'populated');
    await expect(page.getByTestId('s2s-kpi-worker')).toHaveText('mock');
    await expect(page.getByTestId('s2s-ghost-limits-kpi')).toBeVisible();

    await page.getByTestId('s2s-run-row').first().click();
    const detail = page.getByTestId('s2s-run-detail');
    await expect(detail.getByTestId('s2s-checks-table')).toBeVisible();
    await expect(detail).toContainText('reprojection_error_px');
    await expect(detail.getByTestId('s2s-ghost-limit').first()).toContainText('packages/core/invariants.py:23');
    await expectNoAxeViolations(page, 'gate board populated');

    await page.getByTestId('s2s-board-search').fill('no-such-run-xyz');
    await expect(page.getByTestId('s2s-board-nomatch')).toBeVisible();
  });

  test('gate board: error state recovers with Retry', async ({ page }) => {
    let fail = true;
    await page.route('**/v1/runs?*', (route) =>
      fail ? route.fulfill({ status: 503, body: 'down for test' }) : route.continue(),
    );
    await page.goto('/s2s/board');
    const err = page.getByTestId('s2s-board-error');
    await expect(err).toBeVisible({ timeout: 20_000 });
    await expect(err).toContainText('API 503');
    fail = false;
    await page.getByTestId('s2s-board-error-retry').click();
    await expect(page.getByTestId('s2s-board')).toHaveAttribute('data-state', /populated|empty/);
  });

  test('gate board: empty state offers to start a real run', async ({ page }) => {
    let empty = true;
    await page.route('**/v1/runs?*', (route) =>
      empty ? route.fulfill({ status: 200, contentType: 'application/json', body: '{"runs":[],"total":0}' }) : route.continue(),
    );
    await page.goto('/s2s/board');
    await expect(page.getByTestId('s2s-board-empty')).toBeVisible();
    empty = false;
    await page.getByTestId('s2s-start-run').click();
    await expect(page.getByTestId('s2s-runs-table')).toBeVisible();
    await expect(page.getByTestId('s2s-run-detail')).toBeVisible();
  });

  test('deck: arrow keys, 16:9 stage, phone slide text, full screen', async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto('/s2s/deck');
    const count = page.getByTestId('s2s-deck-count');
    await expect(count).toHaveText('1 / 5');
    await page.keyboard.press('ArrowRight');
    await expect(count).toHaveText('2 / 5');
    await page.keyboard.press('ArrowLeft');
    await expect(count).toHaveText('1 / 5');
    const box = await page.getByTestId('s2s-deck-stage').boundingBox();
    expect(box).not.toBeNull();
    expect(Math.abs((box!.width / box!.height) - 16 / 9)).toBeLessThan(0.01);
    await page.getByTestId('s2s-deck-full').click();
    await expect(page.getByTestId('s2s-deck-full')).toHaveAttribute('aria-pressed', 'true');
    await page.keyboard.press('Escape');
    await expect(page.getByTestId('s2s-deck-full')).toHaveAttribute('aria-pressed', 'false');

    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto('/s2s/deck#s4');
    await expect(count).toHaveText('4 / 5');
    await expect(page.getByTestId('s2s-deck-notes')).toBeVisible();
    await expect(page.getByTestId('s2s-deck-notes')).toContainText('What is not proven');
  });

  test('unknown S2S path shows the ghost 404 and Studio routes are untouched', async ({ page }) => {
    await page.goto('/s2s/nope');
    await expect(page.getByTestId('s2s-notfound')).toBeVisible();
    await page.goto('/spatial');
    await expect(page.getByTestId('spatial-page')).toBeVisible();
    await expect(page.getByTestId('s2s-root')).toHaveCount(0);
  });
});

import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';

const ROUTES = [
  { path: '/spatial', ready: '[data-testid="splat-gate-pill"]' },
  { path: '/studio', ready: '[data-testid="studio-c2pa-pill"]' },
  { path: '/verify', ready: '[data-testid="verify-claim-list"] li' },
  { path: '/reflex', ready: '[data-testid="reflex-safety-pill"]' },
  { path: '/edge', ready: '[data-testid="sensor-tta-pill"]' },
  { path: '/shield', ready: '[data-testid="shield-verdict-pill"]' },
  { path: '/atlas', ready: '[data-testid="atlas-gate-pill"]' },
  { path: '/flywheel', ready: '[data-testid="flywheel-stage-verify"]' },
  { path: '/agentic', ready: '[data-testid="agentic-search-gate-pill"]' },
] as const;

const VIEWPORTS = [
  { name: 'desktop', width: 1280, height: 800 },
  { name: 'mobile', width: 390, height: 844 },
] as const;

const THEMES = ['research-light', 'research-dark'] as const;

async function assertNoUnlistedAxeFindings(page: Page, state: string) {
  const results = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa', 'best-practice'])
    .analyze();

  const findings = results.violations.flatMap((violation) =>
    violation.nodes.map((node) => ({
      id: violation.id,
      target: node.target.join(' '),
      html: node.html,
      summary: node.failureSummary ?? '',
    })),
  );
  // Known upstream @mehtama1234/signal-desk-ui@0.4.0 CoordEvidenceCanvas button
  // (<button class="sd-vis__btn" aria-label="Reset zoom">100%</button>) — external package.
  const unexpected = findings.filter(
    (f) =>
      !(
        f.id === 'label-content-name-mismatch' &&
        f.target === 'button[aria-label="Reset zoom"]' &&
        f.html.includes('sd-vis__btn')
      ),
  );

  expect(
    unexpected,
    `Unlisted axe violations in ${state}: ${JSON.stringify(unexpected, null, 2)}`,
  ).toEqual([]);
}

test.describe('Sightline consumer accessibility matrix', () => {
  for (const viewport of VIEWPORTS) {
    for (const theme of THEMES) {
      test(`${viewport.name} ${viewport.width}x${viewport.height} ${theme}`, async ({ page }) => {
        test.setTimeout(90_000);
        const consoleErrors: string[] = [];
        const pageErrors: string[] = [];
        page.on('console', (msg) => {
          if (msg.type() === 'error') consoleErrors.push(msg.text());
        });
        page.on('pageerror', (err) => {
          pageErrors.push(err.message);
        });

        await page.emulateMedia({ reducedMotion: 'reduce' });
        await page.setViewportSize({ width: viewport.width, height: viewport.height });
        await page.goto('/spatial', { waitUntil: 'domcontentloaded' });
        await expect(page.getByTestId('spatial-page')).toBeVisible();

        if (theme === 'research-dark') {
          await page.getByTestId('theme-toggle').click();
        }

        for (const route of ROUTES) {
          await page.getByTestId(`nav-${route.path.slice(1)}`).click();
          await expect(page).toHaveURL(new RegExp(`${route.path}$`));
          await expect(page.locator(route.ready).first()).toBeVisible();
          await expect(page.locator('html')).toHaveAttribute('data-theme', theme);
          await page.waitForTimeout(100);
          await assertNoUnlistedAxeFindings(page, `${route.path} ${viewport.name} ${theme}`);
        }

        // Check Cmd+K Command Palette accessibility
        await page.getByTestId('cmdk-trigger').click();
        await expect(page.getByTestId('cmdk-dialog')).toBeVisible();
        await assertNoUnlistedAxeFindings(page, `cmdk palette ${viewport.name} ${theme}`);
        await page.getByTestId('cmdk-close').click();

        // Check CVPR 2026 9-Pillar Research Drawer accessibility (including expanded SOTA Atlas)
        await page.getByTestId('research-drawer-trigger').click();
        await expect(page.getByTestId('research-drawer')).toBeVisible();
        const sotaAtlas = page.getByTestId('research-sota-atlas');
        await expect(sotaAtlas).toBeVisible();
        if ((await sotaAtlas.getAttribute('open')) === null) {
          await sotaAtlas.locator('summary').first().click();
        }
        await expect(sotaAtlas.getByTestId('research-sota-item').first()).toBeVisible();
        await assertNoUnlistedAxeFindings(page, `research drawer ${viewport.name} ${theme}`);
        await page.getByTestId('research-drawer-close').click();

        if (viewport.name === 'mobile') {
          await page.getByTestId('mobile-inspector-toggle').click();
          await expect(page.getByTestId('right-inspector')).toHaveClass(/sl-inspector--open/);
          await assertNoUnlistedAxeFindings(page, `mobile inspector ${theme}`);
        }

        expect(consoleErrors, `console.error: ${consoleErrors.join(' | ')}`).toEqual([]);
        expect(pageErrors, `pageerror: ${pageErrors.join(' | ')}`).toEqual([]);
      });
    }
  }
});

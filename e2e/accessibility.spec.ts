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
] as const;

const VIEWPORTS = [
  { name: 'desktop', width: 1280, height: 800 },
  { name: 'mobile', width: 390, height: 844 },
] as const;

const THEMES = ['research-light', 'research-dark'] as const;

// These are narrowly pinned to the two open findings in Signal Desk 0.3.0:
// its scrollable evidence JSON lacks keyboard focus, and the reset control's
// accessible name does not include its visible "100%" label. Any new rule or
// target fails this consumer audit.
function isKnownUpstreamFinding(finding: {
  id: string;
  target: string;
  html: string;
}): boolean {
  if (
    finding.id === 'scrollable-region-focusable' &&
    finding.target === 'pre' &&
    finding.html.includes('data-testid="provenance-json-preview"')
  ) {
    return true;
  }
  return (
    finding.id === 'label-content-name-mismatch' &&
    finding.target === 'button[aria-label="Reset zoom"]' &&
    finding.html.includes('aria-label="Reset zoom"') &&
    finding.html.includes('100%')
  );
}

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
  const unexpected = findings.filter((finding) => !isKnownUpstreamFinding(finding));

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

        if (viewport.name === 'mobile') {
          await page.getByTestId('mobile-inspector-toggle').click();
          await expect(page.getByTestId('right-inspector')).toHaveClass(/sl-inspector--open/);
          await assertNoUnlistedAxeFindings(page, `mobile inspector ${theme}`);
        }
      });
    }
  }
});

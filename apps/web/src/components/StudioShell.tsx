import React, { Suspense, lazy, useMemo, useState } from 'react';
import { NavLink, Outlet, useLocation } from 'react-router-dom';
import { useMutation, useQuery } from '@tanstack/react-query';
import { ProvenanceDrawer } from '@mehtama1234/signal-desk-ui/vision';
import { fetchHealth, fetchResearchTrace, registerAsset } from '../api/client';
import { adaptWhyLadder } from '../api/adapters';
import type { GateStatus, MediaType, ProductName } from '../api/types';
import { useStudioStore } from '../store/useStudioStore';
import { CommandPaletteModal } from './CommandPaletteModal';
import { AssetDropzone } from './AssetDropzone';

const ResearchDrawer = lazy(() => import('./ResearchDrawer'));

const NAV_ITEMS: Array<{ to: string; navId: string; label: string; desc: string }> = [
  { to: '/spatial', navId: 'spatial', label: 'Spatial', desc: 'Feed-forward 3DGS + SAM 2' },
  { to: '/studio', navId: 'studio', label: 'Studio', desc: '4-Step Flow + Control Graph' },
  { to: '/verify', navId: 'verify', label: 'Verify', desc: 'Coordinate-Pinned VLM SSE' },
  { to: '/reflex', navId: 'reflex', label: 'Reflex', desc: '50 Hz Telemetry + SAFE_HOLD' },
  { to: '/edge', navId: 'edge', label: 'Edge', desc: 'Non-RGB TTA + INT4 Guard' },
  { to: '/shield', navId: 'shield', label: 'Shield', desc: 'Prompt-Injection Firewall' },
  { to: '/atlas', navId: 'atlas', label: 'Atlas', desc: 'Earth Obs & Instrument AI' },
  { to: '/flywheel', navId: 'flywheel', label: 'Flywheel', desc: 'Spatial → Reflex → Shield → Verify' },
  { to: '/agentic', navId: 'agentic', label: 'Agentic ADR-005', desc: 'AST Search + SAFE_HOLD + Lab 09' },
  { to: '/conference', navId: 'conference', label: 'Conference 2026', desc: '12-Slide Keynote · Whitepaper · 10-Unit Course' },
];

const DEFAULT_WHY_LADDER = {
  whatChanged: 'Loading pinned CVPR 2026 research trace from /v1/research/trace...',
  whyItHelps: 'Fetching verified causal mechanism from primary corpus.',
  whyThatMatters: 'Linking product gate to its fundamental limit.',
  simplePicture: 'Awaiting live API trace response.',
  disproofTest: 'Verify GET /v1/research/trace/{product} returns HTTP 200.',
};

function gateStatusPillClass(status: GateStatus): string {
  if (status === 'PASS') return 'sd-pill sd-pill--ok';
  if (status === 'CALIBRATION_REQUIRED') return 'sd-pill sd-pill--warn';
  return 'sd-pill sd-pill--danger';
}

function getActiveProduct(pathname: string, bundleProduct?: ProductName): ProductName {
  if (pathname.startsWith('/studio')) return 'studio';
  if (pathname.startsWith('/verify')) return 'verify';
  if (pathname.startsWith('/reflex')) return 'reflex';
  if (pathname.startsWith('/edge')) return 'edge';
  if (pathname.startsWith('/shield')) return 'shield';
  if (pathname.startsWith('/atlas')) return 'atlas';
  if (pathname.startsWith('/flywheel') || pathname.startsWith('/agentic')) {
    return bundleProduct ?? 'spatial';
  }
  return 'spatial';
}

function deterministicHex64(seed: string): string {
  let h1 = 0x811c9dc5;
  let h2 = 0x01000193;
  for (let i = 0; i < seed.length; i += 1) {
    const c = seed.charCodeAt(i);
    h1 = Math.imul(h1 ^ c, 0x01000193) >>> 0;
    h2 = Math.imul(h2 ^ (c + i), 0x85ebca6b) >>> 0;
  }
  const base =
    h1.toString(16).padStart(8, '0') +
    h2.toString(16).padStart(8, '0') +
    ((h1 ^ h2) >>> 0).toString(16).padStart(8, '0') +
    ((h1 + h2) >>> 0).toString(16).padStart(8, '0');
  return (base + base).slice(0, 64);
}

export const StudioShell: React.FC = () => {
  const location = useLocation();

  const {
    theme,
    toggleTheme,
    inspectorOpen,
    setInspectorOpen,
    inspectorTab,
    setInspectorTab,
    setCmdkOpen,
    researchDrawerOpen,
    setResearchDrawerOpen,
    assets,
    activeAssetSha,
    selectAssetSha,
    addAsset,
    activeGateStatus,
    activeGateEvaluations,
    activeBundle,
  } = useStudioStore();

  const activeProduct = useMemo(
    () => getActiveProduct(location.pathname, activeBundle?.product),
    [location.pathname, activeBundle?.product],
  );
  const activePageTitle =
    NAV_ITEMS.find((item) => location.pathname.startsWith(item.to))?.label ?? 'Spatial';

  const [newAssetCount, setNewAssetCount] = useState(1);

  const healthQuery = useQuery({
    queryKey: ['health'],
    queryFn: fetchHealth,
    staleTime: 30_000,
  });

  const traceQuery = useQuery({
    queryKey: ['research-trace', activeProduct],
    queryFn: () => fetchResearchTrace(activeProduct),
    staleTime: 60_000,
  });

  const pinAssetMutation = useMutation({
    mutationFn: () => {
      const idx = newAssetCount;
      const sha = deterministicHex64(`sightline-pin-${activeProduct}-${idx}`);
      const mediaTypeMap: Record<ProductName, MediaType> = {
        spatial: 'multi_view',
        studio: 'image',
        verify: 'image',
        reflex: 'event_stream',
        edge: 'sar',
        shield: 'image',
        atlas: 'sar',
      };
      return registerAsset({
        media_type: mediaTypeMap[activeProduct],
        payload_sha256: sha,
        storage_uri: `sightline://assets/${activeProduct}-pinned-${idx}.bin`,
        c2pa_verified: true,
      });
    },
    onSuccess: (record) => {
      setNewAssetCount((n) => n + 1);
      addAsset({
        id: record.asset_id,
        label: `Pinned ${activeProduct.toUpperCase()} #${newAssetCount}`,
        product: activeProduct,
        mediaType: record.media_type,
        sha256: record.payload_sha256,
        storageUri: record.storage_uri,
        c2paVerified: record.c2pa_verified,
      });
    },
  });

  const trace = traceQuery.data;
  const whyLadder = trace ? adaptWhyLadder(trace.why_ladder) : DEFAULT_WHY_LADDER;

  const bundleSha =
    activeBundle?.bundle_sha256 ??
    trace?.source_sha256 ??
    '0000000000000000000000000000000000000000000000000000000000000000';
  const inputSha = activeBundle?.input_sha256 ?? activeAssetSha;
  const fundamentalLimit =
    activeBundle?.fundamental_limit ?? trace?.fundamental_limit ?? 'information';
  const cvprSubtheme =
    activeBundle?.cvpr_trace.subtheme ?? trace?.subtheme ?? 'feed-forward-3dgs';
  const reviewStatus =
    activeBundle?.review_status ?? trace?.review_status ?? 'draft_awaiting_meaning_review';
  const claimsAllowed = activeBundle?.claims_allowed ?? trace?.claims_allowed ?? false;
  const c2paVerified = activeBundle?.c2pa_verified ?? true;

  return (
    <div className="sl-shell">
      <header className="sl-topbar">
        <div className="sl-brand-group">
          <span className="sl-brand-mark" aria-hidden="true">
            SL
          </span>
          <div className="sl-brand-text">
            <h1 className="sl-brand-title">Sightline Vision OS</h1>
            <span className="sl-brand-sub" data-testid="topbar-runtime-meta">
              Studio · {healthQuery.data?.worker_mode ?? 'mock'} mode
              {healthQuery.data?.storage_backend ? ` · ${healthQuery.data.storage_backend}` : ''}
            </span>
          </div>
        </div>

        <div className="sl-topbar-meta">
          <button
            type="button"
            className="sd-btn"
            onClick={() => setCmdkOpen(true)}
            aria-label="Jump Cmd+K — Open Command Palette"
            data-testid="cmdk-trigger"
          >
            <span>Jump</span>{' '}
            <kbd className="sl-kbd-hint">Cmd+K</kbd>
          </button>

          <button
            type="button"
            className="sd-btn"
            onClick={() => setResearchDrawerOpen(true)}
            aria-label="CVPR 2026 (9) — Research Drawer"
            data-testid="research-drawer-trigger"
          >
            CVPR 2026 (9)
          </button>

          <span
            className="sl-sha-pill"
            title={`Active Asset SHA-256: ${activeAssetSha}`}
            data-testid="active-asset-sha"
          >
            <span className="sl-sha-prefix">SHA-256</span>
            <span>{activeAssetSha.slice(0, 12)}</span>
          </span>

          <span
            className={gateStatusPillClass(activeGateStatus)}
            data-testid="topbar-gate-status"
          >
            Gate: {activeGateStatus}
          </span>

          <button
            type="button"
            className="sd-btn sl-mobile-only"
            onClick={() => setInspectorOpen(!inspectorOpen)}
            aria-expanded={inspectorOpen}
            data-testid="mobile-inspector-toggle"
          >
            {inspectorOpen ? 'Close Inspector' : 'Inspector'}
          </button>

          <button
            type="button"
            className="sd-btn"
            onClick={toggleTheme}
            aria-label={
              theme === 'research-light' ? 'Switch to dark theme' : 'Switch to light theme'
            }
            data-testid="theme-toggle"
          >
            {theme === 'research-light' ? 'Dark Theme' : 'Light Theme'}
          </button>
        </div>
      </header>

      <div className="sl-workspace">
        <nav className="sl-left-rail" aria-label="Sightline Product Navigation">
          <div className="sl-rail-card">
            <span className="sd-vision-eyebrow">Products</span>
            <ul className="sl-nav-list">
              {NAV_ITEMS.map((item) => (
                <li key={item.to}>
                  <NavLink
                    to={item.to}
                    className={({ isActive }) =>
                      `sl-nav-link ${isActive ? 'sl-nav-link--active' : ''}`
                    }
                    data-testid={`nav-${item.navId}`}
                  >
                    <span className="sl-nav-name">{item.label}</span>
                    <span className="sl-nav-desc">{item.desc}</span>
                  </NavLink>
                </li>
              ))}
            </ul>
          </div>

          <div className="sl-rail-card sl-asset-queue-desktop">
            <div className="sl-gate-top">
              <span className="sd-vision-eyebrow">Asset Queue</span>
              <button
                type="button"
                className="sd-btn"
                onClick={() => pinAssetMutation.mutate()}
                disabled={pinAssetMutation.isPending}
                data-testid="pin-asset-btn"
              >
                {pinAssetMutation.isPending ? 'Pinning...' : '+ Pin Asset'}
              </button>
            </div>
            <AssetDropzone compact productTag={activeProduct} testIdPrefix="rail-dropzone" />
            <ul className="sl-asset-list" data-testid="asset-queue">
              {assets.map((asset) => {
                const isActive = asset.sha256 === activeAssetSha;
                return (
                  <li key={asset.sha256}>
                    <button
                      type="button"
                      className={`sl-asset-btn ${isActive ? 'sl-asset-btn--active' : ''}`}
                      onClick={() => selectAssetSha(asset.sha256)}
                    >
                      <span className="sl-asset-label">{asset.label}</span>
                      <span className="sl-asset-sha">{asset.sha256.slice(0, 16)}...</span>
                    </button>
                  </li>
                );
              })}
            </ul>
          </div>
        </nav>

        <main className="sl-stage" data-testid="studio-center-stage">
          <h2 className="sl-sr-only" data-testid="active-page-heading">
            {activePageTitle}
          </h2>
          <Outlet />
        </main>

        <div
          className={`sl-drawer-backdrop ${inspectorOpen ? 'sl-drawer-backdrop--open' : ''}`}
          onClick={() => setInspectorOpen(false)}
          aria-hidden="true"
        />

        <aside
          className={`sl-inspector ${inspectorOpen ? 'sl-inspector--open' : ''}`}
          aria-label="Right Provenance and Gate Inspector"
          data-testid="right-inspector"
        >
          <div className="sl-inspector-header-mobile">
            <span className="sd-vision-eyebrow">Inspector Drawer</span>
            <button
              type="button"
              className="sd-btn"
              onClick={() => setInspectorOpen(false)}
              data-testid="mobile-inspector-close"
            >
              Close
            </button>
          </div>

          <div className="sl-tab-strip" role="tablist" aria-label="Inspector sections">
            <button
              type="button"
              role="tab"
              aria-selected={inspectorTab === 'provenance'}
              className={`sl-tab-btn ${inspectorTab === 'provenance' ? 'sl-tab-btn--active' : ''}`}
              onClick={() => setInspectorTab('provenance')}
            >
              Provenance & MML
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={inspectorTab === 'gates'}
              className={`sl-tab-btn ${inspectorTab === 'gates' ? 'sl-tab-btn--active' : ''}`}
              onClick={() => setInspectorTab('gates')}
            >
              Gate Scorecard
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={inspectorTab === 'why-ladder'}
              className={`sl-tab-btn ${inspectorTab === 'why-ladder' ? 'sl-tab-btn--active' : ''}`}
              onClick={() => setInspectorTab('why-ladder')}
            >
              CVPR Receipt
            </button>
          </div>

          {inspectorTab === 'gates' && (
            <section className="sl-gate-card" data-testid="gate-scorecard">
              <span className="sd-vision-eyebrow">Non-Compensatory Gate Scorecard</span>
              {activeGateEvaluations.length === 0 ? (
                <div className="sl-gate-item">
                  <div className="sl-gate-top">
                    <span className="sl-gate-name">Active Status</span>
                    <span className={gateStatusPillClass(activeGateStatus)}>
                      {activeGateStatus}
                    </span>
                  </div>
                </div>
              ) : (
                activeGateEvaluations.map((gate) => (
                  <div key={`${gate.invariant_id}-${gate.name}`} className="sl-gate-item">
                    <div className="sl-gate-top">
                      <span className="sl-gate-name">
                        Inv {gate.invariant_id}: {gate.name}
                      </span>
                      <span className={gateStatusPillClass(gate.gate_status)}>
                        {gate.gate_status}
                      </span>
                    </div>
                    {gate.reasons.length > 0 && (
                      <span className="sl-claim-coords">{gate.reasons.join(', ')}</span>
                    )}
                  </div>
                ))
              )}
            </section>
          )}

          {inspectorTab === 'why-ladder' && trace && (
            <section className="sl-gate-card" data-testid="cvpr-receipt-card">
              <span className="sd-vision-eyebrow">Pinned CVPR 2026 Evidence</span>
              <div className="sl-gate-item">
                <span className="sl-kpi-name">Pillar / Subtheme</span>
                <span className="sl-gate-name">
                  {trace.pillar} · {trace.subtheme}
                </span>
              </div>
              <div className="sl-gate-item">
                <span className="sl-kpi-name">Lab Receipt</span>
                <span className="sl-gate-name">{trace.lab_receipt}</span>
                <span className="sl-claim-coords">{trace.lab_metrics_summary}</span>
              </div>
              <div className="sl-gate-item">
                <span className="sl-kpi-name">Corpus Signals</span>
                <span className="sl-claim-coords">
                  {trace.paper_count} papers · {trace.lab_share_pct}% lab share ·{' '}
                  {trace.code_rate_pct}% code rate
                </span>
              </div>
              <div className="sl-gate-item">
                <span className="sl-kpi-name">Source SHA-256 ({trace.inspection_scope})</span>
                <code className="sl-claim-coords">{trace.source_sha256}</code>
              </div>
            </section>
          )}

          <ProvenanceDrawer
            bundleSha256={bundleSha}
            inputAssetSha256={inputSha}
            parentBundleSha256={activeBundle?.parent_bundle_sha256 ?? null}
            c2paVerified={c2paVerified}
            fundamentalLimit={fundamentalLimit}
            cvprSubtheme={cvprSubtheme}
            whyLadder={whyLadder}
            reviewStatus={reviewStatus}
            claimsAllowed={claimsAllowed}
          />
        </aside>
      </div>

      <CommandPaletteModal />

      {researchDrawerOpen && (
        <Suspense fallback={null}>
          <ResearchDrawer />
        </Suspense>
      )}
    </div>
  );
};

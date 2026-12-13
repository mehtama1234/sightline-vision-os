import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { CVPR_2026_PILLARS } from '../data/cvprPillars';
import type { SotaPillarId, SotaSubtopicEntry } from '../data/sotaSubtopics';
import { useStudioStore } from '../store/useStudioStore';
import { MmlIntroCard } from './MmlIntroCard';

let cachedSotaSubtopics: Record<SotaPillarId, SotaSubtopicEntry[]> | null = null;

export const ResearchDrawer: React.FC = () => {
  const navigate = useNavigate();
  const { researchDrawerOpen, setResearchDrawerOpen, selectedPillarId, setSelectedPillarId } =
    useStudioStore();
  const [sotaByPillar, setSotaByPillar] = useState<Record<
    SotaPillarId,
    SotaSubtopicEntry[]
  > | null>(cachedSotaSubtopics);
  const [sotaLoadError, setSotaLoadError] = useState(false);

  useEffect(() => {
    if (!researchDrawerOpen) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.preventDefault();
        setResearchDrawerOpen(false);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [researchDrawerOpen, setResearchDrawerOpen]);

  useEffect(() => {
    if (!researchDrawerOpen || cachedSotaSubtopics) return;
    let cancelled = false;
    setSotaLoadError(false);
    import('../data/sotaSubtopics')
      .then((mod) => {
        cachedSotaSubtopics = mod.SOTA_SUBTOPICS_BY_PILLAR;
        if (!cancelled) {
          setSotaByPillar(mod.SOTA_SUBTOPICS_BY_PILLAR);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setSotaLoadError(true);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [researchDrawerOpen]);

  if (!researchDrawerOpen) {
    return null;
  }

  const activePillar =
    CVPR_2026_PILLARS.find((p) => p.id === selectedPillarId) ?? CVPR_2026_PILLARS[8];
  const activeSubtopics = sotaByPillar?.[activePillar.id as SotaPillarId] ?? [];

  const handleJump = (path: string) => {
    setResearchDrawerOpen(false);
    navigate(path);
  };

  return (
    <div
      className="sl-modal-backdrop"
      onClick={() => setResearchDrawerOpen(false)}
      data-testid="research-drawer-backdrop"
    >
      <div
        className="sl-research-drawer"
        role="dialog"
        aria-modal="true"
        aria-labelledby="sl-research-drawer-title"
        onClick={(e) => e.stopPropagation()}
        data-testid="research-drawer"
      >
        <div className="sl-research-header">
          <div>
            <span className="sd-vision-eyebrow">CVPR 2026 Deep-Survey Corpus · 9 Pillars</span>
            <h2 id="sl-research-drawer-title" className="sl-modal-title">
              SHA-256 Pinned Research Drawer & 5-Rung Why-Ladders
            </h2>
          </div>
          <button
            type="button"
            className="sd-btn"
            onClick={() => setResearchDrawerOpen(false)}
            data-testid="research-drawer-close"
          >
            Close Drawer
          </button>
        </div>

        <div className="sl-research-meta-strip">
          <span className="sd-pill sd-pill--warn">
            review_status: {activePillar.reviewStatus}
          </span>
          <span className="sd-pill">claims_allowed: {String(activePillar.claimsAllowed)}</span>
          <span className="sd-pill">scope: {activePillar.inspectionScope}</span>
          <span className="sd-pill sd-pill--accent">
            limit: {activePillar.fundamentalLimit}
          </span>
        </div>

        <div className="sl-research-layout">
          <div
            className="sl-research-list"
            role="group"
            aria-label="Select CVPR 2026 Research Pillar"
            data-testid="research-pillar-list"
          >
            {CVPR_2026_PILLARS.map((pillar) => {
              const isSelected = pillar.id === activePillar.id;
              return (
                <button
                  key={pillar.id}
                  type="button"
                  className={`sl-research-pillar-btn ${
                    isSelected ? 'sl-research-pillar-btn--active' : ''
                  }`}
                  onClick={() => setSelectedPillarId(pillar.id)}
                  aria-pressed={isSelected}
                  data-testid={`research-pillar-${pillar.number}`}
                >
                  <span className="sl-research-pillar-num">Pillar {pillar.number}</span>
                  <span className="sl-research-pillar-title">{pillar.shortTitle}</span>
                  <span className="sl-claim-coords">{pillar.paperCountLabel}</span>
                </button>
              );
            })}
          </div>

          <div className="sl-research-detail" data-testid="research-pillar-detail">
            <div className="sl-gate-top">
              <span className="sd-vision-eyebrow">
                Pillar {activePillar.number} · {activePillar.slug}
              </span>
              <code className="sl-claim-coords">sha256:{activePillar.sourceSha256Prefix}...</code>
            </div>
            <h3 className="sl-detail-heading">{activePillar.title}</h3>

            <MmlIntroCard
              compact
              id={`drawer-${activePillar.id}`}
              eyebrow={`Layer 1 Plain Answer · Pillar ${activePillar.number}`}
              whyQuestion={activePillar.whyQuestion}
              plainAnswer={activePillar.plainAnswer}
              fundamentalLimit={activePillar.fundamentalLimit}
              disproofTest={activePillar.whyLadder.disproofTest}
              conceptId={activePillar.conceptId}
              svgLabel={activePillar.svgLabel}
            />

            <div className="sl-kpi-strip">
              <div className="sl-kpi-tile">
                <span className="sl-kpi-name">Corpus Size</span>
                <span className="sl-kpi-val">{activePillar.paperCountLabel}</span>
              </div>
              <div className="sl-kpi-tile">
                <span className="sl-kpi-name">Lab Signal</span>
                <span className="sl-kpi-val">{activePillar.labShareLabel}</span>
              </div>
              <div className="sl-kpi-tile">
                <span className="sl-kpi-name">Code / Receipt</span>
                <span className="sl-kpi-val">{activePillar.codeRateLabel}</span>
              </div>
            </div>

            <div className="sl-gate-item">
              <span className="sl-kpi-name">Zero-GPU Verification Receipt ({activePillar.labId})</span>
              <p className="sl-claim-text">{activePillar.labSummary}</p>
            </div>

            <div className="sl-gate-item">
              <span className="sl-kpi-name">5-Rung Why-Ladder (First-Principles MML)</span>
              <ol className="sl-why-list" data-testid="research-drawer-why-ladder">
                <li>
                  <strong>1. What Changed:</strong> {activePillar.whyLadder.whatChanged}
                </li>
                <li>
                  <strong>2. Why It Helps:</strong> {activePillar.whyLadder.whyItHelps}
                </li>
                <li>
                  <strong>3. Why That Matters ({activePillar.fundamentalLimit}):</strong>{' '}
                  {activePillar.whyLadder.whyThatMatters}
                </li>
                <li>
                  <strong>4. Simple Picture:</strong> {activePillar.whyLadder.simplePicture}
                </li>
                <li>
                  <strong>5. Disproof Test:</strong> {activePillar.whyLadder.disproofTest}
                </li>
              </ol>
            </div>

            {activePillar.crossFieldBenchmarks && (
              <div className="sl-gate-item">
                <span className="sl-kpi-name">Survey 09 Cross-Field 2026 Benchmarks</span>
                <ul className="sl-bench-list">
                  {activePillar.crossFieldBenchmarks.map((entry) => (
                    <li key={entry} className="sl-claim-text">
                      {entry}
                    </li>
                  ))}
                </ul>
              </div>
            )}

            <details className="sl-sota-atlas" open data-testid="research-sota-atlas">
              <summary className="sl-sota-summary" data-testid="research-sota-atlas-summary">
                <span className="sl-kpi-name">
                  2026 SOTA Atlas: Subtopics → Core Problem → Frontier Approaches
                </span>
                <span className="sd-pill">
                  {sotaByPillar ? `${activeSubtopics.length} subtopics` : 'Loading…'}
                </span>
              </summary>
              <div className="sl-sota-body">
                {sotaLoadError ? (
                  <p className="sl-claim-text" role="alert">
                    Unable to load the lazy SOTA Atlas chunk. Reopen the drawer to retry.
                  </p>
                ) : !sotaByPillar ? (
                  <p className="sl-claim-text" role="status" aria-live="polite">
                    Loading Pillar {activePillar.number} SOTA subtopics…
                  </p>
                ) : (
                  <ul className="sl-sota-list" data-testid="research-sota-atlas-list">
                    {activeSubtopics.map((item) => (
                      <li
                        key={item.id}
                        className="sl-sota-card"
                        data-testid="research-sota-item"
                      >
                        <div className="sl-sota-card-head">
                          <h4 className="sl-sota-subtopic">{item.subtopic}</h4>
                          {item.sourceRef && (
                            <span className="sl-claim-coords">{item.sourceRef}</span>
                          )}
                        </div>
                        <dl className="sl-sota-dl">
                          <div className="sl-sota-row">
                            <dt className="sl-sota-term">Core Research Problem</dt>
                            <dd className="sl-sota-desc">{item.researchProblem}</dd>
                          </div>
                          <div className="sl-sota-row">
                            <dt className="sl-sota-term">2026 Frontier Approaches</dt>
                            <dd className="sl-sota-desc">{item.solutionApproaches}</dd>
                          </div>
                          <div className="sl-sota-row">
                            <dt className="sl-sota-term">Failure Boundary</dt>
                            <dd className="sl-sota-desc">{item.failureBoundary}</dd>
                          </div>
                        </dl>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </details>

            <div className="sl-btn-group">
              <button
                type="button"
                className="sd-btn sl-btn-active"
                onClick={() => handleJump('/agentic')}
                data-testid="research-open-agentic-btn"
              >
                Open ADR-005 & Lab 09 Workbench
              </button>
              {activePillar.products
                .filter((p) => p !== 'agentic')
                .map((product) => (
                  <button
                    key={product}
                    type="button"
                    className="sd-btn"
                    onClick={() => handleJump(`/${product}`)}
                  >
                    Open /{product}
                  </button>
                ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};

export default ResearchDrawer;

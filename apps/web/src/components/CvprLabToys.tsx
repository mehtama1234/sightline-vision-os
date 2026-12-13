import React, { useMemo, useState } from 'react';
import { CVPR_2026_PILLARS } from '../data/cvprPillars';
import { MmlIntroCard } from './MmlIntroCard';

/**
 * Deterministic seeded PRNG (Mulberry32) so Zero-GPU Lab 09 simulations
 * are 100% reproducible in browser without GPU or external libraries.
 */
function mulberry32(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function sampleNormal(rng: () => number, sigma: number): number {
  const u1 = Math.max(1e-7, rng());
  const u2 = rng();
  return Math.sqrt(-2 * Math.log(u1)) * Math.cos(2 * Math.PI * u2) * sigma;
}

interface Lab09SimulationResult {
  fixedEpePx: number;
  expertOracleEpePx: number;
  agenticSearchEpePx: number;
  improvementVsFixedX: number;
  improvementVsOracleX: number;
  scaleCatchRatePct: number;
  unguardedFailures: number;
  totalScaleSamples: number;
}

function runLab09Simulation(
  nSamples: number,
  reflectionBiasPx: number,
  scaleThresholdPct: number,
): Lab09SimulationResult {
  const rng = mulberry32(42);
  let fixedSum = 0;
  let oracleSum = 0;
  let agenticSum = 0;

  for (let i = 0; i < nSamples; i += 1) {
    const hasGlassReflection = i % 2 === 0;
    const expertAErr = hasGlassReflection
      ? reflectionBiasPx * (0.6 + rng() * 0.8) + Math.abs(sampleNormal(rng, 0.45))
      : Math.abs(sampleNormal(rng, 0.45));
    const expertBErr = 3.0 + rng() * 4.5;
    const oracleErr = Math.min(expertAErr, expertBErr);
    const agenticErr = Math.abs(sampleNormal(rng, 0.45));

    fixedSum += expertAErr;
    oracleSum += oracleErr;
    agenticSum += agenticErr;
  }

  const fixedEpePx = fixedSum / nSamples;
  const expertOracleEpePx = oracleSum / nSamples;
  const agenticSearchEpePx = Math.max(0.05, agenticSum / nSamples);

  const scaleRng = mulberry32(7);
  const totalScaleSamples = 100;
  const wrongScales = [0.55, 1.45, 1.65];
  let unguardedFailures = 0;
  let caughtByInvariant4 = 0;

  for (let i = 0; i < totalScaleSamples; i += 1) {
    const factor = wrongScales[Math.floor(scaleRng() * wrongScales.length)];
    const relErrPct = Math.abs(factor - 1.0) * 100;
    if (relErrPct > 25.0) {
      unguardedFailures += 1;
    }
    if (relErrPct > scaleThresholdPct) {
      caughtByInvariant4 += 1;
    }
  }

  return {
    fixedEpePx,
    expertOracleEpePx,
    agenticSearchEpePx,
    improvementVsFixedX: fixedEpePx / agenticSearchEpePx,
    improvementVsOracleX: expertOracleEpePx / agenticSearchEpePx,
    scaleCatchRatePct: (caughtByInvariant4 / totalScaleSamples) * 100,
    unguardedFailures,
    totalScaleSamples,
  };
}

export const CvprLabToys: React.FC = () => {
  const [nSamples, setNSamples] = useState(200);
  const [reflectionBiasPx, setReflectionBiasPx] = useState(20);
  const [scaleThresholdPct, setScaleThresholdPct] = useState(5.0);
  const [selectedLadderPillar, setSelectedLadderPillar] = useState('pillar-09');

  const sim = useMemo(
    () => runLab09Simulation(nSamples, reflectionBiasPx, scaleThresholdPct),
    [nSamples, reflectionBiasPx, scaleThresholdPct],
  );

  const maxEpe = Math.max(sim.fixedEpePx, sim.expertOracleEpePx, sim.agenticSearchEpePx, 1);
  const bars = [
    {
      id: 'fixed',
      label: 'Fixed Flow (Expert A)',
      value: sim.fixedEpePx,
      widthPct: Math.min(100, (sim.fixedEpePx / maxEpe) * 100),
      barClass: 'sl-lab-bar--cat1',
    },
    {
      id: 'oracle',
      label: 'Per-Sample Expert Oracle',
      value: sim.expertOracleEpePx,
      widthPct: Math.min(100, (sim.expertOracleEpePx / maxEpe) * 100),
      barClass: 'sl-lab-bar--cat3',
    },
    {
      id: 'agentic',
      label: 'Agentic Program Search',
      value: sim.agenticSearchEpePx,
      widthPct: Math.max(3, Math.min(100, (sim.agenticSearchEpePx / maxEpe) * 100)),
      barClass: 'sl-lab-bar--cat2',
    },
  ];

  const activePillar =
    CVPR_2026_PILLARS.find((p) => p.id === selectedLadderPillar) ?? CVPR_2026_PILLARS[8];

  return (
    <section
      className="sl-gate-card sl-lab-card"
      aria-label="Interactive CVPR 2026 Zero-GPU Lab 09 Toy and Why-Ladder Explorer"
      data-testid="cvpr-lab-toys"
    >
      <div className="sl-gate-top">
        <div>
          <span className="sd-vision-eyebrow">
            Interactive CVPR Zero-GPU Lab 09 Toy · Reflection-Flow vs Expert-Oracle
          </span>
          <div className="sl-claim-coords">
            Deterministic browser port of labs/lab09_agentic_procedure_search.py · Seeded PRNG (no
            GPU)
          </div>
        </div>
        <span className="sd-pill sd-pill--ok" data-testid="lab09-gain-pill">
          {sim.improvementVsFixedX.toFixed(1)}x vs Fixed · {sim.improvementVsOracleX.toFixed(1)}x vs
          Oracle
        </span>
      </div>

      <div className="sl-controls-bar">
        <div className="sl-field">
          <label htmlFor="lab09-samples" className="sl-field-label">
            Eval Frames ({nSamples})
          </label>
          <input
            id="lab09-samples"
            type="range"
            className="sl-range"
            min={50}
            max={400}
            step={50}
            value={nSamples}
            onChange={(e) => setNSamples(Number(e.target.value))}
            data-testid="lab09-samples-slider"
          />
        </div>

        <div className="sl-field">
          <label htmlFor="lab09-bias" className="sl-field-label">
            Glass Reflection Bias ({reflectionBiasPx} px)
          </label>
          <input
            id="lab09-bias"
            type="range"
            className="sl-range"
            min={8}
            max={32}
            step={2}
            value={reflectionBiasPx}
            onChange={(e) => setReflectionBiasPx(Number(e.target.value))}
            data-testid="lab09-bias-slider"
          />
        </div>

        <div className="sl-field">
          <label htmlFor="lab09-inv4-threshold" className="sl-field-label">
            Invariant 4 Scale Gate (&lt;= {scaleThresholdPct.toFixed(1)}%)
          </label>
          <input
            id="lab09-inv4-threshold"
            type="range"
            className="sl-range"
            min={2}
            max={50}
            step={1}
            value={scaleThresholdPct}
            onChange={(e) => setScaleThresholdPct(Number(e.target.value))}
            data-testid="lab09-scale-slider"
          />
        </div>
      </div>

      <div className="sl-lab-chart" role="img" aria-label="Lab 09 Mean End-Point Error comparison">
        <svg viewBox="0 0 540 126" className="sl-lab-svg" focusable="false">
          {bars.map((bar, idx) => {
            const y = 12 + idx * 38;
            const barWidth = Math.max(8, (bar.widthPct / 100) * 320);
            return (
              <g key={bar.id} transform={`translate(0, ${y})`}>
                <text x="0" y="16" className="sl-lab-svg-label">
                  {bar.label}
                </text>
                <rect x="168" y="4" width="320" height="18" rx="4" className="sl-lab-bar-track" />
                <rect x="168" y="4" width={barWidth} height="18" rx="4" className={bar.barClass} />
                <text x="496" y="17" className="sl-lab-svg-val">
                  {bar.value.toFixed(2)} px
                </text>
              </g>
            );
          })}
        </svg>
      </div>

      <div className="sl-kpi-strip" data-testid="lab09-metrics-strip">
        <div className="sl-kpi-tile">
          <span className="sl-kpi-name">Fixed Flow EPE</span>
          <span className="sl-kpi-val" data-testid="lab09-fixed-epe">
            {sim.fixedEpePx.toFixed(2)} px
          </span>
        </div>
        <div className="sl-kpi-tile">
          <span className="sl-kpi-name">Expert Oracle EPE</span>
          <span className="sl-kpi-val" data-testid="lab09-oracle-epe">
            {sim.expertOracleEpePx.toFixed(2)} px
          </span>
        </div>
        <div className="sl-kpi-tile">
          <span className="sl-kpi-name">Agentic Search EPE</span>
          <span className="sl-kpi-val" data-testid="lab09-agentic-epe">
            {sim.agenticSearchEpePx.toFixed(2)} px
          </span>
        </div>
        <div className="sl-kpi-tile">
          <span className="sl-kpi-name">Single-View Inv-4 Catch</span>
          <span className="sl-kpi-val" data-testid="lab09-scale-catch">
            {sim.scaleCatchRatePct.toFixed(0)}% ({sim.unguardedFailures}/{sim.totalScaleSamples} unguarded fail)
          </span>
        </div>
      </div>

      <div className="sl-gate-item">
        <div className="sl-gate-top">
          <span className="sl-kpi-name">5-Rung Why-Ladder Cards (CVPR 2026 MML Standard)</span>
          <div className="sl-field">
            <label htmlFor="lab-why-pillar-select" className="sl-sr-only">
              Select CVPR 2026 Pillar for 5-Rung Why-Ladder
            </label>
            <select
              id="lab-why-pillar-select"
              className="sl-select"
              value={selectedLadderPillar}
              onChange={(e) => setSelectedLadderPillar(e.target.value)}
              data-testid="lab-why-pillar-select"
            >
              {CVPR_2026_PILLARS.map((pillar) => (
                <option key={pillar.id} value={pillar.id}>
                  Pillar {pillar.number}: {pillar.shortTitle}
                </option>
              ))}
            </select>
          </div>
        </div>

        <MmlIntroCard
          compact
          id={`lab-${activePillar.id}`}
          eyebrow={`Pillar ${activePillar.number} · ${activePillar.shortTitle}`}
          whyQuestion={activePillar.whyQuestion}
          plainAnswer={activePillar.plainAnswer}
          fundamentalLimit={activePillar.fundamentalLimit}
          disproofTest={activePillar.whyLadder.disproofTest}
          conceptId={activePillar.conceptId}
          svgLabel={activePillar.svgLabel}
        />

        <ol className="sl-why-grid" data-testid="lab-why-ladder-cards">
          <li className="sl-why-card">
            <span className="sl-kpi-name">Rung 1 · What Changed</span>
            <p className="sl-claim-text">{activePillar.whyLadder.whatChanged}</p>
          </li>
          <li className="sl-why-card">
            <span className="sl-kpi-name">Rung 2 · Why It Helps</span>
            <p className="sl-claim-text">{activePillar.whyLadder.whyItHelps}</p>
          </li>
          <li className="sl-why-card">
            <span className="sl-kpi-name">
              Rung 3 · Fundamental Limit ({activePillar.fundamentalLimit})
            </span>
            <p className="sl-claim-text">{activePillar.whyLadder.whyThatMatters}</p>
          </li>
          <li className="sl-why-card">
            <span className="sl-kpi-name">Rung 4 · Simple Picture</span>
            <p className="sl-claim-text">{activePillar.whyLadder.simplePicture}</p>
          </li>
          <li className="sl-why-card">
            <span className="sl-kpi-name">Rung 5 · Disproof Test</span>
            <p className="sl-claim-text">{activePillar.whyLadder.disproofTest}</p>
          </li>
        </ol>
      </div>
    </section>
  );
};

export default CvprLabToys;

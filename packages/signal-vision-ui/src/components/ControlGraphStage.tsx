import React, { useState } from 'react';

export interface ControlGuide {
  id: string;
  kind: 'bbox_layout' | 'pose_skeleton' | 'camera_path' | 'identity_lock';
  label: string;
  locked: boolean;
}

export interface ControlGraphStageProps {
  beforeSrc: string;
  afterSrc: string;
  stepsUsed: number;
  baselineSteps?: number;
  inferenceLatencyMs: number;
  attentionMode: 'full_quadratic' | 'attention_surgery_hybrid';
  guides: ControlGuide[];
  c2paSigned: boolean;
  onToggleGuideLock?: (guideId: string) => void;
}

function isWebUrl(src: string): boolean {
  return (
    src.startsWith('http://') ||
    src.startsWith('https://') ||
    src.startsWith('data:') ||
    src.startsWith('/')
  );
}

const GUIDE_KIND_LABEL: Record<ControlGuide['kind'], string> = {
  bbox_layout: 'Layout',
  pose_skeleton: 'Pose',
  camera_path: 'Camera',
  identity_lock: 'Identity',
};

export const ControlGraphStage: React.FC<ControlGraphStageProps> = ({
  beforeSrc,
  afterSrc,
  stepsUsed,
  baselineSteps = 50,
  inferenceLatencyMs,
  attentionMode,
  guides,
  c2paSigned,
  onToggleGuideLock,
}) => {
  const [splitPct, setSplitPct] = useState<number>(52);
  const [beforeErr, setBeforeErr] = useState<boolean>(false);
  const [afterErr, setAfterErr] = useState<boolean>(false);

  const safeSteps = Math.max(1, stepsUsed);
  const safeBaseline = Math.max(safeSteps, baselineSteps);
  const speedupX = safeBaseline / safeSteps;
  const barWidthPct = Math.max(4, Math.min(100, (safeSteps / safeBaseline) * 100));

  const isHybridAttention = attentionMode === 'attention_surgery_hybrid';

  return (
    <section
      className="sd-vision-card"
      aria-label="ControlGraphStage Controllable Generation Stage"
    >
      <header className="sd-vision-header">
        <div className="sd-vision-title-group">
          <span className="sd-vision-eyebrow">Sightline Studio · Rectified Flow & Guides</span>
          <h3 className="sd-vision-title">Control Graph Stage</h3>
        </div>
        <div className="sd-vision-badges">
          <span
            className={`sd-pill ${isHybridAttention ? 'sd-pill--accent' : ''}`}
            data-testid="studio-attention-badge"
          >
            {isHybridAttention
              ? 'Attention Surgery Hybrid · Compute Cut'
              : 'Full Quadratic Attention'}
          </span>
          <span
            className={`sd-pill ${c2paSigned ? 'sd-pill--ok' : 'sd-pill--danger'}`}
            data-testid="studio-c2pa-pill"
          >
            {c2paSigned ? 'C2PA SIGNED' : 'UNSIGNED — EXPORT BLOCKED'}
          </span>
        </div>
      </header>

      <div className="sd-control-stage">
        {/* Before layer */}
        <div className="sd-control-layer" aria-label="Before generation layer">
          {isWebUrl(beforeSrc) && !beforeErr ? (
            <img
              src={beforeSrc}
              alt="Before reference"
              className="sd-coord-img"
              onError={() => setBeforeErr(true)}
            />
          ) : (
            <svg className="sd-coord-fallback-svg" viewBox="0 0 640 360" role="img" aria-label="Before reference plate">
              <rect x="0" y="0" width="640" height="360" fill="var(--sd-surface-alt)" />
              <rect x="190" y="75" width="260" height="210" rx="10" fill="var(--sd-surface)" stroke="var(--sd-border-strong)" strokeWidth="2" strokeDasharray="6 4" />
              <text x="24" y="34" fill="var(--sd-muted)" fontSize="13" fontFamily="var(--sd-font-label)">
                BEFORE · INPUT GUIDE PLATE
              </text>
            </svg>
          )}
        </div>

        {/* After layer clipped by slider */}
        <div
          className="sd-control-layer"
          style={{ clipPath: `inset(0 ${100 - splitPct}% 0 0)` }}
          aria-label="After generation layer"
        >
          {isWebUrl(afterSrc) && !afterErr ? (
            <img
              src={afterSrc}
              alt="After generated output"
              className="sd-coord-img"
              onError={() => setAfterErr(true)}
            />
          ) : (
            <svg className="sd-coord-fallback-svg" viewBox="0 0 640 360" role="img" aria-label="After rectified flow render">
              <rect x="0" y="0" width="640" height="360" fill="var(--sd-accent-soft)" />
              <rect x="190" y="75" width="260" height="210" rx="10" fill="var(--sd-surface)" stroke="var(--sd-accent-1)" strokeWidth="3" />
              <circle cx="320" cy="180" r="56" fill="var(--sd-accent-3)" stroke="var(--sd-accent-1)" strokeWidth="2" />
              <text x="24" y="34" fill="var(--sd-accent-1)" fontSize="13" fontFamily="var(--sd-font-label)">
                AFTER · {safeSteps}-STEP RECTIFIED FLOW ({inferenceLatencyMs.toFixed(0)} ms)
              </text>
            </svg>
          )}
        </div>

        {/* Spatial guide overlay badges */}
        <svg className="sd-coord-overlay" viewBox="0 0 640 360" aria-hidden="true">
          {guides
            .filter((g) => g.locked)
            .map((g, i) => (
              <rect
                key={g.id}
                x={186 - i * 8}
                y={71 - i * 8}
                width={268 + i * 16}
                height={218 + i * 16}
                rx="8"
                fill="none"
                stroke="var(--sd-accent-1)"
                strokeWidth="1.5"
                strokeDasharray={g.kind === 'camera_path' ? '8 4' : undefined}
              />
            ))}
        </svg>

        <div
          className="sd-control-divider"
          style={{ left: `${splitPct}%` }}
          aria-hidden="true"
        />
      </div>

      <label className="sd-control-slider-row">
        <span>Before / After Split ({splitPct}%)</span>
        <input
          type="range"
          min={0}
          max={100}
          value={splitPct}
          onChange={(e) => setSplitPct(Number(e.target.value))}
          aria-label="Before and after comparison slider"
        />
      </label>

      <div className="sd-speed-bar-wrap" data-testid="studio-speed-bar">
        <div className="sd-coord-toolbar">
          <span className="sd-kpi-label">
            Step Efficiency: {safeSteps}-Step Flow vs {safeBaseline}-Step Baseline
          </span>
          <span className="sd-mono">
            {speedupX.toFixed(1)}× fewer steps · {inferenceLatencyMs.toFixed(0)} ms
          </span>
        </div>
        <div className="sd-speed-track" aria-hidden="true">
          <div className="sd-speed-fill" style={{ width: `${barWidthPct}%` }} />
        </div>
      </div>

      <div className="sd-guides-list" role="group" aria-label="Spatial Control Guide Locks">
        {guides.map((guide) => (
          <button
            key={guide.id}
            type="button"
            className={`sd-btn ${guide.locked ? 'sd-btn--active' : ''}`}
            aria-pressed={guide.locked}
            onClick={() => onToggleGuideLock?.(guide.id)}
          >
            <span>[{GUIDE_KIND_LABEL[guide.kind]}]</span>
            <span>{guide.label}</span>
            <span className="sd-mono">{guide.locked ? 'LOCKED' : 'UNLOCKED'}</span>
          </button>
        ))}
      </div>
    </section>
  );
};

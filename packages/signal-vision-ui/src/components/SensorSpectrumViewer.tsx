import React from 'react';

export interface SensorChannel {
  id: string;
  label: string;
  active: boolean;
}

export interface SensorQuantization {
  precision: 'FP32' | 'FP16' | 'FP8' | 'INT4' | 'FP4';
  accuracyDeltaPct: number;
  latencyMs: number;
}

export interface SensorSpectrumViewerProps {
  modality:
    | 'event_camera'
    | 'sar_backscatter'
    | 'multispectral_earth'
    | 'pathology_wsi'
    | 'scientific_microscopy';
  channels: SensorChannel[];
  ttaDriftScore: number;
  ttaRollbackTriggered: boolean;
  quantization: SensorQuantization;
  onToggleChannel?: (channelId: string) => void;
  eyebrowPrefix?: string;
  title?: string;
  driftGaugeLabel?: string;
  statusPassLabel?: string;
  statusBlockedLabel?: string;
  rollbackBannerText?: string;
}

const QUANTIZATION_DELTA_LIMIT_PCT = 2.0;

const MODALITY_LABELS: Record<SensorSpectrumViewerProps['modality'], string> = {
  event_camera: 'Event Camera Polarity',
  sar_backscatter: 'SAR Backscatter Radar',
  multispectral_earth: 'Multispectral Earth Obs',
  pathology_wsi: 'Pathology Whole-Slide',
  scientific_microscopy: 'Scientific Microscopy',
};

const CHANNEL_TOKENS = [
  'var(--sd-accent-1)',
  'var(--sd-accent-2)',
  'var(--sd-accent-3)',
  'var(--sd-ok)',
  'var(--sd-warn)',
];

export const SensorSpectrumViewer: React.FC<SensorSpectrumViewerProps> = ({
  modality,
  channels,
  ttaDriftScore,
  ttaRollbackTriggered,
  quantization,
  onToggleChannel,
  eyebrowPrefix = 'Sightline Edge',
  title = 'Sensor Spectrum & Online TTA Viewer',
  driftGaugeLabel = 'Online TTA Feature Drift Gauge',
  statusPassLabel = 'TTA DRIFT BOUNDED',
  statusBlockedLabel = 'TTA ROLLBACK TRIGGERED',
  rollbackBannerText = 'ONLINE TTA ENTROPY COLLAPSE GUARD: ROLLBACK TO BASELINE WEIGHTS',
}) => {
  const clampedDrift = Math.max(0, Math.min(1, ttaDriftScore));
  const driftPct = Math.round(clampedDrift * 100);
  const quantBlocked = quantization.accuracyDeltaPct > QUANTIZATION_DELTA_LIMIT_PCT;
  const activeChannels = channels.filter((c) => c.active);

  const driftFillClass = ttaRollbackTriggered
    ? 'sd-drift-fill sd-drift-fill--danger'
    : clampedDrift > 0.6
      ? 'sd-drift-fill sd-drift-fill--warn'
      : 'sd-drift-fill';

  return (
    <section
      className="sd-vision-card"
      aria-label="SensorSpectrumViewer Non-RGB Sensor and Online TTA Viewer"
    >
      <header className="sd-vision-header">
        <div className="sd-vision-title-group">
          <span className="sd-vision-eyebrow">
            {eyebrowPrefix} · {MODALITY_LABELS[modality]}
          </span>
          <h3 className="sd-vision-title">{title}</h3>
        </div>
        <div className="sd-vision-badges">
          <span
            className={`sd-pill ${ttaRollbackTriggered ? 'sd-pill--danger' : 'sd-pill--ok'}`}
            data-testid="sensor-tta-pill"
          >
            {ttaRollbackTriggered ? statusBlockedLabel : statusPassLabel}
          </span>
          <span
            className={`sd-pill ${quantBlocked ? 'sd-pill--danger' : 'sd-pill--ok'}`}
            data-testid="sensor-quant-pill"
          >
            {quantBlocked
              ? `${quantization.precision} BLOCKED (Δ ${quantization.accuracyDeltaPct.toFixed(1)}% > 2.0%)`
              : `${quantization.precision} PASS (Δ ${quantization.accuracyDeltaPct.toFixed(1)}%)`}
          </span>
        </div>
      </header>

      {ttaRollbackTriggered ? (
        <div
          className="sd-interlock-banner"
          role="alert"
          data-testid="sensor-rollback-alert"
        >
          <span>{rollbackBannerText}</span>
          <span className="sd-mono">Drift {driftPct}%</span>
        </div>
      ) : null}

      <div className="sd-sensor-stage">
        <svg
          className="sd-sensor-svg"
          viewBox="0 0 640 240"
          role="img"
          aria-label={`${MODALITY_LABELS[modality]} deterministic multi-band spectrum`}
        >
          <rect x="0" y="0" width="640" height="240" fill="var(--sd-surface-alt)" />
          {/* Spectral grid */}
          {[48, 96, 144, 192].map((y) => (
            <line
              key={y}
              x1="24"
              y1={y}
              x2="616"
              y2={y}
              stroke="var(--sd-border)"
              strokeWidth="1"
            />
          ))}

          {/* Deterministic multi-band waveforms driven by active channels & drift */}
          {activeChannels.map((ch, idx) => {
            const stroke = CHANNEL_TOKENS[idx % CHANNEL_TOKENS.length];
            const points: string[] = [];
            const freq = 0.025 + idx * 0.011;
            const amp = 28 + (idx % 3) * 14;
            const base = 70 + idx * 32;
            for (let x = 24; x <= 616; x += 16) {
              const phase = x * freq + clampedDrift * 3.14;
              const y = Math.max(
                20,
                Math.min(220, base + Math.sin(phase) * amp + Math.cos(phase * 0.5) * 12),
              );
              points.push(`${x},${y.toFixed(1)}`);
            }
            return (
              <polyline
                key={ch.id}
                fill="none"
                stroke={stroke}
                strokeWidth="2.5"
                points={points.join(' ')}
              />
            );
          })}

          {activeChannels.length === 0 ? (
            <text
              x="320"
              y="124"
              textAnchor="middle"
              fill="var(--sd-muted)"
              fontSize="13"
              fontFamily="var(--sd-font-label)"
            >
              No sensor bands active — toggle a channel below
            </text>
          ) : null}
        </svg>
      </div>

      <div className="sd-channels-bar" role="group" aria-label="Sensor Channel Mixer">
        {channels.map((ch) => (
          <button
            key={ch.id}
            type="button"
            className={`sd-btn ${ch.active ? 'sd-btn--active' : ''}`}
            aria-pressed={ch.active}
            onClick={() => onToggleChannel?.(ch.id)}
          >
            {ch.label}
          </button>
        ))}
      </div>

      <div className="sd-drift-panel">
        <div className="sd-coord-toolbar">
          <span className="sd-kpi-label">{driftGaugeLabel}</span>
          <span className="sd-mono">{driftPct}% ({clampedDrift.toFixed(2)})</span>
        </div>
        <div className="sd-drift-track" aria-hidden="true">
          <div className={driftFillClass} style={{ width: `${driftPct}%` }} />
        </div>
      </div>

      <div className="sd-kpi-grid">
        <div className="sd-kpi-cell">
          <span className="sd-kpi-label">NPU Precision</span>
          <span className="sd-kpi-value">{quantization.precision}</span>
        </div>
        <div className="sd-kpi-cell">
          <span className="sd-kpi-label">Accuracy Delta</span>
          <span
            className={`sd-kpi-value ${
              quantBlocked ? 'sd-kpi-value--danger' : 'sd-kpi-value--ok'
            }`}
          >
            {quantization.accuracyDeltaPct.toFixed(2)}%
          </span>
        </div>
        <div className="sd-kpi-cell">
          <span className="sd-kpi-label">Edge Latency</span>
          <span className="sd-kpi-value">{quantization.latencyMs.toFixed(1)} ms</span>
        </div>
      </div>
    </section>
  );
};

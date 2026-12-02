import React, { useEffect, useRef } from 'react';

export interface ReflexSample {
  timestampMs: number;
  system1LatencyMs: number;
  system2LatencyMs: number;
  trackingErrorMm: number;
  safetyState: 'NOMINAL' | 'DEGRADED' | 'SAFE_HOLD';
  interlockReason?: string;
}

export interface ReflexTelemetryHUDProps {
  samples: ReflexSample[];
  budgetSystem1Ms?: number;
  budgetSystem2Ms?: number;
  onTriggerSafeHold?: () => void;
}

const RING_CAPACITY = 150;

function readToken(el: HTMLElement, name: string): string {
  if (typeof window === 'undefined' || !window.getComputedStyle) {
    return 'currentColor';
  }
  const val = window.getComputedStyle(el).getPropertyValue(name).trim();
  return val || 'currentColor';
}

export const ReflexTelemetryHUD: React.FC<ReflexTelemetryHUDProps> = ({
  samples,
  budgetSystem1Ms = 20.0,
  budgetSystem2Ms = 200.0,
  onTriggerSafeHold,
}) => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const ringBufferRef = useRef<ReflexSample[]>([]);

  // Update ref-backed ring buffer without forcing extra React renders
  ringBufferRef.current = samples.slice(-RING_CAPACITY);

  const latest = samples[samples.length - 1] ?? null;

  const sys1Breach = latest ? latest.system1LatencyMs > budgetSystem1Ms : false;
  const sys2Breach = latest ? latest.system2LatencyMs > budgetSystem2Ms : false;
  const isSafeHold =
    latest !== null &&
    (latest.safetyState === 'SAFE_HOLD' || sys1Breach || sys2Breach);

  const derivedReason =
    latest?.interlockReason ||
    (sys1Breach
      ? `system1_latency_exceeded_${budgetSystem1Ms}ms`
      : sys2Breach
        ? `system2_latency_exceeded_${budgetSystem2Ms}ms`
        : 'manual_or_kinematic_interlock');

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return undefined;

    let ctx: CanvasRenderingContext2D | null = null;
    try {
      ctx = canvas.getContext('2d');
    } catch {
      ctx = null;
    }
    if (!ctx) return undefined;

    const context = ctx;
    let rafId = 0;

    const paint = () => {
      const width = canvas.width;
      const height = canvas.height;
      const bg = readToken(canvas, '--sd-surface-alt');
      const grid = readToken(canvas, '--sd-border');
      const sys1Color = readToken(canvas, '--sd-ok');
      const sys2Color = readToken(canvas, '--sd-accent-1');
      const dangerColor = readToken(canvas, '--sd-danger');

      context.clearRect(0, 0, width, height);
      context.fillStyle = bg;
      context.fillRect(0, 0, width, height);

      // Horizontal grid lines
      context.strokeStyle = grid;
      context.lineWidth = 1;
      for (let i = 1; i < 4; i += 1) {
        const y = (height / 4) * i;
        context.beginPath();
        context.moveTo(0, y);
        context.lineTo(width, y);
        context.stroke();
      }

      const maxMs = Math.max(budgetSystem2Ms * 1.4, 280);
      const yForMs = (ms: number) =>
        height - 10 - (Math.min(ms, maxMs) / maxMs) * (height - 20);

      // Budget threshold lines
      context.save();
      context.setLineDash([5, 4]);
      context.strokeStyle = dangerColor;
      context.lineWidth = 1.5;

      const ySys1Budget = yForMs(budgetSystem1Ms);
      context.beginPath();
      context.moveTo(0, ySys1Budget);
      context.lineTo(width, ySys1Budget);
      context.stroke();

      const ySys2Budget = yForMs(budgetSystem2Ms);
      context.beginPath();
      context.moveTo(0, ySys2Budget);
      context.lineTo(width, ySys2Budget);
      context.stroke();
      context.restore();

      const buf = ringBufferRef.current;
      if (buf.length > 0) {
        const stepX = buf.length > 1 ? width / (buf.length - 1) : width;

        // System-2 trace
        context.strokeStyle = sys2Color;
        context.lineWidth = 2;
        context.beginPath();
        buf.forEach((s, i) => {
          const x = i * stepX;
          const y = yForMs(s.system2LatencyMs);
          if (i === 0) context.moveTo(x, y);
          else context.lineTo(x, y);
        });
        context.stroke();

        // System-1 trace (scaled to share axis cleanly)
        context.strokeStyle = sys1Color;
        context.lineWidth = 2.5;
        context.beginPath();
        buf.forEach((s, i) => {
          const x = i * stepX;
          const y = yForMs(s.system1LatencyMs);
          if (i === 0) context.moveTo(x, y);
          else context.lineTo(x, y);
        });
        context.stroke();
      }

      if (typeof window !== 'undefined' && typeof window.requestAnimationFrame === 'function') {
        rafId = window.requestAnimationFrame(paint);
      }
    };

    paint();

    return () => {
      if (rafId && typeof window !== 'undefined' && typeof window.cancelAnimationFrame === 'function') {
        window.cancelAnimationFrame(rafId);
      }
    };
  }, [budgetSystem1Ms, budgetSystem2Ms]);

  const effectiveState = isSafeHold
    ? 'SAFE_HOLD'
    : latest?.safetyState ?? 'NOMINAL';

  return (
    <section
      className="sd-vision-card"
      aria-label="ReflexTelemetryHUD 50 Hz Dual-Speed Oscilloscope"
    >
      <header className="sd-vision-header">
        <div className="sd-vision-title-group">
          <span className="sd-vision-eyebrow">Sightline Reflex · 50 Hz Non-Compensatory Interlock</span>
          <h3 className="sd-vision-title">Dual-Speed Reflex Telemetry HUD</h3>
        </div>
        <div className="sd-vision-badges">
          <span
            className={`sd-pill ${
              effectiveState === 'SAFE_HOLD'
                ? 'sd-pill--danger'
                : effectiveState === 'DEGRADED'
                  ? 'sd-pill--warn'
                  : 'sd-pill--ok'
            }`}
            data-testid="reflex-safety-pill"
          >
            {effectiveState}
          </span>
          <button
            type="button"
            className="sd-btn sd-btn--danger"
            onClick={() => onTriggerSafeHold?.()}
            data-testid="reflex-emergency-btn"
          >
            Trigger SAFE_HOLD
          </button>
        </div>
      </header>

      {isSafeHold ? (
        <div
          className="sd-interlock-banner"
          role="alert"
          data-testid="reflex-safe-hold-banner"
        >
          <span>NON-COMPENSATORY SAFE_HOLD INTERLOCK ENGAGED</span>
          <span className="sd-mono">{derivedReason}</span>
        </div>
      ) : null}

      <div className="sd-kpi-grid">
        <div className="sd-kpi-cell">
          <span className="sd-kpi-label">System-1 (Budget ≤ {budgetSystem1Ms} ms)</span>
          <span
            className={`sd-kpi-value ${
              sys1Breach ? 'sd-kpi-value--danger' : 'sd-kpi-value--ok'
            }`}
          >
            {latest ? `${latest.system1LatencyMs.toFixed(1)} ms` : '—'}
          </span>
        </div>
        <div className="sd-kpi-cell">
          <span className="sd-kpi-label">System-2 (Budget ≤ {budgetSystem2Ms} ms)</span>
          <span
            className={`sd-kpi-value ${
              sys2Breach ? 'sd-kpi-value--danger' : 'sd-kpi-value--ok'
            }`}
          >
            {latest ? `${latest.system2LatencyMs.toFixed(1)} ms` : '—'}
          </span>
        </div>
        <div className="sd-kpi-cell">
          <span className="sd-kpi-label">Tracking Error</span>
          <span className="sd-kpi-value">
            {latest ? `${latest.trackingErrorMm.toFixed(2)} mm` : '—'}
          </span>
        </div>
        <div className="sd-kpi-cell">
          <span className="sd-kpi-label">Ring Buffer</span>
          <span className="sd-kpi-value">{samples.length} frames</span>
        </div>
      </div>

      <div className="sd-reflex-canvas-wrap">
        <canvas
          ref={canvasRef}
          width={640}
          height={180}
          className="sd-reflex-canvas"
          aria-label="50 Hz System-1 and System-2 latency oscilloscope"
        />
        <div className="sd-reflex-legend">
          <span>System-1 Reflex Budget: ≤ {budgetSystem1Ms.toFixed(1)} ms (50 Hz)</span>
          <span>System-2 Planner Budget: ≤ {budgetSystem2Ms.toFixed(1)} ms</span>
        </div>
      </div>
    </section>
  );
};

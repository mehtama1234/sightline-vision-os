import React, { useCallback, useEffect, useRef, useState } from 'react';
import { ReflexTelemetryHUD } from '@mehtama1234/signal-desk-ui/vision';
import type { ReflexSample } from '@mehtama1234/signal-desk-ui/vision';
import { getReflexWsUrl } from '../api/client';
import { adaptReflexFrame } from '../api/adapters';
import type { ReflexWsFrame } from '../api/types';
import { GOLDEN_ASSETS, useStudioStore } from '../store/useStudioStore';
import { MmlIntroCard } from '../components/MmlIntroCard';
import { PRODUCT_MML } from '../data/productMml';

const REFLEX_DEFAULT_SHA = GOLDEN_ASSETS[3].sha256;
const RING_BUFFER_CAPACITY = 150;
const HUD_SYNC_INTERVAL_MS = 66; // ~15 Hz React sync while WS ingests at 50 Hz

export const ReflexPage: React.FC = () => {
  const { setTelemetryContext } = useStudioStore();
  const wsRef = useRef<WebSocket | null>(null);
  const ringBufferRef = useRef<ReflexSample[]>([]);
  const latestFrameSeqRef = useRef<number>(0);

  const [samples, setSamples] = useState<ReflexSample[]>([]);
  const [connectionState, setConnectionState] = useState<'connecting' | 'connected' | 'closed'>(
    'connecting',
  );
  const [frameSeq, setFrameSeq] = useState<number>(0);

  useEffect(() => {
    let active = true;
    const ws = new WebSocket(getReflexWsUrl());
    wsRef.current = ws;

    ws.onopen = () => {
      if (!active) return;
      setConnectionState('connected');
    };

    ws.onmessage = (event: MessageEvent<string>) => {
      if (!active) return;
      try {
        const frame = JSON.parse(event.data) as ReflexWsFrame;
        const sample = adaptReflexFrame(frame);
        const buf = ringBufferRef.current;
        buf.push(sample);
        if (buf.length > RING_BUFFER_CAPACITY) {
          buf.splice(0, buf.length - RING_BUFFER_CAPACITY);
        }
        latestFrameSeqRef.current = frame.frame_seq;
      } catch {
        // Ignore non-JSON frames defensively
      }
    };

    ws.onerror = () => {
      // Handled cleanly via state without throwing console errors on unmount
      if (!active) return;
      setConnectionState('closed');
    };

    ws.onclose = () => {
      if (!active) return;
      setConnectionState('closed');
    };

    const syncTimer = window.setInterval(() => {
      if (!active) return;
      const snapshot = ringBufferRef.current.slice();
      if (snapshot.length === 0) return;
      setSamples(snapshot);
      setFrameSeq(latestFrameSeqRef.current);

      const latest = snapshot[snapshot.length - 1];
      setTelemetryContext({
        gateStatus: latest.safetyState === 'SAFE_HOLD' ? 'SAFE_HOLD' : 'PASS',
        assetSha: REFLEX_DEFAULT_SHA,
      });
    }, HUD_SYNC_INTERVAL_MS);

    return () => {
      active = false;
      window.clearInterval(syncTimer);
      ws.onopen = null;
      ws.onmessage = null;
      ws.onerror = null;
      ws.onclose = null;
      if (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING) {
        ws.close(1000, 'route_unmount');
      }
      wsRef.current = null;
    };
  }, [setTelemetryContext]);

  const sendControl = useCallback((payload: Record<string, unknown>) => {
    const ws = wsRef.current;
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify(payload));
    }
  }, []);

  const handleTriggerSafeHold = useCallback(() => {
    sendControl({ action: 'trigger_safe_hold', reason: 'operator_manual_safe_hold' });
  }, [sendControl]);

  const handleInjectFault = useCallback(
    (fault: 'system1_latency' | 'system2_latency' | 'kinematic_bounds') => {
      sendControl({ action: 'inject_fault', fault });
    },
    [sendControl],
  );

  const handleReset = useCallback(() => {
    sendControl({ action: 'reset' });
  }, [sendControl]);

  const latest = samples[samples.length - 1];

  return (
    <section className="sl-stage" aria-label="Sightline Reflex Workspace" data-testid="reflex-page">
      <MmlIntroCard {...PRODUCT_MML.reflex} />
      <div className="sl-controls-bar">
        <div className="sl-field">
          <span className="sl-field-label">50 Hz WebSocket Stream</span>
          <span
            className={`sd-pill ${connectionState === 'connected' ? 'sd-pill--ok' : 'sd-pill--warn'}`}
            data-testid="reflex-ws-status"
          >
            {connectionState} · frame #{frameSeq}
          </span>
        </div>

        <div className="sl-field">
          <span className="sl-field-label">Invariant 3 Fault Injection</span>
          <div className="sl-btn-group">
            <button
              type="button"
              className="sd-btn"
              onClick={() => handleInjectFault('system1_latency')}
              data-testid="reflex-fault-sys1"
            >
              Spike Sys-1 (&gt;20ms)
            </button>
            <button
              type="button"
              className="sd-btn"
              onClick={() => handleInjectFault('system2_latency')}
              data-testid="reflex-fault-sys2"
            >
              Spike Sys-2 (&gt;200ms)
            </button>
            <button
              type="button"
              className="sd-btn"
              onClick={() => handleInjectFault('kinematic_bounds')}
              data-testid="reflex-fault-kinematic"
            >
              Breach Kinematics
            </button>
            <button
              type="button"
              className="sd-btn sl-btn-active"
              onClick={handleReset}
              data-testid="reflex-reset-btn"
            >
              Reset Nominal
            </button>
          </div>
        </div>
      </div>

      <div className="sl-kpi-strip">
        <div className="sl-kpi-tile">
          <span className="sl-kpi-name">Safety State</span>
          <span className="sl-kpi-val" data-testid="reflex-safety-state">
            {latest?.safetyState ?? 'CONNECTING'}
          </span>
        </div>
        <div className="sl-kpi-tile">
          <span className="sl-kpi-name">System-1 (&le;20ms)</span>
          <span className="sl-kpi-val">
            {latest ? `${latest.system1LatencyMs.toFixed(1)} ms` : '--'}
          </span>
        </div>
        <div className="sl-kpi-tile">
          <span className="sl-kpi-name">System-2 (&le;200ms)</span>
          <span className="sl-kpi-val">
            {latest ? `${latest.system2LatencyMs.toFixed(1)} ms` : '--'}
          </span>
        </div>
        <div className="sl-kpi-tile">
          <span className="sl-kpi-name">Tracking Error</span>
          <span className="sl-kpi-val">
            {latest ? `${latest.trackingErrorMm.toFixed(2)} mm` : '--'}
          </span>
        </div>
      </div>

      <ReflexTelemetryHUD
        samples={samples}
        budgetSystem1Ms={20.0}
        budgetSystem2Ms={200.0}
        onTriggerSafeHold={handleTriggerSafeHold}
      />
    </section>
  );
};

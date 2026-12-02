import React, { useEffect, useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { SensorSpectrumViewer } from '@mehtama1234/signal-vision-ui/vision';
import { sendEdgeHeartbeat } from '../api/client';
import { adaptEdgeChannels, adaptEdgeQuantization } from '../api/adapters';
import type { EdgeModality, QuantizationPrecision } from '../api/types';
import { useStudioStore } from '../store/useStudioStore';

const MODALITIES: Array<{ value: EdgeModality; label: string }> = [
  { value: 'sar_backscatter', label: 'SAR Backscatter Radar' },
  { value: 'event_camera', label: 'Event Camera Polarity' },
  { value: 'multispectral_earth', label: 'Multispectral Earth Obs' },
  { value: 'pathology_wsi', label: 'Pathology Whole-Slide' },
];

const PRECISIONS: QuantizationPrecision[] = ['FP32', 'FP16', 'FP8', 'INT4', 'FP4'];

export const EdgePage: React.FC = () => {
  const { edgeChannelOverrides, toggleEdgeChannel, setTelemetryContext } = useStudioStore();
  const [modality, setModality] = useState<EdgeModality>('sar_backscatter');
  const [ttaDriftScore, setTtaDriftScore] = useState<number>(0.34);
  const [precision, setPrecision] = useState<QuantizationPrecision>('INT4');
  const [accuracyDeltaPct, setAccuracyDeltaPct] = useState<number>(1.1);

  const edgeQuery = useQuery({
    queryKey: ['edge-heartbeat', modality, ttaDriftScore, precision, accuracyDeltaPct],
    queryFn: () =>
      sendEdgeHeartbeat({
        device_id: 'jetson-orin-nx-04',
        modality,
        tta_drift_score: ttaDriftScore,
        quantization_precision: precision,
        accuracy_delta_pct: accuracyDeltaPct,
        c2pa_verified: true,
      }),
    placeholderData: (prev) => prev,
  });

  const data = edgeQuery.data;

  useEffect(() => {
    if (data) {
      setTelemetryContext({
        gateStatus: data.gate_status,
        gateEvaluations: data.gate_evaluations,
        bundle: data.evidence_bundle,
        assetSha: data.evidence_bundle.input_sha256,
      });
    }
  }, [data, setTelemetryContext]);

  const channels = useMemo(
    () => (data ? adaptEdgeChannels(data.channels, edgeChannelOverrides) : []),
    [data, edgeChannelOverrides],
  );

  const quantization = useMemo(
    () => (data ? adaptEdgeQuantization(data.quantization) : null),
    [data],
  );

  return (
    <section className="sl-stage" aria-label="Sightline Edge Workspace" data-testid="edge-page">
      <div className="sl-controls-bar">
        <div className="sl-field">
          <label className="sl-field-label" htmlFor="edge-modality-select">
            Sensor Modality
          </label>
          <select
            id="edge-modality-select"
            className="sl-select"
            value={modality}
            onChange={(e) => setModality(e.target.value as EdgeModality)}
            data-testid="edge-modality-select"
          >
            {MODALITIES.map((m) => (
              <option key={m.value} value={m.value}>
                {m.label}
              </option>
            ))}
          </select>
        </div>

        <div className="sl-field">
          <label className="sl-field-label" htmlFor="edge-precision-select">
            Quantization
          </label>
          <select
            id="edge-precision-select"
            className="sl-select"
            value={precision}
            onChange={(e) => setPrecision(e.target.value as QuantizationPrecision)}
            data-testid="edge-precision-select"
          >
            {PRECISIONS.map((p) => (
              <option key={p} value={p}>
                {p}
              </option>
            ))}
          </select>
        </div>

        <div className="sl-field">
          <label className="sl-field-label" htmlFor="edge-drift-range">
            TTA Drift: {ttaDriftScore.toFixed(2)} (limit 0.75)
          </label>
          <input
            id="edge-drift-range"
            type="range"
            min={0}
            max={1}
            step={0.02}
            value={ttaDriftScore}
            onChange={(e) => setTtaDriftScore(Number(e.target.value))}
            className="sl-range"
            data-testid="edge-drift-slider"
          />
        </div>

        <div className="sl-field">
          <label className="sl-field-label" htmlFor="edge-delta-range">
            Quant Delta: {accuracyDeltaPct.toFixed(1)}% (limit 2.0%)
          </label>
          <input
            id="edge-delta-range"
            type="range"
            min={0}
            max={4}
            step={0.1}
            value={accuracyDeltaPct}
            onChange={(e) => setAccuracyDeltaPct(Number(e.target.value))}
            className="sl-range"
            data-testid="edge-delta-slider"
          />
        </div>
      </div>

      {edgeQuery.isError && (
        <div className="sl-status-banner sl-status-banner--error" role="alert">
          Edge heartbeat error: {(edgeQuery.error as Error).message}
        </div>
      )}

      {data && quantization && (
        <>
          <div className="sl-kpi-strip">
            <div className="sl-kpi-tile">
              <span className="sl-kpi-name">Deployment Verdict</span>
              <span className="sl-kpi-val" data-testid="edge-verdict">
                {data.verdict}
              </span>
            </div>
            <div className="sl-kpi-tile">
              <span className="sl-kpi-name">Weight Compression</span>
              <span className="sl-kpi-val">{data.quantization.weight_compression_x}x</span>
            </div>
            <div className="sl-kpi-tile">
              <span className="sl-kpi-name">NPU Latency</span>
              <span className="sl-kpi-val">{data.quantization.npu_latency_ms.toFixed(1)} ms</span>
            </div>
            <div className="sl-kpi-tile">
              <span className="sl-kpi-name">TTA Rollback</span>
              <span className="sl-kpi-val">
                {data.tta_rollback_triggered ? 'TRIGGERED' : 'SAFE'}
              </span>
            </div>
          </div>

          <SensorSpectrumViewer
            modality={data.modality}
            channels={channels}
            ttaDriftScore={data.metrics.tta_drift_score}
            ttaRollbackTriggered={data.tta_rollback_triggered}
            quantization={quantization}
            onToggleChannel={(channelId) => toggleEdgeChannel(channelId)}
          />
        </>
      )}
    </section>
  );
};

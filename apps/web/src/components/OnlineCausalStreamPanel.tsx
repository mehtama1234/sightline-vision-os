import React, { useEffect, useRef, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { streamSpatialChunk } from '../api/client';
import type { OnlineStreamInputMode } from '../api/types';
import { useStudioStore } from '../store/useStudioStore';

const MODE_OPTIONS: Array<{
  id: OnlineStreamInputMode;
  label: string;
  testId: string;
}> = [
  {
    id: 'unposed_uncalibrated',
    label: 'Unposed · Uncalibrated',
    testId: 'recosplat-mode-unposed-uncalibrated',
  },
  {
    id: 'unposed_calibrated',
    label: 'Unposed · Calibrated',
    testId: 'recosplat-mode-unposed-calibrated',
  },
  {
    id: 'posed_calibrated',
    label: 'Posed · Calibrated',
    testId: 'recosplat-mode-posed-calibrated',
  },
];

const CHUNK_VIEW_STEPS = [32, 64, 128, 256] as const;

export interface OnlineCausalStreamPanelProps {
  assetSha: string;
}

export const OnlineCausalStreamPanel: React.FC<OnlineCausalStreamPanelProps> = ({ assetSha }) => {
  const { setTelemetryContext } = useStudioStore();
  const hasInteractedRef = useRef(false);

  const [inputMode, setInputMode] = useState<OnlineStreamInputMode>('unposed_calibrated');
  const [accumulatedViews, setAccumulatedViews] = useState<(typeof CHUNK_VIEW_STEPS)[number]>(128);
  const [simulatePoseDrift, setSimulatePoseDrift] = useState<boolean>(false);

  const chunkIndex = Math.max(0, Math.floor(accumulatedViews / 8) - 1);

  const streamQuery = useQuery({
    queryKey: ['spatial-stream-chunk', assetSha, inputMode, accumulatedViews, simulatePoseDrift],
    queryFn: () =>
      streamSpatialChunk({
        asset_sha256: assetSha,
        session_id: 'recosplat-studio-session',
        input_mode: inputMode,
        chunk_index: chunkIndex,
        chunk_views: 8,
        accumulated_views: accumulatedViews,
        simulate_pose_drift: simulatePoseDrift,
      }),
    placeholderData: (prev) => prev,
  });

  const data = streamQuery.data;

  useEffect(() => {
    if (data && hasInteractedRef.current) {
      setTelemetryContext({
        gateStatus: data.gate_status,
        gateEvaluations: data.gate_evaluations,
        bundle: data.evidence_bundle,
        assetSha,
      });
    }
  }, [data, assetSha, setTelemetryContext]);

  const handleModeChange = (mode: OnlineStreamInputMode) => {
    hasInteractedRef.current = true;
    setInputMode(mode);
  };

  const handleViewsChange = (views: (typeof CHUNK_VIEW_STEPS)[number]) => {
    hasInteractedRef.current = true;
    setAccumulatedViews(views);
  };

  const handleTogglePoseDrift = () => {
    hasInteractedRef.current = true;
    setSimulatePoseDrift((prev) => !prev);
  };

  const isDriftBlocked =
    data !== undefined &&
    (data.gate_status !== 'PASS' || data.retroactive_revision_recommended);

  const residualBarPct = data
    ? Math.min(100, Math.round((data.render_and_compare.post_reco_residual_l1 / 0.35) * 100))
    : 0;
  const kvPct = data ? Math.min(100, data.kv_cache.kv_reduction_pct) : 0;

  return (
    <section
      className="sl-recosplat-panel"
      aria-label="Online Causal Stream (ReCoSplat)"
      data-testid="recosplat-stream-panel"
    >
      <div className="sl-recosplat-header">
        <div>
          <span className="sd-vision-eyebrow">
            ADR-006 · Online Causal 3DGS (ReCoSplat · arXiv:2603.09968)
          </span>
          <h3 className="sl-recosplat-title">
            Online Causal Stream — Anytime-Renderable Gaussian Map
          </h3>
          <p className="sl-recosplat-summary">
            Updates explicit 3D Gaussians in 8-view causal chunks by rendering the accumulated map
            into 3 RGB + 9 feature channels from each incoming pose and bounding attention memory
            with hybrid KV-cache compression.
          </p>
        </div>

        <span
          className={`sd-pill ${
            !data
              ? ''
              : data.gate_status === 'PASS'
                ? 'sd-pill--ok'
                : 'sd-pill--danger'
          }`}
          data-testid="recosplat-gate-pill"
        >
          {!data
            ? 'SYNCING...'
            : data.gate_status === 'PASS'
              ? 'PASS · ANYTIME RENDERABLE'
              : data.gate_status}
        </span>
      </div>

      <div className="sl-controls-bar">
        <div className="sl-field">
          <span className="sl-field-label">Input Mode</span>
          <div className="sl-btn-group" role="group" aria-label="ReCoSplat Input Mode">
            {MODE_OPTIONS.map((opt) => (
              <button
                key={opt.id}
                type="button"
                className={`sd-btn ${inputMode === opt.id ? 'sl-btn-active' : ''}`}
                aria-pressed={inputMode === opt.id}
                onClick={() => handleModeChange(opt.id)}
                data-testid={opt.testId}
              >
                {opt.label}
              </button>
            ))}
          </div>
        </div>

        <div className="sl-field">
          <span className="sl-field-label">Progressive Chunks (8 views/chunk)</span>
          <div className="sl-btn-group" role="group" aria-label="Progressive View Chunks">
            {CHUNK_VIEW_STEPS.map((views) => (
              <button
                key={views}
                type="button"
                className={`sd-btn ${accumulatedViews === views ? 'sl-btn-active' : ''}`}
                aria-pressed={accumulatedViews === views}
                onClick={() => handleViewsChange(views)}
                data-testid={`recosplat-chunk-${views}`}
              >
                {views} views
              </button>
            ))}
          </div>
        </div>

        <div className="sl-field">
          <span className="sl-field-label">Invariant 4 Boundary Test</span>
          <button
            type="button"
            className={`sd-btn ${simulatePoseDrift ? 'sl-btn-active' : ''}`}
            aria-pressed={simulatePoseDrift}
            onClick={handleTogglePoseDrift}
            data-testid="recosplat-pose-drift-btn"
          >
            {simulatePoseDrift ? 'Reset Nominal Pose' : 'Simulate Pose Drift'}
          </button>
        </div>
      </div>

      {streamQuery.isError && (
        <div className="sl-status-banner sl-status-banner--error" role="alert">
          Online stream error: {(streamQuery.error as Error).message}
        </div>
      )}

      {data && (
        <>
          <div className="sl-recosplat-pills">
            <span className="sd-pill" data-testid="recosplat-view-count">
              {data.accumulated_views} views · chunk #{data.chunk_index} ({data.chunk_views}/chunk)
            </span>
            <span className="sd-pill sd-pill--accent" data-testid="recosplat-fps-pill">
              {data.stream_fps.toFixed(1)} FPS stream · {data.viewport_fps.toFixed(0)} FPS viewport
            </span>
            <span className="sd-pill" data-testid="recosplat-vram-pill">
              {data.kv_cache.estimated_vram_gib.toFixed(2)} GiB VRAM (&lt;12 GiB cap)
            </span>
            <span className="sd-pill" data-testid="recosplat-splats-pill">
              {data.explicit_gaussian_count.toLocaleString()} explicit splats
            </span>
          </div>

          <div className="sl-recosplat-meters">
            <div className="sl-meter-card" data-testid="recosplat-reco-residual">
              <div className="sl-meter-top">
                <h4 className="sl-meter-heading">
                  Render-and-Compare ({data.render_and_compare.rendered_rgb_channels} RGB +{' '}
                  {data.render_and_compare.rendered_feature_channels}ch Features)
                </h4>
                <span className="sl-meter-value">
                  L1 {data.render_and_compare.post_reco_residual_l1.toFixed(3)} · Reproj{' '}
                  {data.reprojection_error_px.toFixed(2)} px
                </span>
              </div>
              <div className="sl-meter-track">
                <div
                  className={`sl-meter-fill ${
                    isDriftBlocked ? 'sl-meter-fill--danger' : 'sl-meter-fill--accent'
                  }`}
                  style={{ width: `${residualBarPct}%` }}
                />
              </div>
              <p className="sl-meter-caption">
                Pre-ReCo {data.render_and_compare.pre_reco_residual_l1.toFixed(3)} → Post-ReCo{' '}
                {data.render_and_compare.post_reco_residual_l1.toFixed(3)} (
                {data.render_and_compare.residual_reduction_pct.toFixed(1)}% local residual cut ·
                Scale var {data.metric_scale_variance_pct.toFixed(2)}%)
              </p>
            </div>

            <div className="sl-meter-card">
              <div className="sl-meter-top">
                <h4 className="sl-meter-heading">
                  Hybrid KV-Cache ({data.kv_cache.truncated_layers}/
                  {data.kv_cache.total_global_attention_layers} truncated +{' '}
                  {data.kv_cache.selective_retention_layers}/
                  {data.kv_cache.total_global_attention_layers} selective)
                </h4>
                <span className="sl-meter-value" data-testid="recosplat-kv-pct">
                  {data.kv_cache.kv_reduction_pct.toFixed(1)}% cut
                </span>
              </div>
              <div
                className="sl-meter-track"
                role="progressbar"
                aria-label="Hybrid KV-cache compression percentage"
                aria-valuemin={0}
                aria-valuemax={100}
                aria-valuenow={Math.round(kvPct)}
                data-testid="recosplat-kv-bar"
              >
                <div
                  className="sl-meter-fill sl-meter-fill--accent"
                  style={{ width: `${kvPct}%` }}
                />
              </div>
              <p className="sl-meter-caption">
                {data.kv_cache.compressed_kv_tokens.toLocaleString()} /{' '}
                {data.kv_cache.uncompressed_kv_tokens.toLocaleString()} KV tokens retained across 18
                global attention layers.
              </p>
            </div>
          </div>

          {isDriftBlocked && (
            <div
              className="sl-status-banner sl-status-banner--error"
              role="alert"
              data-testid="recosplat-drift-alert"
            >
              <strong>Invariant 4 Gate ({data.gate_status}):</strong>{' '}
              {data.revision_reason ||
                'Pose drift exceeded metric bounds. Retroactive revision recommended before resuming append-only causal updates.'}{' '}
              <code>retroactive_revision_recommended: {String(data.retroactive_revision_recommended)}</code>
            </div>
          )}
        </>
      )}
    </section>
  );
};

import React, { Suspense, lazy, useEffect, useRef, useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { AgenticProgramInspector } from '@mehtama1234/signal-desk-ui/vision';
import { adaptAgenticSearchToInspector } from '../api/adapters';
import { distillSafeHoldTrace, runAgenticSpatialSearch } from '../api/client';
import type { GateStatus } from '../api/types';
import { GOLDEN_ASSETS, useStudioStore } from '../store/useStudioStore';
import { MmlIntroCard } from '../components/MmlIntroCard';
import { AdaptiveSurgeonPanel } from '../components/AdaptiveSurgeonPanel';
import { PRODUCT_MML } from '../data/productMml';

const CvprLabToys = lazy(() => import('../components/CvprLabToys'));

interface AgenticPreset {
  id: 'reflection-pass' | 'scale-fail' | 'malicious-import';
  label: string;
  scriptSource: string;
  reprojectionErrorPx: number;
  metricScaleVariancePct: number;
  hasReflectionCue: boolean;
}

const AGENTIC_PRESETS: AgenticPreset[] = [
  {
    id: 'reflection-pass',
    label: 'Reflection Homography Pass',
    scriptSource:
      'mask = detect_reflection(frames)\npane_flow = fit_homography(frames, mask)\nresidual_px = verify_epipolar_residual(pane_flow)',
    reprojectionErrorPx: 0.85,
    metricScaleVariancePct: 1.9,
    hasReflectionCue: true,
  },
  {
    id: 'scale-fail',
    label: 'Single-View Scale Failure (Inv 4)',
    scriptSource:
      'depth = single_view_monodepth(frame)\nmesh = project_uncalibrated_points(depth)',
    reprojectionErrorPx: 0.9,
    metricScaleVariancePct: 38.0,
    hasReflectionCue: false,
  },
  {
    id: 'malicious-import',
    label: 'Malicious Import (AST Sandbox)',
    scriptSource: "import os\nos.system('id')\nmask = detect_reflection(frames)",
    reprojectionErrorPx: 0.85,
    metricScaleVariancePct: 1.9,
    hasReflectionCue: false,
  },
];

function gatePillClass(status: GateStatus): string {
  if (status === 'PASS') return 'sd-pill sd-pill--ok';
  if (status === 'CALIBRATION_REQUIRED') return 'sd-pill sd-pill--warn';
  return 'sd-pill sd-pill--danger';
}

export const AgenticPage: React.FC = () => {
  const queryClient = useQueryClient();
  const { activeAssetSha, setTelemetryContext, openResearchPillar } = useStudioStore();
  const assetSha = activeAssetSha || GOLDEN_ASSETS[0].sha256;

  // Part A: AST-Sandboxed Procedure Search state
  const [activePreset, setActivePreset] = useState<AgenticPreset['id']>('reflection-pass');
  const [scriptSource, setScriptSource] = useState<string>(AGENTIC_PRESETS[0].scriptSource);
  const [reprojectionErrorPx, setReprojectionErrorPx] = useState<number>(
    AGENTIC_PRESETS[0].reprojectionErrorPx,
  );
  const [metricScaleVariancePct, setMetricScaleVariancePct] = useState<number>(
    AGENTIC_PRESETS[0].metricScaleVariancePct,
  );
  const [hasReflectionCue, setHasReflectionCue] = useState<boolean>(
    AGENTIC_PRESETS[0].hasReflectionCue,
  );
  const [evaluatedScript, setEvaluatedScript] = useState<string>(AGENTIC_PRESETS[0].scriptSource);
  const [evaluatedReflectionCue, setEvaluatedReflectionCue] = useState<boolean>(
    AGENTIC_PRESETS[0].hasReflectionCue,
  );

  // Part B: Offline SAFE_HOLD Distillation state
  const [interlockReason, setInterlockReason] = useState<string>('system2_latency_exceeded_200ms');
  const [simSystem1Ms, setSimSystem1Ms] = useState<number>(14.5);
  const [simSystem2Ms, setSimSystem2Ms] = useState<number>(125.0);
  const [kinematicBoundsOk, setKinematicBoundsOk] = useState<boolean>(true);

  const autoRanRef = useRef(false);

  const searchMutation = useMutation({
    mutationFn: (payload: {
      asset_sha256: string;
      script_source: string;
      reprojection_error_px: number;
      metric_scale_variance_pct: number;
      has_reflection_cue: boolean;
    }) => runAgenticSpatialSearch(payload),
    onSuccess: (res, variables) => {
      setEvaluatedScript(variables.script_source);
      setEvaluatedReflectionCue(variables.has_reflection_cue);
      setTelemetryContext({
        gateStatus: res.gate_status,
        gateEvaluations: [],
        bundle: res.evidence_bundle,
        assetSha: res.evidence_bundle.input_sha256,
      });
      void queryClient.invalidateQueries({ queryKey: ['runs'] });
    },
  });

  const distillMutation = useMutation({
    mutationFn: (payload: {
      trace_sha256: string;
      interlock_reason: string;
      simulated_system1_ms: number;
      simulated_system2_ms: number;
      kinematic_bounds_ok: boolean;
    }) => distillSafeHoldTrace(payload),
    onSuccess: (res) => {
      setTelemetryContext({
        gateStatus: res.gate_status,
        gateEvaluations: [],
        bundle: res.evidence_bundle,
        assetSha: res.evidence_bundle.input_sha256,
      });
      void queryClient.invalidateQueries({ queryKey: ['runs'] });
    },
  });

  useEffect(() => {
    if (!autoRanRef.current) {
      autoRanRef.current = true;
      searchMutation.mutate({
        asset_sha256: assetSha,
        script_source: AGENTIC_PRESETS[0].scriptSource,
        reprojection_error_px: AGENTIC_PRESETS[0].reprojectionErrorPx,
        metric_scale_variance_pct: AGENTIC_PRESETS[0].metricScaleVariancePct,
        has_reflection_cue: AGENTIC_PRESETS[0].hasReflectionCue,
      });
      distillMutation.mutate({
        trace_sha256: GOLDEN_ASSETS[3].sha256,
        interlock_reason: 'system2_latency_exceeded_200ms',
        simulated_system1_ms: 14.5,
        simulated_system2_ms: 125.0,
        kinematic_bounds_ok: true,
      });
    }
  }, [assetSha, distillMutation, searchMutation]);

  const applyPreset = (preset: AgenticPreset) => {
    setActivePreset(preset.id);
    setScriptSource(preset.scriptSource);
    setReprojectionErrorPx(preset.reprojectionErrorPx);
    setMetricScaleVariancePct(preset.metricScaleVariancePct);
    setHasReflectionCue(preset.hasReflectionCue);
    searchMutation.mutate({
      asset_sha256: assetSha,
      script_source: preset.scriptSource,
      reprojection_error_px: preset.reprojectionErrorPx,
      metric_scale_variance_pct: preset.metricScaleVariancePct,
      has_reflection_cue: preset.hasReflectionCue,
    });
  };

  const handleRunSearch = () => {
    searchMutation.mutate({
      asset_sha256: assetSha,
      script_source: scriptSource,
      reprojection_error_px: reprojectionErrorPx,
      metric_scale_variance_pct: metricScaleVariancePct,
      has_reflection_cue: hasReflectionCue,
    });
  };

  const runDistillPreset = (mode: 'pass' | 'breach') => {
    const next =
      mode === 'pass'
        ? {
            reason: 'system2_latency_exceeded_200ms',
            s1: 14.5,
            s2: 125.0,
            bounds: true,
          }
        : {
            reason: 'kinematic_bounds_breach',
            s1: 24.0,
            s2: 240.0,
            bounds: false,
          };
    setInterlockReason(next.reason);
    setSimSystem1Ms(next.s1);
    setSimSystem2Ms(next.s2);
    setKinematicBoundsOk(next.bounds);
    distillMutation.mutate({
      trace_sha256: GOLDEN_ASSETS[3].sha256,
      interlock_reason: next.reason,
      simulated_system1_ms: next.s1,
      simulated_system2_ms: next.s2,
      kinematic_bounds_ok: next.bounds,
    });
  };

  const searchRes = searchMutation.data;
  const distillRes = distillMutation.data;
  const gateReason =
    typeof searchRes?.evidence_bundle.metrics?.gate_reason === 'string'
      ? searchRes.evidence_bundle.metrics.gate_reason
      : '';

  return (
    <section
      className="sl-stage"
      aria-label="Sightline ADR-005 Agentic Procedure Search and Offline Distillation Workbench"
      data-testid="agentic-page"
    >
      <MmlIntroCard {...PRODUCT_MML.agentic} />
      <div className="sl-status-banner" data-testid="adr005-disclosure">
        <strong>ADR-005 Proof-of-Contract Gate:</strong> AST denylist sandbox + non-compensatory
        Invariant 4 / Invariant 3 offline distillation contract check (no arbitrary code execution
        or online 50 Hz LLM loop). Evidence stays{' '}
        <code>draft_awaiting_meaning_review</code> with <code>claims_allowed: false</code>.{' '}
        <button
          type="button"
          className="sd-btn"
          onClick={() => openResearchPillar('pillar-09')}
          data-testid="agentic-open-survey09-btn"
        >
          Inspect Survey 09
        </button>
      </div>

      {/* ADR-007: Adaptive Geometric Surgeon & Cross-Task Skill Bank */}
      <AdaptiveSurgeonPanel assetSha={assetSha} />

      {/* Part A: Live AST-Sandboxed Procedure Search */}
      <section
        className="sl-gate-card"
        aria-label="Live ADR-005 Spatial Procedure Search"
        data-testid="agentic-search-panel"
      >
        <div className="sl-gate-top">
          <div>
            <span className="sd-vision-eyebrow">
              Part A · AST-Sandboxed Spatial Procedure Search (POST /v1/spatial/agentic-search)
            </span>
            <div className="sl-claim-coords">
              Active Asset SHA-256: {assetSha.slice(0, 16)}... · Invariant 4 thresholds: reproj
              &lt;= 2.5 px, scale variance &lt;= 5.0%
            </div>
          </div>
          {searchRes && (
            <span
              className={gatePillClass(searchRes.gate_status)}
              data-testid="agentic-search-gate-pill"
            >
              {searchRes.gate_status}
            </span>
          )}
        </div>

        <div className="sl-btn-group" role="group" aria-label="ADR-005 Procedure Search Presets">
          {AGENTIC_PRESETS.map((preset) => (
            <button
              key={preset.id}
              type="button"
              className={`sd-btn ${activePreset === preset.id ? 'sl-btn-active' : ''}`}
              onClick={() => applyPreset(preset)}
              data-testid={`agentic-preset-${preset.id}`}
            >
              {preset.label}
            </button>
          ))}
        </div>

        <div className="sl-field">
          <label htmlFor="agentic-script-editor" className="sl-field-label">
            Candidate Procedure Program (Python AST Checked)
          </label>
          <textarea
            id="agentic-script-editor"
            className="sl-code-textarea"
            rows={4}
            value={scriptSource}
            onChange={(e) => setScriptSource(e.target.value)}
            data-testid="agentic-script-editor"
          />
        </div>

        <div className="sl-controls-bar">
          <div className="sl-field">
            <label htmlFor="agentic-reproj-slider" className="sl-field-label">
              Reprojection Error ({reprojectionErrorPx.toFixed(2)} px)
            </label>
            <input
              id="agentic-reproj-slider"
              type="range"
              className="sl-range"
              min={0.1}
              max={6.0}
              step={0.05}
              value={reprojectionErrorPx}
              onChange={(e) => setReprojectionErrorPx(Number(e.target.value))}
            />
          </div>

          <div className="sl-field">
            <label htmlFor="agentic-scale-slider" className="sl-field-label">
              Metric Scale Variance ({metricScaleVariancePct.toFixed(1)}%)
            </label>
            <input
              id="agentic-scale-slider"
              type="range"
              className="sl-range"
              min={0.5}
              max={50.0}
              step={0.5}
              value={metricScaleVariancePct}
              onChange={(e) => setMetricScaleVariancePct(Number(e.target.value))}
            />
          </div>

          <label className="sl-checkbox-label">
            <input
              type="checkbox"
              checked={hasReflectionCue}
              onChange={(e) => setHasReflectionCue(e.target.checked)}
            />
            <span>Mirrored-Text Reflection Cue Detected</span>
          </label>

          <button
            type="button"
            className="sd-btn sl-btn-active"
            onClick={handleRunSearch}
            disabled={searchMutation.isPending}
            data-testid="agentic-search-run-btn"
          >
            {searchMutation.isPending ? 'Evaluating Gate...' : 'Evaluate Procedure Gate'}
          </button>
        </div>

        {searchMutation.isError && (
          <div className="sl-status-banner sl-status-banner--error" role="alert">
            Procedure search error: {(searchMutation.error as Error).message}
          </div>
        )}

        {searchRes && (
          <>
            <div className="sl-kpi-strip" data-testid="agentic-search-verdict">
              <div className="sl-kpi-tile">
                <span className="sl-kpi-name">Gate Status</span>
                <span className="sl-kpi-val" data-testid="agentic-verdict-status">
                  {searchRes.gate_status}
                </span>
              </div>
              <div className="sl-kpi-tile">
                <span className="sl-kpi-name">AST Sandbox</span>
                <span className="sl-kpi-val" data-testid="agentic-ast-safe">
                  {searchRes.ast_safe
                    ? 'AST SAFE'
                    : `BLOCKED (${searchRes.ast_violations.join(', ')})`}
                </span>
              </div>
              <div className="sl-kpi-tile">
                <span className="sl-kpi-name">Gate Reason</span>
                <span className="sl-kpi-val" data-testid="agentic-gate-reason">
                  {gateReason || 'verified'}
                </span>
              </div>
              <div className="sl-kpi-tile">
                <span className="sl-kpi-name">Script SHA-256</span>
                <span className="sl-kpi-val" data-testid="agentic-script-sha">
                  {searchRes.script_sha256.slice(0, 14)}...
                </span>
              </div>
            </div>

            <AgenticProgramInspector
              key={searchRes.script_sha256}
              {...adaptAgenticSearchToInspector(searchRes, evaluatedScript, evaluatedReflectionCue)}
            />
          </>
        )}
      </section>

      {/* Part B: Live Offline SAFE_HOLD Distillation */}
      <section
        className="sl-gate-card"
        aria-label="Live Offline SAFE_HOLD Policy Distillation"
        data-testid="agentic-distill-panel"
      >
        <div className="sl-gate-top">
          <div>
            <span className="sd-vision-eyebrow">
              Part B · Offline SAFE_HOLD Policy Distillation (POST /v1/reflex/distill-safehold)
            </span>
            <div className="sl-claim-coords">
              Invariant 3 budgets: System-1 &lt;= 20 ms · System-2 &lt;= 200 ms · Kinematic bounds
              must hold
            </div>
          </div>
          <div className="sl-btn-group">
            <span className="sd-pill sd-pill--accent" data-testid="distill-online-badge">
              online_50hz_agent_in_loop: false
            </span>
            {distillRes && (
              <span
                className={gatePillClass(distillRes.gate_status)}
                data-testid="distill-gate-pill"
              >
                {distillRes.gate_status}
              </span>
            )}
          </div>
        </div>

        <div className="sl-btn-group">
          <button
            type="button"
            className="sd-btn"
            onClick={() => runDistillPreset('pass')}
            data-testid="distill-preset-pass"
          >
            Preset: In-Budget Pass (14.5 / 125 ms)
          </button>
          <button
            type="button"
            className="sd-btn"
            onClick={() => runDistillPreset('breach')}
            data-testid="distill-preset-breach"
          >
            Preset: Latency & Kinematic Breach (SAFE_HOLD)
          </button>
        </div>

        <div className="sl-controls-bar">
          <div className="sl-field">
            <label htmlFor="distill-reason" className="sl-field-label">
              Interlock Reason
            </label>
            <input
              id="distill-reason"
              type="text"
              className="sl-text-input"
              value={interlockReason}
              onChange={(e) => setInterlockReason(e.target.value)}
            />
          </div>

          <div className="sl-field">
            <label htmlFor="distill-s1" className="sl-field-label">
              Sim System-1 ({simSystem1Ms.toFixed(1)} ms)
            </label>
            <input
              id="distill-s1"
              type="range"
              className="sl-range"
              min={5}
              max={35}
              step={0.5}
              value={simSystem1Ms}
              onChange={(e) => setSimSystem1Ms(Number(e.target.value))}
            />
          </div>

          <div className="sl-field">
            <label htmlFor="distill-s2" className="sl-field-label">
              Sim System-2 ({simSystem2Ms.toFixed(0)} ms)
            </label>
            <input
              id="distill-s2"
              type="range"
              className="sl-range"
              min={50}
              max={320}
              step={5}
              value={simSystem2Ms}
              onChange={(e) => setSimSystem2Ms(Number(e.target.value))}
            />
          </div>

          <label className="sl-checkbox-label">
            <input
              type="checkbox"
              checked={kinematicBoundsOk}
              onChange={(e) => setKinematicBoundsOk(e.target.checked)}
            />
            <span>Kinematic Bounds OK</span>
          </label>

          <button
            type="button"
            className="sd-btn sl-btn-active"
            onClick={() =>
              distillMutation.mutate({
                trace_sha256: GOLDEN_ASSETS[3].sha256,
                interlock_reason: interlockReason.trim().length >= 3 ? interlockReason : 'interlock',
                simulated_system1_ms: simSystem1Ms,
                simulated_system2_ms: simSystem2Ms,
                kinematic_bounds_ok: kinematicBoundsOk,
              })
            }
            disabled={distillMutation.isPending}
            data-testid="distill-run-btn"
          >
            {distillMutation.isPending ? 'Distilling...' : 'Run Offline Distillation Gate'}
          </button>
        </div>

        {distillMutation.isError && (
          <div className="sl-status-banner sl-status-banner--error" role="alert">
            Distillation error: {(distillMutation.error as Error).message}
          </div>
        )}

        {distillRes && (
          <div className="sl-kpi-strip" data-testid="distill-verdict">
            <div className="sl-kpi-tile">
              <span className="sl-kpi-name">Distillation Gate</span>
              <span className="sl-kpi-val" data-testid="distill-status-val">
                {distillRes.gate_status}
              </span>
            </div>
            <div className="sl-kpi-tile">
              <span className="sl-kpi-name">Checkpoint Approved</span>
              <span className="sl-kpi-val" data-testid="distill-approved-val">
                {distillRes.distilled_checkpoint_approved ? 'APPROVED' : 'REJECTED'}
              </span>
            </div>
            <div className="sl-kpi-tile">
              <span className="sl-kpi-name">Checkpoint ID</span>
              <span className="sl-kpi-val" data-testid="distill-checkpoint-id">
                {distillRes.checkpoint_id ?? 'NONE (BLOCKED)'}
              </span>
            </div>
            <div className="sl-kpi-tile">
              <span className="sl-kpi-name">Online 50 Hz Agent</span>
              <span className="sl-kpi-val">
                {String(distillRes.online_50hz_agent_in_loop)}
              </span>
            </div>
          </div>
        )}
      </section>

      {/* Part C: Interactive CVPR Zero-GPU Lab Toys */}
      <Suspense
        fallback={
          <div className="sl-status-banner">Loading Interactive CVPR Zero-GPU Lab 09 Toy...</div>
        }
      >
        <CvprLabToys />
      </Suspense>
    </section>
  );
};

export default AgenticPage;

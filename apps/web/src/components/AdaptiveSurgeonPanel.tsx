import React, { useEffect, useRef, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { fetchSkillBank, routeAdaptiveSurgeon } from '../api/client';
import type { AdaptiveRouteRequest, AdaptiveRoutingTier, GateStatus } from '../api/types';
import { useStudioStore } from '../store/useStudioStore';

type SurgeonScenarioId =
  | 'routine_corridor'
  | 'glass_reflection'
  | 'non_overlapping_buildings'
  | 'single_view_metric_depth';

interface SurgeonScenarioPreset {
  id: SurgeonScenarioId;
  testId: string;
  label: string;
  caption: string;
  highlightedTools: string[];
  buildPayload: (assetSha: string) => AdaptiveRouteRequest;
}

const SURGEON_SCENARIOS: SurgeonScenarioPreset[] = [
  {
    id: 'routine_corridor',
    testId: 'adaptive-scenario-routine',
    label: 'Routine Corridor · Fast ReCoSplat (22 ms)',
    caption: 'Tier 1 routine scene passes Invariant 4 directly at zero agent cost.',
    highlightedTools: [],
    buildPayload: (assetSha) => ({
      asset_sha256: assetSha,
      scenario_id: 'routine_corridor',
      cue_type: 'routine',
      force_tier3: false,
      baseline_error: 0.85,
      reprojection_error_px: 0.85,
      metric_scale_variance_pct: 1.6,
      viewport_fps: 92.0,
    }),
  },
  {
    id: 'glass_reflection',
    testId: 'adaptive-scenario-glass',
    label: 'Glass Reflection · Distilled Skill Hit (5.8×)',
    caption: 'Tier 2 matches SHA-256 skill (SAM 3 + AllTracker + PaneHomography) on LayeredFlow.',
    highlightedTools: ['AllTracker'],
    buildPayload: (assetSha) => ({
      asset_sha256: assetSha,
      scenario_id: 'glass_reflection',
      cue_type: 'glass_reflection',
      force_tier3: false,
      baseline_error: 5.8,
      candidate_error: 1.0,
      reprojection_error_px: 0.92,
      metric_scale_variance_pct: 1.8,
      viewport_fps: 90.0,
    }),
  },
  {
    id: 'non_overlapping_buildings',
    testId: 'adaptive-scenario-nonoverlap',
    label: 'Non-Overlapping Buildings · Agentic Surgeon (2.8° vs 65.7°)',
    caption:
      'Tier 3 AST-sandboxed synthesis composes GeoCalib + StructuralPrior + PnP (roof crossbars, sundial south, entrance west).',
    highlightedTools: ['GeoCalib'],
    buildPayload: (assetSha) => ({
      asset_sha256: assetSha,
      scenario_id: 'non_overlapping_buildings',
      cue_type: 'non_overlapping_views',
      force_tier3: true,
      candidate_tools: ['GeoCalib', 'StructuralPrior', 'PnP'],
      candidate_script:
        'calib = run_geocalib(frames)\npriors = extract_roof_and_sundial_priors(frames, calib)\nrotation = solve_pnp_relative_rotation(priors, calib)',
      baseline_error: 65.7,
      candidate_error: 2.8,
      reprojection_error_px: 1.05,
      metric_scale_variance_pct: 2.1,
      viewport_fps: 90.0,
    }),
  },
  {
    id: 'single_view_metric_depth',
    testId: 'adaptive-scenario-singleview',
    label: 'Single-View Metric Depth · Anti-Degradation Guard',
    caption:
      'HAMMER 0.96× failure boundary: uncalibrated single-view candidate error exceeds baseline, so Invariant 4 preserves baseline.',
    highlightedTools: ['GeoCalib'],
    buildPayload: (assetSha) => ({
      asset_sha256: assetSha,
      scenario_id: 'single_view_metric_depth',
      cue_type: 'single_view_metric_depth',
      force_tier3: true,
      candidate_tools: ['MoGe-3', 'GeoCalib'],
      candidate_script:
        'calib = run_geocalib(frame)\ndepth = run_moge3_single_view(frame, calib)\nscale = estimate_monocular_scale(depth)',
      baseline_error: 0.96,
      candidate_error: 1.04,
      reprojection_error_px: 1.1,
      metric_scale_variance_pct: 18.5,
      viewport_fps: 90.0,
    }),
  },
];

const COMPOSITION_ROWS = [
  {
    tool: 'GeoCalib',
    rate: '99%',
    barWidth: 168,
    target: 'Relative Rotation (99%) · DIODE (99%) · HAMMER (97%)',
    y: 36,
  },
  {
    tool: 'FoundationStereo',
    rate: '100%',
    barWidth: 170,
    target: 'Static View Synthesis (Mip-NeRF 360 +1.15 dB)',
    y: 82,
  },
  {
    tool: 'AllTracker',
    rate: '57%',
    barWidth: 97,
    target: 'Optical Flow (LayeredFlow 5.8×)',
    y: 128,
  },
  {
    tool: 'MediaPipe',
    rate: '84%',
    barWidth: 143,
    target: '2D EgoPoints Tracking (egocentric anchors)',
    y: 174,
  },
] as const;

function tierPillClass(tier: AdaptiveRoutingTier): string {
  if (tier === 'FAST_RECOSPLAT') return 'sd-pill sd-pill--ok';
  if (tier === 'DISTILLED_SKILL_HIT') return 'sd-pill sd-pill--accent';
  return 'sd-pill sd-pill--warn';
}

function gatePillClass(status: GateStatus): string {
  if (status === 'PASS') return 'sd-pill sd-pill--ok';
  if (status === 'CALIBRATION_REQUIRED') return 'sd-pill sd-pill--warn';
  return 'sd-pill sd-pill--danger';
}

export interface AdaptiveSurgeonPanelProps {
  assetSha: string;
}

export const AdaptiveSurgeonPanel: React.FC<AdaptiveSurgeonPanelProps> = ({ assetSha }) => {
  const queryClient = useQueryClient();
  const { setTelemetryContext } = useStudioStore();
  const hasInteractedRef = useRef(false);

  const [activeScenarioId, setActiveScenarioId] = useState<SurgeonScenarioId>('routine_corridor');
  const activeScenario =
    SURGEON_SCENARIOS.find((item) => item.id === activeScenarioId) ?? SURGEON_SCENARIOS[0];

  const routeQuery = useQuery({
    queryKey: ['spatial-adaptive-route', assetSha, activeScenarioId],
    queryFn: () => routeAdaptiveSurgeon(activeScenario.buildPayload(assetSha)),
    placeholderData: (prev) => prev,
  });

  const skillBankQuery = useQuery({
    queryKey: ['spatial-skill-bank'],
    queryFn: fetchSkillBank,
  });

  const routeData = routeQuery.data;
  const skillBank = skillBankQuery.data;

  useEffect(() => {
    if (routeData && hasInteractedRef.current) {
      setTelemetryContext({
        gateStatus: routeData.gate_status,
        gateEvaluations: routeData.gate_evaluations,
        bundle: routeData.evidence_bundle,
        assetSha,
      });
    }
  }, [routeData, assetSha, setTelemetryContext]);

  useEffect(() => {
    if (routeData?.skill_promoted) {
      void queryClient.invalidateQueries({ queryKey: ['spatial-skill-bank'] });
    }
  }, [routeData?.skill_promoted, routeData?.promoted_skill_id, queryClient]);

  const handleSelectScenario = (scenarioId: SurgeonScenarioId) => {
    hasInteractedRef.current = true;
    setActiveScenarioId(scenarioId);
  };

  const guardActive = Boolean(
    routeData?.anti_degradation_guard.triggered && routeData?.baseline_preserved,
  );

  return (
    <section
      className="sl-recosplat-panel sl-surgeon-panel"
      aria-label="Adaptive Geometric Surgeon and Cross-Task Skill Bank"
      data-testid="adaptive-surgeon-panel"
    >
      <div className="sl-recosplat-header">
        <div>
          <span className="sd-vision-eyebrow">
            ADR-007 · Adaptive Geometric Surgeon &amp; Cross-Task Skill Bank (arXiv:2612.06322)
          </span>
          <h3 className="sl-recosplat-title">
            3-Tier Adaptive Compute Router &amp; Anti-Degradation Guard
          </h3>
          <p className="sl-recosplat-summary">
            Routes routine scenes to 22 ms ReCoSplat, replays SHA-256 cross-task skills in 45 ms on
            known edge cues, and runs AST-sandboxed synthesis only on novel failures. Limits
            addressed: <code>information</code> and <code>boundary_constraint</code>.
          </p>
        </div>

        <div className="sl-recosplat-pills">
          {routeData && (
            <>
              <span className={tierPillClass(routeData.tier)} data-testid="adaptive-tier-pill">
                {routeData.tier}
              </span>
              <span
                className={gatePillClass(routeData.gate_status)}
                data-testid="adaptive-gate-pill"
              >
                {routeData.gate_status}
              </span>
              <span className="sd-pill" data-testid="adaptive-latency-pill">
                {routeData.latency_ms.toFixed(0)} ms
              </span>
              <span
                className={`sd-pill ${guardActive ? 'sd-pill--warn' : 'sd-pill--ok'}`}
                data-testid="adaptive-guard-badge"
              >
                {guardActive ? 'GUARD ACTIVE · BASELINE PRESERVED' : 'GUARD STANDBY'}
              </span>
            </>
          )}
        </div>
      </div>

      {/* 4-Scenario Router Switcher */}
      <div className="sl-controls-bar">
        <div className="sl-field">
          <span className="sl-field-label">
            Live Routing Scenarios (POST /v1/spatial/adaptive-route)
          </span>
          <div className="sl-btn-group" role="group" aria-label="Adaptive router scenarios">
            {SURGEON_SCENARIOS.map((scenario) => (
              <button
                key={scenario.id}
                type="button"
                className={`sd-btn ${activeScenarioId === scenario.id ? 'sl-btn-active' : ''}`}
                aria-pressed={activeScenarioId === scenario.id}
                onClick={() => handleSelectScenario(scenario.id)}
                data-testid={scenario.testId}
              >
                {scenario.label}
              </button>
            ))}
          </div>
        </div>
      </div>

      <p className="sl-meter-caption">{activeScenario.caption}</p>

      {/* Anti-Degradation Guard Alert */}
      {guardActive && routeData && (
        <div
          className="sl-status-banner sl-status-banner--error"
          role="alert"
          data-testid="adaptive-guard-alert"
        >
          <strong>Anti-Degradation Guard Active ({routeData.gate_status}):</strong> Candidate error
          ({routeData.anti_degradation_guard.candidate_error.toFixed(2)}) or Invariant 4 scale
          variance ({routeData.metric_scale_variance_pct.toFixed(1)}%) breached bounds against
          baseline ({routeData.anti_degradation_guard.baseline_error.toFixed(2)}). Overwrite blocked
          with <code>baseline_preserved: true</code> and <code>skill_promoted: false</code>.
        </div>
      )}

      {/* Live Routing Telemetry Strip */}
      {routeData && (
        <div className="sl-kpi-strip" aria-label="Adaptive router telemetry">
          <div className="sl-kpi-tile">
            <span className="sl-kpi-name">Tools Composed</span>
            <span className="sl-kpi-val">{routeData.tools_invoked.join(' + ')}</span>
          </div>
          <div className="sl-kpi-tile">
            <span className="sl-kpi-name">Error (Base → Cand)</span>
            <span className="sl-kpi-val">
              {routeData.anti_degradation_guard.baseline_error.toFixed(2)} →{' '}
              {routeData.anti_degradation_guard.candidate_error.toFixed(2)}
            </span>
          </div>
          <div className="sl-kpi-tile">
            <span className="sl-kpi-name">Invariant 4 (Reproj / Scale)</span>
            <span className="sl-kpi-val">
              {routeData.reprojection_error_px.toFixed(2)} px ·{' '}
              {routeData.metric_scale_variance_pct.toFixed(1)}%
            </span>
          </div>
          <div className="sl-kpi-tile">
            <span className="sl-kpi-name">Evidence Bundle SHA-256</span>
            <span className="sl-kpi-val">
              {routeData.evidence_bundle.bundle_sha256.slice(0, 14)}…
            </span>
          </div>
        </div>
      )}

      {/* Token-Styled Cross-Task Composition SVG */}
      <div className="sl-surgeon-diagram-wrap">
        <div className="sl-meter-top">
          <span className="sl-meter-heading">
            Cross-Task Tool Composition Frequencies (arXiv:2612.06322 · 12-Tool Container)
          </span>
          <span className="sl-meter-value">
            {skillBank ? `${skillBank.container_tools.length} tools registered` : '12 tools'}
          </span>
        </div>
        <svg
          viewBox="0 0 640 212"
          role="img"
          aria-label="Cross-Task Tool Composition Frequencies: GeoCalib 99%, FoundationStereo 100%, AllTracker 57%, MediaPipe 84%"
          focusable="false"
          className="sl-surgeon-svg"
          data-testid="adaptive-composition-svg"
        >
          <rect x="1" y="1" width="638" height="210" rx="6" className="sl-svg-bg sl-svg-stroke" />
          <text x="16" y="20" className="sl-svg-muted-text">
            SOURCE TOOL
          </text>
          <text x="160" y="20" className="sl-svg-muted-text">
            EMPIRICAL INVOCATION RATE
          </text>
          <text x="382" y="20" className="sl-svg-muted-text">
            CROSS-TASK TARGET BENCHMARK
          </text>

          {COMPOSITION_ROWS.map((row) => {
            const isHighlighted = activeScenario.highlightedTools.includes(row.tool);
            return (
              <g key={row.tool}>
                <rect
                  x="14"
                  y={row.y - 12}
                  width="132"
                  height="30"
                  rx="4"
                  className={isHighlighted ? 'sl-svg-accent-soft sl-svg-accent' : 'sl-svg-panel sl-svg-stroke'}
                />
                <text x="24" y={row.y + 7} className="sl-svg-label">
                  {row.tool}
                </text>

                <rect
                  x="160"
                  y={row.y - 4}
                  width="170"
                  height="14"
                  rx="3"
                  className="sl-svg-panel sl-svg-stroke"
                />
                <rect
                  x="160"
                  y={row.y - 4}
                  width={row.barWidth}
                  height="14"
                  rx="3"
                  className={isHighlighted ? 'sl-svg-accent-fill' : 'sl-svg-ink-fill'}
                />
                <text x="338" y={row.y + 7} className="sl-svg-mono">
                  {row.rate}
                </text>

                <text x="382" y={row.y + 7} className="sl-svg-muted-text">
                  {row.target}
                </text>
              </g>
            );
          })}
        </svg>
      </div>

      {/* Live Cross-Task Skill Bank */}
      <div className="sl-surgeon-bank-section">
        <div className="sl-meter-top">
          <span className="sl-meter-heading">
            Live Cross-Task Skill Bank (GET /v1/spatial/skill-bank)
          </span>
          <span className="sl-meter-value">
            {skillBank
              ? `${skillBank.total_skills} verified (${skillBank.builtin_count} builtin · ${skillBank.promoted_count} promoted)`
              : 'Loading skill bank…'}
          </span>
        </div>

        <ul className="sl-surgeon-skill-grid" data-testid="adaptive-skill-bank-list">
          {(skillBank?.skills ?? []).map((skill) => (
            <li key={skill.skill_id} className="sl-surgeon-skill-card">
              <div className="sl-surgeon-skill-top">
                <strong className="sl-surgeon-skill-cue">{skill.cue_type}</strong>
                <span
                  className={`sd-pill ${
                    skill.source === 'promoted' ? 'sd-pill--accent' : 'sd-pill--ok'
                  }`}
                >
                  {skill.source} · {skill.expected_latency_ms.toFixed(0)} ms
                </span>
              </div>
              <div className="sl-surgeon-tools">{skill.tools.join(' + ')}</div>
              <div className="sl-meter-caption">{skill.benchmark_gain}</div>
              <code className="sl-surgeon-sha">sha256:{skill.script_sha256.slice(0, 16)}…</code>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
};

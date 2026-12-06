import React, { useEffect, useRef, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { fetchRuns, runFlywheelChain } from '../api/client';
import type { FlywheelStep, GateStatus } from '../api/types';
import { GOLDEN_ASSETS, useStudioStore } from '../store/useStudioStore';

const FLYWHEEL_DEFAULT_SHA = GOLDEN_ASSETS[0].sha256;

function gatePillClass(status: GateStatus): string {
  if (status === 'PASS') return 'sd-pill sd-pill--ok';
  if (status === 'CALIBRATION_REQUIRED') return 'sd-pill sd-pill--warn';
  return 'sd-pill sd-pill--danger';
}

export const FlywheelPage: React.FC = () => {
  const queryClient = useQueryClient();
  const { setTelemetryContext } = useStudioStore();
  const [selectedStepIndex, setSelectedStepIndex] = useState<number>(3);
  const autoRanRef = useRef<boolean>(false);

  const runsQuery = useQuery({
    queryKey: ['runs', 'all'],
    queryFn: () => fetchRuns({ limit: 12 }),
  });

  const chainMutation = useMutation({
    mutationFn: () =>
      runFlywheelChain({
        asset_sha256: FLYWHEEL_DEFAULT_SHA,
        view_count: 24,
        question: 'Verify warehouse pallet count and safety clearance after Shield check.',
        shield_policy: 'strict',
        redaction_policy_version: 'v2.0',
      }),
    onSuccess: (res) => {
      const targetStep = res.steps[res.steps.length - 1] ?? res.steps[0];
      if (targetStep) {
        setSelectedStepIndex(targetStep.step_index);
        setTelemetryContext({
          gateStatus: targetStep.gate_status,
          gateEvaluations: [],
          bundle: targetStep.evidence_bundle,
          assetSha: targetStep.evidence_bundle.input_sha256,
        });
      }
      void queryClient.invalidateQueries({ queryKey: ['runs', 'all'] });
    },
  });

  useEffect(() => {
    if (!autoRanRef.current) {
      autoRanRef.current = true;
      chainMutation.mutate();
    }
  }, [chainMutation]);

  const chain = chainMutation.data;

  const handleSelectStage = (step: FlywheelStep) => {
    setSelectedStepIndex(step.step_index);
    setTelemetryContext({
      gateStatus: step.gate_status,
      gateEvaluations: [],
      bundle: step.evidence_bundle,
      assetSha: step.evidence_bundle.input_sha256,
    });
  };

  return (
    <section
      className="sl-stage"
      aria-label="Sightline Cross-Product Flywheel Workspace"
      data-testid="flywheel-page"
    >
      <div className="sl-controls-bar">
        <div className="sl-field sl-field--grow">
          <span className="sl-field-label">Cross-Product Provenance Chain</span>
          <span className="sl-claim-coords">
            Spatial → Reflex → Shield → Verify (cryptographic parent_bundle_sha256 lineage)
          </span>
        </div>

        <button
          type="button"
          className="sd-btn sl-btn-active"
          onClick={() => chainMutation.mutate()}
          disabled={chainMutation.isPending}
          data-testid="flywheel-run-btn"
        >
          {chainMutation.isPending ? 'Running Chain...' : 'Run Flywheel Chain'}
        </button>
      </div>

      {chainMutation.isError && (
        <div className="sl-status-banner sl-status-banner--error" role="alert">
          Flywheel chain error: {(chainMutation.error as Error).message}
        </div>
      )}

      {chain && (
        <>
          <div className="sl-kpi-strip">
            <div className="sl-kpi-tile">
              <span className="sl-kpi-name">Chain ID</span>
              <span className="sl-kpi-val" data-testid="flywheel-chain-id">
                {chain.chain_id}
              </span>
            </div>
            <div className="sl-kpi-tile">
              <span className="sl-kpi-name">Overall Gate</span>
              <div>
                <span
                  className={gatePillClass(chain.overall_gate_status)}
                  data-testid="flywheel-overall-gate"
                >
                  {chain.overall_gate_status}
                </span>
              </div>
            </div>
            <div className="sl-kpi-tile">
              <span className="sl-kpi-name">Lineage Verified</span>
              <span className="sl-kpi-val" data-testid="flywheel-lineage-verified">
                {chain.lineage_verified ? 'VERIFIED' : 'BROKEN'}
              </span>
            </div>
            <div className="sl-kpi-tile">
              <span className="sl-kpi-name">Linked Stages</span>
              <span className="sl-kpi-val">
                {chain.steps.length} stages · {chain.flywheel_links.length} links
              </span>
            </div>
          </div>

          <div
            className="sl-flywheel-chain"
            role="group"
            aria-label="Selectable Flywheel 4-Stage Pipeline"
          >
            {chain.steps.map((step) => {
              const isSelected = step.step_index === selectedStepIndex;
              return (
                <button
                  key={step.run_id}
                  type="button"
                  className={`sl-flywheel-stage ${isSelected ? 'sl-flywheel-stage--active' : ''}`}
                  onClick={() => handleSelectStage(step)}
                  data-testid={`flywheel-stage-${step.product}`}
                >
                  <div className="sl-run-meta">
                    <span className="sl-flywheel-arrow">
                      Stage {step.step_index + 1} · {step.product.toUpperCase()}
                    </span>
                    <span className={gatePillClass(step.gate_status)}>{step.gate_status}</span>
                  </div>
                  <div className="sl-gate-name">{step.run_id}</div>
                  <div className="sl-flywheel-hash">
                    bundle:{' '}
                    <span data-testid={`flywheel-stage-${step.product}-bundle`}>
                      {step.bundle_sha256}
                    </span>
                  </div>
                  <div className="sl-flywheel-hash">
                    parent:{' '}
                    <span data-testid={`flywheel-stage-${step.product}-parent`}>
                      {step.parent_bundle_sha256 ?? 'ROOT'}
                    </span>
                  </div>
                </button>
              );
            })}
          </div>
        </>
      )}

      <section className="sl-gate-card" data-testid="flywheel-runs-history">
        <div className="sl-gate-top">
          <span className="sd-vision-eyebrow">Persisted Run History (GET /v1/runs)</span>
          <span className="sl-claim-coords">
            {runsQuery.data ? `${runsQuery.data.total} runs persisted` : 'Loading...'}
          </span>
        </div>
        <ul className="sl-runs-list">
          {(runsQuery.data?.runs ?? []).slice(0, 8).map((run) => (
            <li key={run.run_id} className="sl-run-item">
              <div className="sl-run-meta">
                <span className="sl-gate-name">
                  [{run.product.toUpperCase()}] {run.run_id}
                </span>
                <span className={gatePillClass(run.gate_status)}>{run.gate_status}</span>
              </div>
              <span className="sl-claim-coords">
                mode {run.worker_mode} · bundle {run.bundle_sha256.slice(0, 18)}...
              </span>
            </li>
          ))}
        </ul>
      </section>
    </section>
  );
};

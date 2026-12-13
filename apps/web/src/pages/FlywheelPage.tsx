import React, { useEffect, useMemo, useRef, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { FlywheelLineageGraph } from '@mehtama1234/signal-desk-ui/vision';
import { adaptFlywheelChainNodes } from '../api/adapters';
import {
  fetchResearchTrace,
  fetchRuns,
  runFlywheelChain,
  runGraphicsFlywheelChain,
  uploadAsset,
} from '../api/client';
import type {
  FlywheelStep,
  GateStatus,
  GraphicsChainStep,
  ProductName,
  ResearchTraceResponse,
  SpatialCoordinateContract,
} from '../api/types';
import { GOLDEN_ASSETS, useStudioStore } from '../store/useStudioStore';
import { AssetDropzone } from '../components/AssetDropzone';
import { MmlIntroCard } from '../components/MmlIntroCard';
import { PRODUCT_MML } from '../data/productMml';

const FLYWHEEL_DEFAULT_SHA = GOLDEN_ASSETS[0].sha256;
const FLYWHEEL_PRODUCTS = ['spatial', 'reflex', 'shield', 'verify'] as const;

const IDENTITY_4X4 = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1];
const IDENTITY_3X3 = [1, 0, 0, 0, 1, 0, 0, 0, 1];

async function sha256Float64Le(values: number[]): Promise<string> {
  const buf = new ArrayBuffer(values.length * 8);
  const view = new DataView(buf);
  values.forEach((v, idx) => view.setFloat64(idx * 8, v, true));
  const digest = await crypto.subtle.digest('SHA-256', buf);
  return Array.from(new Uint8Array(digest))
    .map((b) => b.toString(16).padStart(2, '0'))
    .join('');
}

async function buildSpatialV2Contract(
  sourceSha256: string,
  calibrationEvidenceSha256: string,
): Promise<SpatialCoordinateContract> {
  const [worldSha, pixelSha] = await Promise.all([
    sha256Float64Le(IDENTITY_4X4),
    sha256Float64Le(IDENTITY_3X3),
  ]);
  return {
    contract_version: 'fleet-spatial-v2',
    source_asset_sha256: sourceSha256,
    pixel_dimensions: [1920, 1080],
    frame_id: 'capture/camera-01',
    task_frame_id: 'robot/base',
    up_axis: 'Z',
    handedness: 'right',
    meters_per_unit: 1.0,
    transform_to_task_frame: {
      encoding: '4x4-row-major-f64-le',
      matrix: IDENTITY_4X4,
      sha256: worldSha,
      direction: 'source_to_task',
    },
    calibration_id: `cal-ui-${sourceSha256.slice(0, 8)}`,
    calibration_uncertainty_m: 0.001,
    calibration_valid_until_utc: '2099-01-01T00:00:00Z',
    capture_timestamp_value: 0,
    capture_timestamp_unit: 'ms',
    clock_domain: 'device_monotonic',
    clock_id: 'camera-01-monotonic',
    synchronization_uncertainty_ms: 0.25,
    calibration_evidence_sha256: calibrationEvidenceSha256,
    pixel_grid_provenance: {
      grid_asset_sha256: sourceSha256,
      grid_pixel_dimensions: [1920, 1080],
      grid_to_capture_pixel: {
        encoding: '3x3-row-major-f64-le',
        matrix: IDENTITY_3X3,
        sha256: pixelSha,
        direction: 'grid_to_capture_pixel',
      },
    },
  };
}

function gatePillClass(status: GateStatus): string {
  if (status === 'PASS') return 'sd-pill sd-pill--ok';
  if (status === 'CALIBRATION_REQUIRED') return 'sd-pill sd-pill--warn';
  return 'sd-pill sd-pill--danger';
}

export const FlywheelPage: React.FC = () => {
  const queryClient = useQueryClient();
  const { setTelemetryContext } = useStudioStore();
  const [selectedStepIndex, setSelectedStepIndex] = useState<number>(3);
  const [selectedFleetStepIndex, setSelectedFleetStepIndex] = useState<number>(8);
  const [uploadedSourceSha, setUploadedSourceSha] = useState<string>(FLYWHEEL_DEFAULT_SHA);
  const [uploadedSourceName, setUploadedSourceName] = useState<string>(GOLDEN_ASSETS[0].label);
  const autoRanRef = useRef<boolean>(false);

  const runsQuery = useQuery({
    queryKey: ['runs', 'all'],
    queryFn: () => fetchRuns({ limit: 12 }),
  });

  const researchTracesQuery = useQuery({
    queryKey: ['research-traces', 'flywheel'],
    queryFn: async (): Promise<Partial<Record<ProductName, ResearchTraceResponse>>> => {
      const entries = await Promise.all(
        FLYWHEEL_PRODUCTS.map(async (product) => [product, await fetchResearchTrace(product)] as const),
      );
      return Object.fromEntries(entries);
    },
    staleTime: 60_000,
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

  const uploadSourceMutation = useMutation({
    mutationFn: (file: File) => uploadAsset(file, 'image', true),
    onSuccess: (res) => {
      setUploadedSourceSha(res.payload_sha256);
      setUploadedSourceName(res.filename);
    },
  });

  const graphicsChainMutation = useMutation({
    mutationFn: async () => {
      const calPayload = JSON.stringify({
        camera: 'camera-01',
        source_sha256: uploadedSourceSha,
        recorded_at: new Date().toISOString(),
      });
      const calFile = new File([calPayload], 'camera-calibration.json', {
        type: 'application/json',
      });
      const calUpload = await uploadAsset(calFile, 'calibration', true);
      const spatialContract = await buildSpatialV2Contract(
        uploadedSourceSha,
        calUpload.payload_sha256,
      );
      return runGraphicsFlywheelChain({
        asset_sha256: uploadedSourceSha,
        view_count: 24,
        spatial_contract: spatialContract,
        question: 'Verify grounded Sightline -> Lumen -> Sightline fleet handoff evidence.',
        shield_policy: 'strict',
      });
    },
    onSuccess: (res) => {
      const lastIdx = Math.max(0, res.steps.length - 1);
      const lastStep = res.steps[lastIdx];
      if (lastStep) {
        setSelectedFleetStepIndex(lastIdx);
        setTelemetryContext({
          gateStatus: lastStep.gate_status,
          gateEvaluations: [],
          bundle: lastStep.evidence_bundle,
          assetSha: lastStep.evidence_bundle.input_sha256,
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
  const fleetChain = graphicsChainMutation.data;
  const lineageNodes = useMemo(
    () => (chain ? adaptFlywheelChainNodes(chain.steps, researchTracesQuery.data ?? {}) : []),
    [chain, researchTracesQuery.data],
  );

  const handleSelectStage = (step: FlywheelStep) => {
    setSelectedStepIndex(step.step_index);
    setTelemetryContext({
      gateStatus: step.gate_status,
      gateEvaluations: [],
      bundle: step.evidence_bundle,
      assetSha: step.evidence_bundle.input_sha256,
    });
  };

  const handleSelectFleetStage = (step: GraphicsChainStep, idx: number) => {
    setSelectedFleetStepIndex(idx);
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
      <MmlIntroCard {...PRODUCT_MML.flywheel} />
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

      <AssetDropzone
        productTag="spatial"
        testIdPrefix="flywheel-dropzone"
        onUploaded={(res) => {
          setUploadedSourceSha(res.payload_sha256);
          setUploadedSourceName(res.filename);
        }}
      />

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

          <FlywheelLineageGraph
            nodes={lineageNodes}
            selectedNodeId={chain.steps[selectedStepIndex]?.run_id}
            onSelectNode={(nodeId) => {
              const target = chain.steps.find((step) => step.run_id === nodeId);
              if (target) handleSelectStage(target);
            }}
          />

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

      <section
        className="sl-gate-card"
        aria-label="Live Fleet Graphics Handoff (Sightline to Lumen to Sightline)"
        data-testid="fleet-graphics-handoff"
      >
        <div className="sl-controls-bar">
          <div className="sl-field sl-field--grow">
            <span className="sd-vision-eyebrow">
              Live Fleet Graphics Handoff (POST /v1/flywheel/graphics-chain)
            </span>
            <span className="sl-claim-coords">
              Sightline Spatial → Lumen Surface · Contact · Shader · Motion · Twin → Sightline
              Reflex (SAFE_HOLD on breach) · Shield · Verify
            </span>
            <span className="sl-claim-coords" data-testid="fleet-source-asset">
              Source: {uploadedSourceName} ({uploadedSourceSha.slice(0, 16)}...)
            </span>
          </div>

          <label className="sd-btn" style={{ cursor: 'pointer' }}>
            {uploadSourceMutation.isPending ? 'Uploading...' : 'Upload Source Asset'}
            <input
              type="file"
              style={{ display: 'none' }}
              data-testid="fleet-source-upload"
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) uploadSourceMutation.mutate(f);
              }}
            />
          </label>

          <button
            type="button"
            className="sd-btn sl-btn-active"
            onClick={() => graphicsChainMutation.mutate()}
            disabled={graphicsChainMutation.isPending}
            data-testid="fleet-graphics-run-btn"
          >
            {graphicsChainMutation.isPending
              ? 'Running 9-Stage Fleet Handoff...'
              : 'Run Live Fleet Graphics Handoff'}
          </button>
        </div>

        {graphicsChainMutation.isError && (
          <div
            className="sl-status-banner sl-status-banner--error"
            role="alert"
            data-testid="fleet-graphics-error"
          >
            Fleet graphics handoff failed: {(graphicsChainMutation.error as Error).message}
          </div>
        )}

        {fleetChain && (
          <>
            <div className="sl-kpi-strip">
              <div className="sl-kpi-tile">
                <span className="sl-kpi-name">Fleet Chain ID</span>
                <span className="sl-kpi-val" data-testid="fleet-chain-id">
                  {fleetChain.chain_id}
                </span>
              </div>
              <div className="sl-kpi-tile">
                <span className="sl-kpi-name">Fleet Gate (Non-Compensatory)</span>
                <div>
                  <span
                    className={gatePillClass(fleetChain.gate_status)}
                    data-testid="fleet-overall-gate"
                  >
                    {fleetChain.gate_status}
                  </span>
                </div>
              </div>
              <div className="sl-kpi-tile">
                <span className="sl-kpi-name">9-Step Lineage</span>
                <span className="sl-kpi-val" data-testid="fleet-lineage-verified">
                  {fleetChain.lineage_verified ? 'VERIFIED' : 'BROKEN'} (
                  {fleetChain.bundle_sha256_chain.length} bundles)
                </span>
              </div>
            </div>

            <div
              className="sl-flywheel-chain"
              role="group"
              aria-label="Selectable 9-Stage Sightline-Lumen Fleet Pipeline"
            >
              {fleetChain.steps.map((step, idx) => {
                const isSelected = idx === selectedFleetStepIndex;
                return (
                  <button
                    key={`${step.product}-${step.bundle_sha256}`}
                    type="button"
                    className={`sl-flywheel-stage ${isSelected ? 'sl-flywheel-stage--active' : ''}`}
                    onClick={() => handleSelectFleetStage(step, idx)}
                    data-testid={`fleet-stage-${step.product}`}
                  >
                    <div className="sl-run-meta">
                      <span className="sl-flywheel-arrow">
                        Hop {idx + 1} · {step.product.toUpperCase()}
                      </span>
                      <span className={gatePillClass(step.gate_status)}>{step.gate_status}</span>
                    </div>
                    <div className="sl-flywheel-hash">
                      bundle: <span>{step.bundle_sha256.slice(0, 18)}...</span>
                    </div>
                    <div className="sl-flywheel-hash">
                      parent:{' '}
                      <span>
                        {step.parent_bundle_sha256
                          ? `${step.parent_bundle_sha256.slice(0, 18)}...`
                          : 'ROOT'}
                      </span>
                    </div>
                    <div className="sl-claim-coords">
                      review: {step.evidence_bundle.review_status} · claims_allowed:{' '}
                      {String(step.evidence_bundle.claims_allowed)}
                    </div>
                  </button>
                );
              })}
            </div>
          </>
        )}
      </section>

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

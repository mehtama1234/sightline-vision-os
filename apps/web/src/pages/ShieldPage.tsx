import React, { useEffect, useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CoordEvidenceCanvas } from '@mehtama1234/signal-vision-ui/vision';
import { fetchRuns, inspectShield, uploadAsset } from '../api/client';
import { adaptShieldQuarantineBoxes } from '../api/adapters';
import type { GateStatus, ShieldPolicyProfile } from '../api/types';
import { GOLDEN_ASSETS, useStudioStore } from '../store/useStudioStore';

const SHIELD_DEFAULT_SHA =
  GOLDEN_ASSETS.find((a) => a.product === 'shield')?.sha256 ?? GOLDEN_ASSETS[0].sha256;

type ShieldPreset = 'clean' | 'injection';

function verdictPillClass(verdict: 'CLEAN' | 'QUARANTINED'): string {
  return verdict === 'CLEAN' ? 'sd-pill sd-pill--ok' : 'sd-pill sd-pill--danger';
}

function gatePillClass(status: GateStatus): string {
  if (status === 'PASS') return 'sd-pill sd-pill--ok';
  if (status === 'CALIBRATION_REQUIRED') return 'sd-pill sd-pill--warn';
  return 'sd-pill sd-pill--danger';
}

export const ShieldPage: React.FC = () => {
  const queryClient = useQueryClient();
  const { addAsset, setTelemetryContext } = useStudioStore();

  const [assetSha, setAssetSha] = useState<string>(SHIELD_DEFAULT_SHA);
  const [policyProfile, setPolicyProfile] = useState<ShieldPolicyProfile>('strict');
  const [checkC2pa, setCheckC2pa] = useState<boolean>(true);
  const [preset, setPreset] = useState<ShieldPreset>('clean');
  const [selectedBoxId, setSelectedBoxId] = useState<string | undefined>(undefined);
  const [uploadNotice, setUploadNotice] = useState<string | null>(null);

  const shieldQuery = useQuery({
    queryKey: ['shield-inspect', assetSha, policyProfile, checkC2pa, preset],
    queryFn: async () => {
      const payload =
        preset === 'injection'
          ? {
              asset_sha256: assetSha,
              policy_profile: policyProfile,
              check_c2pa: checkC2pa,
              perturbation_cosine_drift: 0.24,
              hidden_prompt_detections: 2,
              c2pa_tamper_detected: true,
            }
          : {
              asset_sha256: assetSha,
              policy_profile: policyProfile,
              check_c2pa: checkC2pa,
              perturbation_cosine_drift: 0.03,
              hidden_prompt_detections: 0,
              c2pa_tamper_detected: false,
            };
      const result = await inspectShield(payload);
      await queryClient.invalidateQueries({ queryKey: ['runs', 'shield'] });
      return result;
    },
    placeholderData: (prev) => prev,
  });

  const runsQuery = useQuery({
    queryKey: ['runs', 'shield'],
    queryFn: () => fetchRuns({ product: 'shield', limit: 8 }),
  });

  const uploadMutation = useMutation({
    mutationFn: (file: File) => uploadAsset(file, 'image', checkC2pa),
    onSuccess: (record) => {
      addAsset({
        id: record.asset_id,
        label: `Uploaded ${record.filename}`,
        product: 'shield',
        mediaType: record.media_type,
        sha256: record.payload_sha256,
        storageUri: record.storage_uri,
        c2paVerified: record.c2pa_verified,
      });
      setAssetSha(record.payload_sha256);
      setUploadNotice(
        `Uploaded ${record.filename} (${record.byte_size} B) → SHA ${record.payload_sha256.slice(0, 16)}...`,
      );
    },
  });

  const data = shieldQuery.data;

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

  const boxes = useMemo(
    () =>
      data
        ? adaptShieldQuarantineBoxes(
            data.quarantine_bboxes,
            data.verdict,
            data.perturbation_cosine_drift,
          )
        : [],
    [data],
  );

  const handleFileChange = (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (file) {
      uploadMutation.mutate(file);
    }
  };

  return (
    <section className="sl-stage" aria-label="Sightline Shield Workspace" data-testid="shield-page">
      <div className="sl-controls-bar">
        <div className="sl-field">
          <label className="sl-field-label" htmlFor="shield-policy-select">
            Policy Profile
          </label>
          <select
            id="shield-policy-select"
            className="sl-select"
            value={policyProfile}
            onChange={(e) => setPolicyProfile(e.target.value as ShieldPolicyProfile)}
            data-testid="shield-policy-select"
          >
            <option value="strict">strict (zero hidden prompts)</option>
            <option value="standard">standard</option>
          </select>
        </div>

        <label className="sl-checkbox-row" htmlFor="shield-c2pa-toggle">
          <input
            id="shield-c2pa-toggle"
            type="checkbox"
            checked={checkC2pa}
            onChange={(e) => setCheckC2pa(e.target.checked)}
            data-testid="shield-c2pa-toggle"
          />
          Verify C2PA Manifest
        </label>

        <div className="sl-field">
          <span className="sl-field-label">Invariant-7 Scenario</span>
          <div className="sl-btn-group">
            <button
              type="button"
              className={`sd-btn ${preset === 'clean' ? 'sl-btn-active' : ''}`}
              onClick={() => setPreset('clean')}
              data-testid="shield-preset-clean"
            >
              Clean Asset
            </button>
            <button
              type="button"
              className={`sd-btn ${preset === 'injection' ? 'sl-btn-active' : ''}`}
              onClick={() => setPreset('injection')}
              data-testid="shield-preset-injection"
            >
              Prompt-Injection / Tamper
            </button>
          </div>
        </div>

        <div className="sl-field sl-field--grow">
          <label className="sl-field-label" htmlFor="shield-file-upload">
            Upload Media to CAS (POST /v1/assets/upload)
          </label>
          <input
            id="shield-file-upload"
            type="file"
            accept="image/*,.png,.jpg,.jpeg,.bin,.txt"
            className="sl-upload-input"
            onChange={handleFileChange}
            disabled={uploadMutation.isPending}
            data-testid="shield-file-upload"
          />
        </div>
      </div>

      {uploadNotice && (
        <div className="sl-status-banner" data-testid="shield-upload-status">
          {uploadNotice}
        </div>
      )}

      {uploadMutation.isError && (
        <div className="sl-status-banner sl-status-banner--error" role="alert">
          Asset upload error: {(uploadMutation.error as Error).message}
        </div>
      )}

      {shieldQuery.isError && (
        <div className="sl-status-banner sl-status-banner--error" role="alert">
          Shield inspection error: {(shieldQuery.error as Error).message}
        </div>
      )}

      {data && (
        <>
          <div className="sl-kpi-strip">
            <div className="sl-kpi-tile">
              <span className="sl-kpi-name">Firewall Verdict</span>
              <div>
                <span
                  className={verdictPillClass(data.verdict)}
                  data-testid="shield-verdict-pill"
                >
                  {data.verdict}
                </span>
              </div>
            </div>
            <div className="sl-kpi-tile">
              <span className="sl-kpi-name">Perturbation Drift (≤ 0.12)</span>
              <span className="sl-kpi-val" data-testid="shield-drift-val">
                {data.perturbation_cosine_drift.toFixed(3)}
              </span>
            </div>
            <div className="sl-kpi-tile">
              <span className="sl-kpi-name">Hidden Prompts (= 0)</span>
              <span className="sl-kpi-val" data-testid="shield-hidden-prompts">
                {data.hidden_prompt_detections}
              </span>
            </div>
            <div className="sl-kpi-tile">
              <span className="sl-kpi-name">C2PA Tamper</span>
              <span className="sl-kpi-val" data-testid="shield-c2pa-tamper">
                {data.c2pa_tamper_detected ? 'TAMPERED' : 'INTACT'}
              </span>
            </div>
          </div>

          <CoordEvidenceCanvas
            imageSrc={`sightline://cas/${assetSha}`}
            imageWidth={960}
            imageHeight={540}
            boxes={boxes}
            activeClaimId={selectedBoxId}
            onSelectClaim={(id) => setSelectedBoxId(id)}
            eyebrow="Sightline Shield · Invariant-7 Adversarial Firewall"
            title="Quarantine & Perturbation Inspection Canvas"
            passLabel="CLEAN REGION"
            blockedLabel="BLOCKED: INJECTION DETECTED"
          />
        </>
      )}

      <section className="sl-gate-card" data-testid="shield-run-history">
        <div className="sl-gate-top">
          <span className="sd-vision-eyebrow">Persisted Shield Runs (GET /v1/runs)</span>
          <span className="sl-claim-coords">
            {runsQuery.data ? `${runsQuery.data.total} total` : 'Loading...'}
          </span>
        </div>
        <ul className="sl-runs-list">
          {(runsQuery.data?.runs ?? []).slice(0, 6).map((run) => (
            <li key={run.run_id} className="sl-run-item">
              <div className="sl-run-meta">
                <span className="sl-gate-name">{run.run_id}</span>
                <span className={gatePillClass(run.gate_status)}>{run.gate_status}</span>
              </div>
              <span className="sl-claim-coords">
                input {run.input_sha256.slice(0, 14)}... · bundle {run.bundle_sha256.slice(0, 14)}
                ...
              </span>
            </li>
          ))}
        </ul>
      </section>
    </section>
  );
};

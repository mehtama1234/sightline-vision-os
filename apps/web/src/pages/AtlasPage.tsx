import React, { useEffect, useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { SensorSpectrumViewer } from '@mehtama1234/signal-vision-ui/vision';
import { analyzeAtlas } from '../api/client';
import { adaptAtlasChannels } from '../api/adapters';
import type { AtlasModality, GateStatus } from '../api/types';
import { GOLDEN_ASSETS, useStudioStore } from '../store/useStudioStore';

const ATLAS_BASELINE_SHA =
  GOLDEN_ASSETS.find((a) => a.product === 'atlas')?.sha256 ?? GOLDEN_ASSETS[0].sha256;
const ATLAS_TARGET_SHA =
  '7e6d5c4b3a291807f6e5d4c3b2a1908f7e6d5c4b3a291807f6e5d4c3b2a1908f';

const ATLAS_MODALITIES: Array<{ value: AtlasModality; label: string; defaultBands: string[] }> = [
  {
    value: 'multispectral_earth',
    label: 'Multispectral Earth Obs (Sentinel-2)',
    defaultBands: ['B02_BLUE', 'B03_GREEN', 'B04_RED', 'B08_NIR', 'B11_SWIR'],
  },
  {
    value: 'sar_backscatter',
    label: 'SAR Backscatter (Sentinel-1)',
    defaultBands: ['SAR_VV', 'SAR_VH', 'COHERENCE_INT', 'INCIDENCE_ANGLE'],
  },
  {
    value: 'scientific_microscopy',
    label: 'Scientific Microscopy (Fluorescence)',
    defaultBands: ['DAPI_NUCLEI', 'GFP_MEMBRANE', 'RFP_ACTIN', 'PHASE_CONTRAST'],
  },
];

type AtlasPreset = 'calibrated' | 'breach';

function gatePillClass(status: GateStatus): string {
  if (status === 'PASS') return 'sd-pill sd-pill--ok';
  if (status === 'CALIBRATION_REQUIRED') return 'sd-pill sd-pill--warn';
  return 'sd-pill sd-pill--danger';
}

export const AtlasPage: React.FC = () => {
  const { atlasChannelOverrides, toggleAtlasChannel, setTelemetryContext } = useStudioStore();
  const [modality, setModality] = useState<AtlasModality>('multispectral_earth');
  const [preset, setPreset] = useState<AtlasPreset>('calibrated');

  const selectedModalityConfig = useMemo(
    () => ATLAS_MODALITIES.find((m) => m.value === modality) ?? ATLAS_MODALITIES[0],
    [modality],
  );

  const atlasQuery = useQuery({
    queryKey: ['atlas-analyze', modality, preset],
    queryFn: () =>
      analyzeAtlas(
        preset === 'breach'
          ? {
              baseline_asset_sha256: ATLAS_BASELINE_SHA,
              target_asset_sha256: ATLAS_TARGET_SHA,
              modality,
              bands: selectedModalityConfig.defaultBands,
              radiometric_calibration_error_pct: 5.4,
              cross_band_agreement_score: 0.62,
              geo_or_scale_registration_px: 3.1,
              cloud_cover_pct: 48.0,
            }
          : {
              baseline_asset_sha256: ATLAS_BASELINE_SHA,
              target_asset_sha256: ATLAS_TARGET_SHA,
              modality,
              bands: selectedModalityConfig.defaultBands,
              radiometric_calibration_error_pct: 1.4,
              cross_band_agreement_score: 0.91,
              geo_or_scale_registration_px: 0.8,
              cloud_cover_pct: 8.0,
            },
      ),
    placeholderData: (prev) => prev,
  });

  const data = atlasQuery.data;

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
    () => (data ? adaptAtlasChannels(data.bands, atlasChannelOverrides) : []),
    [data, atlasChannelOverrides],
  );

  return (
    <section className="sl-stage" aria-label="Sightline Atlas Workspace" data-testid="atlas-page">
      <div className="sl-controls-bar">
        <div className="sl-field">
          <label className="sl-field-label" htmlFor="atlas-modality-select">
            Instrument Modality
          </label>
          <select
            id="atlas-modality-select"
            className="sl-select"
            value={modality}
            onChange={(e) => setModality(e.target.value as AtlasModality)}
            data-testid="atlas-modality-select"
          >
            {ATLAS_MODALITIES.map((m) => (
              <option key={m.value} value={m.value}>
                {m.label}
              </option>
            ))}
          </select>
        </div>

        <div className="sl-field">
          <span className="sl-field-label">Invariant-8 Calibration Gate</span>
          <div className="sl-btn-group">
            <button
              type="button"
              className={`sd-btn ${preset === 'calibrated' ? 'sl-btn-active' : ''}`}
              onClick={() => setPreset('calibrated')}
              data-testid="atlas-preset-pass"
            >
              Calibrated Pass
            </button>
            <button
              type="button"
              className={`sd-btn ${preset === 'breach' ? 'sl-btn-active' : ''}`}
              onClick={() => setPreset('breach')}
              data-testid="atlas-preset-breach"
            >
              Calibration / Cloud Breach
            </button>
          </div>
        </div>
      </div>

      {atlasQuery.isError && (
        <div className="sl-status-banner sl-status-banner--error" role="alert">
          Atlas analysis error: {(atlasQuery.error as Error).message}
        </div>
      )}

      {data && (
        <>
          <div className="sl-kpi-strip">
            <div className="sl-kpi-tile">
              <span className="sl-kpi-name">Invariant-8 Gate</span>
              <div>
                <span className={gatePillClass(data.gate_status)} data-testid="atlas-gate-pill">
                  {data.gate_status}
                </span>
              </div>
            </div>
            <div className="sl-kpi-tile">
              <span className="sl-kpi-name">Radiometric Err (≤ 3.0%)</span>
              <span className="sl-kpi-val" data-testid="atlas-rad-err">
                {data.radiometric_calibration_error_pct.toFixed(2)}%
              </span>
            </div>
            <div className="sl-kpi-tile">
              <span className="sl-kpi-name">Cross-Band (≥ 0.80)</span>
              <span className="sl-kpi-val" data-testid="atlas-cross-band">
                {data.cross_band_agreement_score.toFixed(2)}
              </span>
            </div>
            <div className="sl-kpi-tile">
              <span className="sl-kpi-name">Registration (≤ 2.0 px)</span>
              <span className="sl-kpi-val" data-testid="atlas-registration">
                {data.geo_or_scale_registration_px.toFixed(2)} px
              </span>
            </div>
            <div className="sl-kpi-tile">
              <span className="sl-kpi-name">Cloud Cover</span>
              <span className="sl-kpi-val" data-testid="atlas-cloud-cover">
                {data.cloud_cover_pct.toFixed(1)}%
              </span>
            </div>
          </div>

          <SensorSpectrumViewer
            modality={data.modality}
            channels={channels}
            ttaDriftScore={Math.min(1, data.radiometric_calibration_error_pct / 6.0)}
            ttaRollbackTriggered={data.gate_status !== 'PASS'}
            quantization={{
              precision: 'FP16',
              accuracyDeltaPct: data.radiometric_calibration_error_pct,
              latencyMs: 18.4,
            }}
            onToggleChannel={(channelId) => toggleAtlasChannel(channelId)}
            eyebrowPrefix="Sightline Atlas"
            title="Multi-Band Earth Obs & Scientific Instrument Viewer"
            driftGaugeLabel="Radiometric Calibration Error Gauge"
            statusPassLabel="CALIBRATION PASS"
            statusBlockedLabel={data.gate_status}
            rollbackBannerText="INVARIANT-8 CALIBRATION / CLOUD-MASK GATE: CHANGE CLAIMS SUPPRESSED"
          />

          <section className="sl-gate-card" data-testid="atlas-change-list">
            <div className="sl-gate-top">
              <span className="sd-vision-eyebrow">Detected Change Regions / Polygons</span>
              <span className="sl-claim-coords">{data.change_polygons.length} regions</span>
            </div>
            <ul className="sl-runs-list">
              {data.change_polygons.map((poly) => (
                <li key={poly.polygon_id} className="sl-run-item">
                  <div className="sl-run-meta">
                    <span className="sl-gate-name">{poly.label}</span>
                    <span className={gatePillClass(data.gate_status)}>
                      conf {(poly.confidence * 100).toFixed(0)}%
                    </span>
                  </div>
                  <span className="sl-claim-coords">
                    area {poly.area_km2.toFixed(2)} km² · ΔNDVI {poly.ndvi_delta.toFixed(2)} ·
                    ΔSAR {poly.sar_vv_delta_db.toFixed(1)} dB · bbox [
                    {poly.bbox_norm.map((v) => v.toFixed(2)).join(', ')}]
                  </span>
                </li>
              ))}
            </ul>
          </section>
        </>
      )}
    </section>
  );
};

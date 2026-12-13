import React, { useEffect, useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Switch } from '@mehtama1234/signal-desk-ui';
import { SplatViewport } from '@mehtama1234/signal-desk-ui/vision';
import { reconstructSpatial } from '../api/client';
import { adaptPointCloud } from '../api/adapters';
import { GOLDEN_ASSETS, useStudioStore } from '../store/useStudioStore';
import { MmlIntroCard } from '../components/MmlIntroCard';
import { OnlineCausalStreamPanel } from '../components/OnlineCausalStreamPanel';
import { PRODUCT_MML } from '../data/productMml';

const SPATIAL_DEFAULT_SHA = GOLDEN_ASSETS[0].sha256;

const CAMERA_TRAJECTORY = [
  { t: 0, pos: [0, 1.4, 5.2] as [number, number, number], target: [0, 0, 0] as [number, number, number] },
  { t: 0.5, pos: [2.8, 1.7, 3.6] as [number, number, number], target: [0, 0, 0] as [number, number, number] },
  { t: 1, pos: [-2.4, 1.2, 4.1] as [number, number, number], target: [0, 0, 0] as [number, number, number] },
];

export const SpatialPage: React.FC = () => {
  const { activeAssetSha, setTelemetryContext } = useStudioStore();
  const assetSha = activeAssetSha || SPATIAL_DEFAULT_SHA;

  const [viewCount, setViewCount] = useState<number>(24);
  const [enableSam2, setEnableSam2] = useState<boolean>(true);
  const [selectedSegmentId, setSelectedSegmentId] = useState<string | null>(null);

  const spatialQuery = useQuery({
    queryKey: ['spatial-reconstruct', assetSha, viewCount, enableSam2],
    queryFn: () =>
      reconstructSpatial({
        asset_sha256: assetSha,
        view_count: viewCount,
        enable_sam2_segments: enableSam2,
      }),
    placeholderData: (prev) => prev,
  });

  const data = spatialQuery.data;

  useEffect(() => {
    if (data) {
      setTelemetryContext({
        gateStatus: data.gate_status,
        gateEvaluations: data.gate_evaluations,
        bundle: data.evidence_bundle,
        assetSha,
      });
    }
  }, [data, assetSha, setTelemetryContext]);

  const pointCloud = useMemo(
    () => (data ? adaptPointCloud(data.point_cloud_preview) : []),
    [data],
  );

  return (
    <section className="sl-stage" aria-label="Sightline Spatial Workspace" data-testid="spatial-page">
      <MmlIntroCard {...PRODUCT_MML.spatial} />
      <div className="sl-controls-bar">
        <div className="sl-field">
          <label className="sl-field-label" htmlFor="spatial-views-range">
            Multi-View Count: {viewCount} views
          </label>
          <input
            id="spatial-views-range"
            type="range"
            min={2}
            max={36}
            step={1}
            value={viewCount}
            onChange={(e) => setViewCount(Number(e.target.value))}
            className="sl-range"
            data-testid="spatial-view-count-slider"
          />
        </div>

        <div className="sl-field">
          <span className="sl-field-label">Quick Presets</span>
          <div className="sl-btn-group">
            <button
              type="button"
              className={`sd-btn ${viewCount === 24 ? 'sl-btn-active' : ''}`}
              onClick={() => setViewCount(24)}
            >
              24 Views (Pass)
            </button>
            <button
              type="button"
              className={`sd-btn ${viewCount === 2 ? 'sl-btn-active' : ''}`}
              onClick={() => setViewCount(2)}
              data-testid="spatial-sparse-preset"
            >
              2 Views (Sparse Gate)
            </button>
          </div>
        </div>

        <Switch
          label="SAM 2 3D Segments"
          checked={enableSam2}
          onChange={(e) => setEnableSam2(e.target.checked)}
          data-testid="spatial-sam2-toggle"
        />
      </div>

      {spatialQuery.isError && (
        <div className="sl-status-banner sl-status-banner--error" role="alert">
          Spatial reconstruction error: {(spatialQuery.error as Error).message}
        </div>
      )}

      {data && (
        <>
          <div className="sl-kpi-strip">
            <div className="sl-kpi-tile">
              <span className="sl-kpi-name">Feed-Forward Preview</span>
              <span className="sl-kpi-val">{data.metrics.feedforward_preview_ms.toFixed(0)} ms</span>
            </div>
            <div className="sl-kpi-tile">
              <span className="sl-kpi-name">3DGS Splat Count</span>
              <span className="sl-kpi-val">{data.metrics.splat_count.toLocaleString()}</span>
            </div>
            <div className="sl-kpi-tile">
              <span className="sl-kpi-name">Viewport FPS</span>
              <span className="sl-kpi-val">{data.metrics.viewport_fps.toFixed(1)} fps</span>
            </div>
            <div className="sl-kpi-tile">
              <span className="sl-kpi-name">DAG Cache</span>
              <span className="sl-kpi-val">{data.cache_hit ? 'HIT' : 'COMPUTED'}</span>
            </div>
          </div>

          <SplatViewport
            splatUrl={data.splat_uri}
            pointCloudPreview={pointCloud}
            reprojectionErrorPx={data.metrics.reprojection_error_px}
            metricScaleVariancePct={data.metrics.metric_scale_variance_pct}
            cameraTrajectory={CAMERA_TRAJECTORY}
            segments={data.segments}
            onSelectSegment={(segId) => setSelectedSegmentId(segId)}
            showMetricRuler
          />

          {selectedSegmentId && (
            <div className="sl-status-banner" data-testid="spatial-selected-segment">
              Active SAM-2 segment pinned: <code>{selectedSegmentId}</code>
            </div>
          )}
        </>
      )}

      <OnlineCausalStreamPanel assetSha={assetSha} />
    </section>
  );
};

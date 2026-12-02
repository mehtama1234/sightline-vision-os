import React, { useMemo, useState } from 'react';

export interface SplatCameraKeyframe {
  t: number;
  pos: [number, number, number];
  target: [number, number, number];
}

export interface SplatSegment {
  id: string;
  label: string;
  colorToken: string;
  centroid: [number, number, number];
}

export interface SplatViewportProps {
  splatUrl?: string;
  pointCloudPreview?: Array<[number, number, number, string]>;
  reprojectionErrorPx: number;
  metricScaleVariancePct: number;
  cameraTrajectory?: SplatCameraKeyframe[];
  segments?: SplatSegment[];
  onSelectSegment?: (segmentId: string) => void;
  showMetricRuler?: boolean;
}

const REPROJECTION_LIMIT_PX = 2.5;
const SCALE_VARIANCE_LIMIT_PCT = 5.0;

function normalizeColorToken(token: string): string {
  const trimmed = token.trim();
  if (trimmed.startsWith('var(')) {
    return trimmed;
  }
  if (trimmed.startsWith('--')) {
    return `var(${trimmed})`;
  }
  return 'var(--sd-accent-1)';
}

function projectPoint(
  x: number,
  y: number,
  z: number,
  yawRad: number,
  pitchRad: number,
  width: number,
  height: number,
): { px: number; py: number; depth: number } {
  const cosY = Math.cos(yawRad);
  const sinY = Math.sin(yawRad);
  const rx = x * cosY - z * sinY;
  const rz = x * sinY + z * cosY;

  const cosP = Math.cos(pitchRad);
  const sinP = Math.sin(pitchRad);
  const ry = y * cosP - rz * sinP;
  const fz = y * sinP + rz * cosP;

  const cameraDist = 7.5;
  const denom = Math.max(1.2, cameraDist + fz);
  const scale = (Math.min(width, height) * 0.72) / denom;
  return {
    px: width * 0.5 + rx * scale,
    py: height * 0.56 - ry * scale,
    depth: denom,
  };
}

export const SplatViewport: React.FC<SplatViewportProps> = ({
  splatUrl,
  pointCloudPreview,
  reprojectionErrorPx,
  metricScaleVariancePct,
  cameraTrajectory = [],
  segments = [],
  onSelectSegment,
  showMetricRuler = true,
}) => {
  const [selectedSegmentId, setSelectedSegmentId] = useState<string | null>(
    segments[0]?.id ?? null,
  );
  const [yawDeg, setYawDeg] = useState<number>(28);
  const [trajectoryIndex, setTrajectoryIndex] = useState<number>(0);

  const isMetricVerified =
    reprojectionErrorPx <= REPROJECTION_LIMIT_PX &&
    metricScaleVariancePct <= SCALE_VARIANCE_LIMIT_PCT;

  const activeCamera = cameraTrajectory[trajectoryIndex] ?? null;

  const effectiveYawRad = useMemo(() => {
    const base = (yawDeg * Math.PI) / 180;
    if (!activeCamera) return base;
    const dx = activeCamera.pos[0] - activeCamera.target[0];
    const dz = activeCamera.pos[2] - activeCamera.target[2];
    return base + Math.atan2(dx, dz || 1) * 0.25;
  }, [yawDeg, activeCamera]);

  const effectivePitchRad = 0.34;
  const viewW = 640;
  const viewH = 360;

  // Deterministic point cloud synthesis when pointCloudPreview is omitted
  const renderedPoints = useMemo(() => {
    const source: Array<[number, number, number, string]> =
      pointCloudPreview && pointCloudPreview.length > 0
        ? pointCloudPreview
        : (() => {
            const pts: Array<[number, number, number, string]> = [];
            // Ground grid lattice
            for (let gx = -2.4; gx <= 2.4; gx += 0.6) {
              for (let gz = -2.4; gz <= 2.4; gz += 0.6) {
                pts.push([gx, -0.5, gz, '--sd-border-strong']);
              }
            }
            // Dense deterministic clusters around each SAM-2 segment centroid
            segments.forEach((seg, sIdx) => {
              const [cx, cy, cz] = seg.centroid;
              for (let i = 0; i < 18; i += 1) {
                const angle = (i / 18) * Math.PI * 2 + sIdx * 0.7;
                const radius = 0.25 + ((i * 37) % 10) * 0.04;
                const dy = (((i * 19) % 7) - 3) * 0.1;
                pts.push([
                  cx + Math.cos(angle) * radius,
                  cy + dy,
                  cz - 2.0 + Math.sin(angle) * radius,
                  seg.colorToken,
                ]);
              }
            });
            return pts;
          })();

    return source
      .map(([x, y, z, color], idx) => {
        const proj = projectPoint(x, y, z, effectiveYawRad, effectivePitchRad, viewW, viewH);
        return {
          key: `pt-${idx}`,
          px: proj.px,
          py: proj.py,
          radius: Math.max(1.8, Math.min(4.8, 16 / proj.depth)),
          depth: proj.depth,
          color: normalizeColorToken(color),
        };
      })
      .sort((a, b) => b.depth - a.depth);
  }, [pointCloudPreview, segments, effectiveYawRad]);

  const projectedTrajectory = useMemo(() => {
    return cameraTrajectory.map((kf) => {
      const p = projectPoint(
        kf.pos[0],
        kf.pos[1],
        kf.pos[2] - 2.0,
        effectiveYawRad,
        effectivePitchRad,
        viewW,
        viewH,
      );
      return { t: kf.t, px: p.px, py: p.py };
    });
  }, [cameraTrajectory, effectiveYawRad]);

  const projectedSegments = useMemo(() => {
    return segments.map((seg) => {
      const p = projectPoint(
        seg.centroid[0],
        seg.centroid[1],
        seg.centroid[2] - 2.0,
        effectiveYawRad,
        effectivePitchRad,
        viewW,
        viewH,
      );
      return { ...seg, px: p.px, py: p.py };
    });
  }, [segments, effectiveYawRad]);

  const handleSegmentClick = (segmentId: string) => {
    setSelectedSegmentId(segmentId);
    onSelectSegment?.(segmentId);
  };

  return (
    <section className="sd-vision-card" aria-label="SplatViewport 3D Gaussian Splat Viewer">
      <header className="sd-vision-header">
        <div className="sd-vision-title-group">
          <span className="sd-vision-eyebrow">Sightline Spatial · Zero-GPU 3DGS Preview</span>
          <h3 className="sd-vision-title">Metric 3D Splat Viewport</h3>
        </div>
        <div className="sd-vision-badges">
          <span
            className={`sd-pill ${isMetricVerified ? 'sd-pill--ok' : 'sd-pill--danger'}`}
            data-testid="splat-gate-pill"
          >
            {isMetricVerified ? 'METRIC VERIFIED' : 'CALIBRATION REQUIRED'}
          </span>
          {splatUrl ? (
            <span className="sd-pill sd-mono" title={splatUrl}>
              3DGS Asset Pinned
            </span>
          ) : null}
        </div>
      </header>

      <div className="sd-kpi-grid">
        <div className="sd-kpi-cell">
          <span className="sd-kpi-label">Reprojection Error</span>
          <span
            className={`sd-kpi-value ${
              reprojectionErrorPx > REPROJECTION_LIMIT_PX
                ? 'sd-kpi-value--danger'
                : 'sd-kpi-value--ok'
            }`}
          >
            {reprojectionErrorPx.toFixed(2)} px
          </span>
        </div>
        <div className="sd-kpi-cell">
          <span className="sd-kpi-label">Metric Scale Variance</span>
          <span
            className={`sd-kpi-value ${
              metricScaleVariancePct > SCALE_VARIANCE_LIMIT_PCT
                ? 'sd-kpi-value--danger'
                : 'sd-kpi-value--ok'
            }`}
          >
            {metricScaleVariancePct.toFixed(1)}%
          </span>
        </div>
        <div className="sd-kpi-cell">
          <span className="sd-kpi-label">SAM-2 Segments</span>
          <span className="sd-kpi-value">{segments.length}</span>
        </div>
      </div>

      <div className="sd-splat-stage">
        <svg
          className="sd-splat-svg"
          viewBox={`0 0 ${viewW} ${viewH}`}
          role="img"
          aria-label="Deterministic 3D Gaussian Splat point cloud projection"
        >
          {/* Reference horizon & grid axes */}
          <line
            x1="40"
            y1={viewH * 0.56}
            x2={viewW - 40}
            y2={viewH * 0.56}
            stroke="var(--sd-border)"
            strokeWidth="1"
            strokeDasharray="4 4"
          />

          {/* Point cloud splats */}
          {renderedPoints.map((pt) => (
            <circle
              key={pt.key}
              cx={pt.px}
              cy={pt.py}
              r={pt.radius}
              fill={pt.color}
              fillOpacity={0.78}
            />
          ))}

          {/* Camera trajectory polyline */}
          {projectedTrajectory.length > 1 ? (
            <polyline
              fill="none"
              stroke="var(--sd-accent-1)"
              strokeWidth="2"
              strokeDasharray="5 3"
              points={projectedTrajectory.map((p) => `${p.px},${p.py}`).join(' ')}
            />
          ) : null}

          {projectedTrajectory.map((kp, idx) => (
            <circle
              key={`cam-${kp.t}-${idx}`}
              cx={kp.px}
              cy={kp.py}
              r={idx === trajectoryIndex ? 6 : 3.5}
              fill={idx === trajectoryIndex ? 'var(--sd-accent-1)' : 'var(--sd-surface)'}
              stroke="var(--sd-accent-1)"
              strokeWidth="2"
            />
          ))}

          {/* SAM-2 segment centroid markers */}
          {projectedSegments.map((seg) => {
            const isSelected = seg.id === selectedSegmentId;
            return (
              <g
                key={seg.id}
                onClick={() => handleSegmentClick(seg.id)}
                style={{ cursor: 'pointer' }}
              >
                <circle
                  cx={seg.px}
                  cy={seg.py}
                  r={isSelected ? 10 : 7}
                  fill="var(--sd-surface)"
                  stroke={normalizeColorToken(seg.colorToken)}
                  strokeWidth={isSelected ? 3 : 2}
                />
                <text
                  x={seg.px + 12}
                  y={seg.py + 4}
                  fill="var(--sd-ink)"
                  fontSize="11"
                  fontFamily="var(--sd-font-label)"
                >
                  {seg.label}
                </text>
              </g>
            );
          })}
        </svg>

        {showMetricRuler ? (
          <div className="sd-splat-ruler" data-testid="splat-metric-ruler">
            <span className="sd-splat-ruler-bar" aria-hidden="true" />
            <span>1.00 m (±{metricScaleVariancePct.toFixed(1)}%)</span>
          </div>
        ) : null}
      </div>

      <div className="sd-splat-controls">
        <label className="sd-splat-scrubber">
          <span>Orbit Yaw ({yawDeg}°)</span>
          <input
            type="range"
            min={-180}
            max={180}
            value={yawDeg}
            onChange={(e) => setYawDeg(Number(e.target.value))}
            aria-label="Orbit yaw angle"
          />
        </label>

        {cameraTrajectory.length > 1 ? (
          <label className="sd-splat-scrubber">
            <span>
              Camera Frustum t={activeCamera ? activeCamera.t.toFixed(1) : '0.0'}s
            </span>
            <input
              type="range"
              min={0}
              max={cameraTrajectory.length - 1}
              value={trajectoryIndex}
              onChange={(e) => setTrajectoryIndex(Number(e.target.value))}
              aria-label="Camera trajectory scrubber"
            />
          </label>
        ) : null}
      </div>

      {segments.length > 0 ? (
        <div className="sd-splat-segments" role="group" aria-label="SAM-2 Segment Filters">
          {segments.map((seg) => {
            const isSelected = seg.id === selectedSegmentId;
            return (
              <button
                key={seg.id}
                type="button"
                className={`sd-btn ${isSelected ? 'sd-btn--active' : ''}`}
                aria-pressed={isSelected}
                onClick={() => handleSegmentClick(seg.id)}
              >
                <span
                  className="sd-segment-dot"
                  style={{ background: normalizeColorToken(seg.colorToken) }}
                  aria-hidden="true"
                />
                <span>{seg.label}</span>
              </button>
            );
          })}
        </div>
      ) : null}
    </section>
  );
};

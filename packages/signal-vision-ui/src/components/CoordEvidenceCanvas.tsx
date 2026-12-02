import React, { useState } from 'react';

export interface GroundedBox {
  claimId: string;
  label: string;
  bboxNorm: [number, number, number, number];
  confidence: number;
  swapTestPass: boolean;
  claimsAllowed: boolean;
}

export interface CoordEvidenceCanvasProps {
  imageSrc: string;
  imageWidth: number;
  imageHeight: number;
  boxes: GroundedBox[];
  activeClaimId?: string;
  onHoverClaim?: (claimId: string | null) => void;
  onSelectClaim?: (claimId: string) => void;
  showCropLoupe?: boolean;
  eyebrow?: string;
  title?: string;
  passLabel?: string;
  blockedLabel?: string;
}

function isWebImageUrl(src: string): boolean {
  return (
    src.startsWith('http://') ||
    src.startsWith('https://') ||
    src.startsWith('data:') ||
    src.startsWith('/')
  );
}

export const CoordEvidenceCanvas: React.FC<CoordEvidenceCanvasProps> = ({
  imageSrc,
  imageWidth,
  imageHeight,
  boxes,
  activeClaimId,
  onHoverClaim,
  onSelectClaim,
  showCropLoupe = true,
  eyebrow = 'Sightline Verify · Invariant-2 Swap-Test Gate',
  title = 'Coordinate Evidence Canvas',
  passLabel = 'SWAP-TEST PASS',
  blockedLabel = 'BLOCKED: PRIOR HALLUCINATION',
}) => {
  const [hoveredClaimId, setHoveredClaimId] = useState<string | null>(null);
  const [zoom, setZoom] = useState<number>(1);
  const [imgFailed, setImgFailed] = useState<boolean>(false);

  const effectiveActiveId = hoveredClaimId ?? activeClaimId ?? null;
  const loupeBox = boxes.find((b) => b.claimId === effectiveActiveId) ?? null;

  const verifiedCount = boxes.filter((b) => b.swapTestPass && b.claimsAllowed).length;
  const blockedCount = boxes.length - verifiedCount;

  const handleHover = (claimId: string | null) => {
    setHoveredClaimId(claimId);
    onHoverClaim?.(claimId);
  };

  const handleSelect = (claimId: string) => {
    onSelectClaim?.(claimId);
  };

  const useRealImage = isWebImageUrl(imageSrc) && !imgFailed;

  return (
    <section
      className="sd-vision-card"
      aria-label="CoordEvidenceCanvas Pixel Grounding Inspector"
    >
      <header className="sd-vision-header">
        <div className="sd-vision-title-group">
          <span className="sd-vision-eyebrow">{eyebrow}</span>
          <h3 className="sd-vision-title">{title}</h3>
        </div>
        <div className="sd-vision-badges">
          <span className="sd-pill sd-pill--ok">
            {verifiedCount} {passLabel}
          </span>
          {blockedCount > 0 ? (
            <span className="sd-pill sd-pill--danger">
              {blockedCount} {blockedLabel}
            </span>
          ) : null}
        </div>
      </header>

      <div className="sd-coord-toolbar">
        <span className="sd-mono">
          Asset: {imageWidth}×{imageHeight}px · Zoom {(zoom * 100).toFixed(0)}%
        </span>
        <div className="sd-vision-badges">
          <button
            type="button"
            className="sd-btn"
            onClick={() => setZoom((z) => Math.max(1, Number((z - 0.25).toFixed(2))))}
            aria-label="Zoom out"
          >
            −
          </button>
          <button
            type="button"
            className="sd-btn"
            onClick={() => setZoom(1)}
            aria-label="Reset zoom"
          >
            100%
          </button>
          <button
            type="button"
            className="sd-btn"
            onClick={() => setZoom((z) => Math.min(2.5, Number((z + 0.25).toFixed(2))))}
            aria-label="Zoom in"
          >
            +
          </button>
        </div>
      </div>

      <div className="sd-coord-viewport">
        <div
          className="sd-coord-surface"
          style={{ transform: `scale(${zoom})` }}
        >
          {useRealImage ? (
            <img
              src={imageSrc}
              alt="Coordinate evidence source"
              className="sd-coord-img"
              onError={() => setImgFailed(true)}
            />
          ) : (
            <svg
              className="sd-coord-fallback-svg"
              viewBox="0 0 1000 625"
              role="img"
              aria-label="Deterministic document evidence preview"
            >
              <rect x="0" y="0" width="1000" height="625" fill="var(--sd-surface-alt)" />
              <rect
                x="48"
                y="40"
                width="904"
                height="545"
                rx="8"
                fill="var(--sd-surface)"
                stroke="var(--sd-border)"
                strokeWidth="2"
              />
              {/* Synthetic document header lines */}
              <rect x="84" y="76" width="320" height="16" rx="3" fill="var(--sd-border-strong)" />
              <rect x="84" y="106" width="210" height="10" rx="3" fill="var(--sd-border)" />
              {/* Synthetic bar chart region */}
              <rect x="120" y="340" width="75" height="110" fill="var(--sd-border)" />
              <rect x="240" y="290" width="75" height="160" fill="var(--sd-border)" />
              <rect x="360" y="245" width="75" height="205" fill="var(--sd-border-strong)" />
              <rect x="620" y="150" width="140" height="280" fill="var(--sd-accent-soft)" stroke="var(--sd-accent-1)" strokeWidth="2" />
              {/* Synthetic footnote lines */}
              <rect x="84" y="515" width="340" height="10" rx="3" fill="var(--sd-border)" />
              <rect x="84" y="538" width="260" height="10" rx="3" fill="var(--sd-border)" />
            </svg>
          )}

          <svg
            className="sd-coord-overlay"
            viewBox="0 0 1000 1000"
            preserveAspectRatio="none"
            aria-label="Normalized bounding box overlays"
          >
            {boxes.map((box) => {
              const [x1, y1, x2, y2] = box.bboxNorm;
              const rx = Math.max(0, Math.min(1, x1)) * 1000;
              const ry = Math.max(0, Math.min(1, y1)) * 1000;
              const rw = Math.max(0, Math.min(1, x2) - Math.max(0, Math.min(1, x1))) * 1000;
              const rh = Math.max(0, Math.min(1, y2) - Math.max(0, Math.min(1, y1))) * 1000;
              const isPass = box.swapTestPass && box.claimsAllowed;
              const isActive = box.claimId === effectiveActiveId;

              return (
                <g
                  key={box.claimId}
                  data-testid={`coord-box-${box.claimId}`}
                  onMouseEnter={() => handleHover(box.claimId)}
                  onMouseLeave={() => handleHover(null)}
                  onClick={() => handleSelect(box.claimId)}
                >
                  <rect
                    x={rx}
                    y={ry}
                    width={rw}
                    height={rh}
                    className={`sd-coord-box ${
                      isPass ? 'sd-coord-box--pass' : 'sd-coord-box--blocked'
                    } ${isActive ? 'sd-coord-box--active' : ''}`}
                  />
                </g>
              );
            })}
          </svg>
        </div>

        {showCropLoupe && loupeBox ? (
          <aside className="sd-coord-loupe" data-testid="coord-crop-loupe">
            <span className="sd-vision-eyebrow">Crop Loupe · {loupeBox.claimId}</span>
            <span className="sd-mono">
              [{loupeBox.bboxNorm.map((v) => v.toFixed(2)).join(', ')}]
            </span>
            <span className="sd-mono">
              Conf {(loupeBox.confidence * 100).toFixed(0)}% ·{' '}
              {loupeBox.swapTestPass && loupeBox.claimsAllowed ? passLabel : blockedLabel}
            </span>
          </aside>
        ) : null}
      </div>

      <div className="sd-coord-claims" role="list" aria-label="Grounded Claims">
        {boxes.map((box) => {
          const isPass = box.swapTestPass && box.claimsAllowed;
          const isActive = box.claimId === effectiveActiveId;

          return (
            <button
              key={box.claimId}
              type="button"
              role="listitem"
              className={`sd-coord-claim-row ${isActive ? 'sd-coord-claim-row--active' : ''}`}
              onMouseEnter={() => handleHover(box.claimId)}
              onMouseLeave={() => handleHover(null)}
              onFocus={() => handleHover(box.claimId)}
              onBlur={() => handleHover(null)}
              onClick={() => handleSelect(box.claimId)}
            >
              <span>
                <strong className="sd-mono">{box.claimId}</strong> — {box.label}
              </span>
              <span className={`sd-pill ${isPass ? 'sd-pill--ok' : 'sd-pill--danger'}`}>
                {isPass ? passLabel : blockedLabel}
              </span>
            </button>
          );
        })}
      </div>
    </section>
  );
};

import React from 'react';

export type MmlConceptId =
  | 'pillar-01'
  | 'pillar-02'
  | 'pillar-03'
  | 'pillar-04'
  | 'pillar-05'
  | 'pillar-06'
  | 'pillar-07'
  | 'pillar-08'
  | 'pillar-09'
  | 'spatial'
  | 'studio'
  | 'verify'
  | 'reflex'
  | 'edge'
  | 'shield'
  | 'atlas'
  | 'flywheel'
  | 'agentic';

interface MmlConceptSvgProps {
  conceptId: MmlConceptId;
  ariaLabel: string;
  className?: string;
}

type DiagramKey =
  | 'object-grounding'
  | 'parallax-3dgs'
  | 'video-anchors'
  | 'vlm-counterfactual'
  | 'rectified-flow'
  | 'reflex-loop'
  | 'edge-tta-int4'
  | 'frontier-sensors'
  | 'shield-firewall'
  | 'atlas-multispectral'
  | 'flywheel-merkle'
  | 'agentic-surveyor';

function resolveDiagramKey(conceptId: MmlConceptId): DiagramKey {
  switch (conceptId) {
    case 'pillar-01':
      return 'object-grounding';
    case 'pillar-02':
    case 'spatial':
      return 'parallax-3dgs';
    case 'pillar-03':
      return 'video-anchors';
    case 'pillar-04':
    case 'verify':
      return 'vlm-counterfactual';
    case 'pillar-05':
    case 'studio':
      return 'rectified-flow';
    case 'pillar-06':
    case 'reflex':
      return 'reflex-loop';
    case 'pillar-07':
    case 'edge':
      return 'edge-tta-int4';
    case 'pillar-08':
      return 'frontier-sensors';
    case 'shield':
      return 'shield-firewall';
    case 'atlas':
      return 'atlas-multispectral';
    case 'flywheel':
      return 'flywheel-merkle';
    case 'pillar-09':
    case 'agentic':
      return 'agentic-surveyor';
  }
}

export const MmlConceptSvg: React.FC<MmlConceptSvgProps> = ({
  conceptId,
  ariaLabel,
  className,
}) => {
  const key = resolveDiagramKey(conceptId);

  return (
    <svg
      viewBox="0 0 320 132"
      role="img"
      aria-label={ariaLabel}
      focusable="false"
      className={className ? `sl-mml-svg ${className}` : 'sl-mml-svg'}
      data-testid={`mml-svg-${conceptId}`}
    >
      <rect x="1" y="1" width="318" height="130" rx="6" className="sl-svg-bg" />

      {key === 'object-grounding' && (
        <g>
          {/* Desk surface */}
          <line x1="16" y1="104" x2="304" y2="104" className="sl-svg-muted" strokeWidth="1.2" />
          {/* Occluded mug behind laptop */}
          <rect x="108" y="42" width="44" height="58" rx="6" className="sl-svg-accent-soft" />
          <rect
            x="108"
            y="42"
            width="44"
            height="58"
            rx="6"
            className="sl-svg-accent sl-svg-dash"
            fill="none"
          />
          {/* Visible mug handle */}
          <path
            d="M152 54 C168 54, 168 86, 152 86"
            fill="none"
            className="sl-svg-accent"
            strokeWidth="3"
          />
          {/* Occluding laptop screen in front */}
          <rect x="44" y="34" width="84" height="66" rx="4" className="sl-svg-panel" />
          <line x1="36" y1="100" x2="136" y2="100" className="sl-svg-stroke" strokeWidth="3" />
          <text x="86" y="70" textAnchor="middle" className="sl-svg-label">
            OCCLUDER
          </text>
          {/* Open-word cue box + context rays */}
          <rect x="196" y="24" width="106" height="32" rx="4" className="sl-svg-panel" />
          <text x="249" y="38" textAnchor="middle" className="sl-svg-mono">
            &quot;ceramic mug&quot;
          </text>
          <text x="249" y="50" textAnchor="middle" className="sl-svg-muted-text">
            open-word cue
          </text>
          <line x1="196" y1="42" x2="164" y2="66" className="sl-svg-accent sl-svg-dash" />
          <line x1="196" y1="48" x2="148" y2="54" className="sl-svg-accent sl-svg-dash" />
          {/* Context cue pill */}
          <rect x="196" y="70" width="106" height="24" rx="4" className="sl-svg-accent-soft" />
          <text x="249" y="85" textAnchor="middle" className="sl-svg-label">
            HANDLE + DESK CUE
          </text>
          <text x="160" y="120" textAnchor="middle" className="sl-svg-muted-text">
            Open-word context fills hidden silhouette (information)
          </text>
        </g>
      )}

      {key === 'parallax-3dgs' && (
        <g>
          {/* Left panel: single eye ambiguity */}
          <rect x="12" y="14" width="136" height="92" rx="4" className="sl-svg-panel" />
          <text x="80" y="28" textAnchor="middle" className="sl-svg-label">
            1 VIEW: SCALE AMBIGUOUS
          </text>
          <circle cx="30" cy="70" r="6" className="sl-svg-danger-bg" />
          <circle cx="30" cy="70" r="2.5" className="sl-svg-danger-fill" />
          <line x1="36" y1="68" x2="136" y2="42" className="sl-svg-danger sl-svg-dash" />
          <line x1="36" y1="72" x2="136" y2="92" className="sl-svg-danger sl-svg-dash" />
          <circle cx="72" cy="67" r="6" className="sl-svg-danger-bg" />
          <circle cx="116" cy="67" r="11" className="sl-svg-danger-bg" />
          <text x="80" y="99" textAnchor="middle" className="sl-svg-mono">
            near small = far big?
          </text>

          {/* Right panel: calibrated stereo parallax */}
          <rect x="162" y="14" width="146" height="92" rx="4" className="sl-svg-panel" />
          <text x="235" y="28" textAnchor="middle" className="sl-svg-label">
            2+ VIEWS: METRIC LOCK
          </text>
          <circle cx="182" cy="46" r="5" className="sl-svg-accent-fill" />
          <circle cx="182" cy="86" r="5" className="sl-svg-accent-fill" />
          <line x1="182" y1="51" x2="182" y2="81" className="sl-svg-stroke" strokeWidth="1.5" />
          <line x1="187" y1="48" x2="274" y2="66" className="sl-svg-accent" strokeWidth="1.8" />
          <line x1="187" y1="84" x2="274" y2="66" className="sl-svg-accent" strokeWidth="1.8" />
          <ellipse cx="274" cy="66" rx="10" ry="7" className="sl-svg-accent-soft" />
          <circle cx="274" cy="66" r="3.5" className="sl-svg-accent-fill" />
          <text x="235" y="99" textAnchor="middle" className="sl-svg-mono">
            calibrated baseline
          </text>
          <text x="160" y="122" textAnchor="middle" className="sl-svg-muted-text">
            Parallax locks true distance &amp; scale (information)
          </text>
        </g>
      )}

      {key === 'video-anchors' && (
        <g>
          {/* Left: dense all-to-all quadratic web */}
          <rect x="12" y="14" width="136" height="92" rx="4" className="sl-svg-panel" />
          <text x="80" y="28" textAnchor="middle" className="sl-svg-label">
            DENSE O(N²) WEB
          </text>
          {[32, 64, 96, 128].map((x, idx) => (
            <rect
              key={`d-${idx}`}
              x={x - 9}
              y="40"
              width="18"
              height="22"
              rx="2"
              className="sl-svg-danger-bg"
            />
          ))}
          <path
            d="M32 64 Q80 94 128 64 M32 64 Q64 88 96 64 M64 64 Q96 88 128 64 M32 64 Q48 78 64 64 M64 64 Q80 78 96 64 M96 64 Q112 78 128 64"
            fill="none"
            className="sl-svg-danger sl-svg-dash"
          />
          <text x="80" y="99" textAnchor="middle" className="sl-svg-mono">
            every frame calls all
          </text>

          {/* Right: sparse anchor storyboard */}
          <rect x="162" y="14" width="146" height="92" rx="4" className="sl-svg-panel" />
          <text x="235" y="28" textAnchor="middle" className="sl-svg-label">
            SPARSE ANCHORS
          </text>
          {[182, 217, 252, 287].map((x, idx) => (
            <rect
              key={`a-${idx}`}
              x={x - 9}
              y="40"
              width="18"
              height="22"
              rx="2"
              className={idx === 0 || idx === 3 ? 'sl-svg-accent-fill' : 'sl-svg-accent-soft'}
            />
          ))}
          <path
            d="M182 64 Q235 84 287 64 M191 51 L208 51 M226 51 L243 51 M261 51 L278 51"
            fill="none"
            className="sl-svg-accent"
            strokeWidth="1.8"
          />
          <text x="235" y="99" textAnchor="middle" className="sl-svg-mono">
            15.5x less memory traffic
          </text>
          <text x="160" y="122" textAnchor="middle" className="sl-svg-muted-text">
            Anchor frames cut quadratic memory traffic (waiting_or_movement)
          </text>
        </g>
      )}

      {key === 'vlm-counterfactual' && (
        <g>
          {/* Receipt card with pinned region */}
          <rect x="16" y="16" width="124" height="88" rx="4" className="sl-svg-panel" />
          <text x="78" y="30" textAnchor="middle" className="sl-svg-label">
            SOURCE RECEIPT
          </text>
          <line x1="28" y1="42" x2="128" y2="42" className="sl-svg-muted" strokeWidth="1.4" />
          <rect x="28" y="50" width="100" height="22" rx="3" className="sl-svg-accent-soft" />
          <rect
            x="28"
            y="50"
            width="100"
            height="22"
            rx="3"
            className="sl-svg-accent"
            fill="none"
            strokeWidth="1.6"
          />
          <text x="78" y="64" textAnchor="middle" className="sl-svg-mono">
            MARGIN: 24.8%
          </text>
          <line x1="28" y1="84" x2="104" y2="84" className="sl-svg-muted" strokeWidth="1.4" />

          {/* Arrow to masked swap test */}
          <line x1="144" y1="60" x2="172" y2="60" className="sl-svg-stroke" strokeWidth="1.8" />
          <polygon points="172,56 180,60 172,64" className="sl-svg-ink-fill" />

          {/* Counterfactual masked box */}
          <rect x="184" y="16" width="120" height="88" rx="4" className="sl-svg-panel" />
          <text x="244" y="30" textAnchor="middle" className="sl-svg-label">
            MASK-SWAP CHECK
          </text>
          <rect x="198" y="42" width="92" height="22" rx="3" className="sl-svg-danger-bg" />
          <text x="244" y="56" textAnchor="middle" className="sl-svg-mono">
            [REGION MASKED]
          </text>
          <text x="244" y="78" textAnchor="middle" className="sl-svg-label">
            ANSWER CHANGES?
          </text>
          <text x="244" y="94" textAnchor="middle" className="sl-svg-mono">
            YES = PASS · NO = BLOCK
          </text>
          <text x="160" y="122" textAnchor="middle" className="sl-svg-muted-text">
            Covering cited pixels catches guesses (incentive_or_proxy_gap)
          </text>
        </g>
      )}

      {key === 'rectified-flow' && (
        <g>
          {/* Winding 50-step curve (top) */}
          <rect x="14" y="14" width="292" height="42" rx="4" className="sl-svg-panel" />
          <text x="24" y="28" className="sl-svg-label">
            50-STEP WINDING PATH
          </text>
          <circle cx="32" cy="43" r="4" className="sl-svg-danger-fill" />
          <path
            d="M36 43 C70 20, 96 58, 134 36 C172 16, 204 58, 244 38 C264 28, 276 44, 286 43"
            fill="none"
            className="sl-svg-danger sl-svg-dash"
            strokeWidth="1.8"
          />
          <circle cx="290" cy="43" r="4" className="sl-svg-danger-fill" />

          {/* Straight 4-step rectified flow through locked guide rails (bottom) */}
          <rect x="14" y="62" width="292" height="44" rx="4" className="sl-svg-panel" />
          <text x="24" y="76" className="sl-svg-label">
            4-STEP RECTIFIED FLOW + LOCKED RAILS
          </text>
          <line x1="28" y1="84" x2="292" y2="84" className="sl-svg-muted sl-svg-dash" />
          <line x1="28" y1="98" x2="292" y2="98" className="sl-svg-muted sl-svg-dash" />
          <line x1="36" y1="91" x2="282" y2="91" className="sl-svg-accent" strokeWidth="2.4" />
          {[36, 118, 200, 282].map((x, idx) => (
            <circle key={`rf-${idx}`} cx={x} cy="91" r="4.5" className="sl-svg-accent-fill" />
          ))}
          <text x="160" y="122" textAnchor="middle" className="sl-svg-muted-text">
            Straight paths cut 50 passes to 4 (waiting_or_movement)
          </text>
        </g>
      )}

      {key === 'reflex-loop' && (
        <g>
          {/* Left: 400ms delayed swerve */}
          <rect x="12" y="14" width="136" height="92" rx="4" className="sl-svg-panel" />
          <text x="80" y="28" textAnchor="middle" className="sl-svg-label">
            400ms CLOUD DELAY
          </text>
          <line x1="22" y1="64" x2="138" y2="64" className="sl-svg-muted sl-svg-dash" />
          <path
            d="M22 64 Q42 36 58 64 T96 64 T136 40"
            fill="none"
            className="sl-svg-danger"
            strokeWidth="2.2"
          />
          <text x="80" y="98" textAnchor="middle" className="sl-svg-mono">
            lag amplifies swerve
          </text>

          {/* Right: 20ms local reflex + SAFE_HOLD wall */}
          <rect x="158" y="14" width="150" height="92" rx="4" className="sl-svg-panel" />
          <text x="233" y="28" textAnchor="middle" className="sl-svg-label">
            20ms LOCAL + SAFE_HOLD
          </text>
          <line x1="168" y1="64" x2="256" y2="64" className="sl-svg-muted sl-svg-dash" />
          <path
            d="M168 64 Q182 50 198 64 T254 64"
            fill="none"
            className="sl-svg-accent"
            strokeWidth="2.2"
          />
          {/* SAFE_HOLD stop wall */}
          <rect x="262" y="38" width="38" height="48" rx="3" className="sl-svg-danger-bg" />
          <line x1="262" y1="38" x2="262" y2="86" className="sl-svg-danger" strokeWidth="2.5" />
          <text x="281" y="59" textAnchor="middle" className="sl-svg-mono">
            SAFE
          </text>
          <text x="281" y="72" textAnchor="middle" className="sl-svg-mono">
            HOLD
          </text>
          <text x="233" y="98" textAnchor="middle" className="sl-svg-mono">
            50 Hz damped loop
          </text>
          <text x="160" y="122" textAnchor="middle" className="sl-svg-muted-text">
            Short local loops stop delay swerves (feedback_or_delay)
          </text>
        </g>
      )}

      {key === 'edge-tta-int4' && (
        <g>
          {/* Scarce cards */}
          <rect x="14" y="22" width="66" height="72" rx="4" className="sl-svg-panel" />
          <text x="47" y="38" textAnchor="middle" className="sl-svg-label">
            10 LABELS
          </text>
          <rect x="24" y="46" width="46" height="10" rx="2" className="sl-svg-accent-soft" />
          <rect x="24" y="60" width="46" height="10" rx="2" className="sl-svg-accent-soft" />
          <rect x="24" y="74" width="46" height="10" rx="2" className="sl-svg-accent-soft" />

          {/* Arrow 1 */}
          <line x1="84" y1="58" x2="108" y2="58" className="sl-svg-stroke" strokeWidth="1.8" />
          <polygon points="108,54 115,58 108,62" className="sl-svg-ink-fill" />

          {/* INT4 pocket block */}
          <rect x="118" y="22" width="84" height="72" rx="4" className="sl-svg-accent-soft" />
          <rect
            x="118"
            y="22"
            width="84"
            height="72"
            rx="4"
            className="sl-svg-accent"
            fill="none"
            strokeWidth="1.6"
          />
          <text x="160" y="44" textAnchor="middle" className="sl-svg-label">
            TTA + INT4
          </text>
          <text x="160" y="62" textAnchor="middle" className="sl-svg-mono">
            8x smaller
          </text>
          <text x="160" y="78" textAnchor="middle" className="sl-svg-muted-text">
            field adapt
          </text>

          {/* Arrow 2 */}
          <line x1="206" y1="58" x2="226" y2="58" className="sl-svg-stroke" strokeWidth="1.8" />
          <polygon points="226,54 233,58 226,62" className="sl-svg-ink-fill" />

          {/* Drift rollback gate */}
          <rect x="236" y="22" width="70" height="72" rx="4" className="sl-svg-danger-bg" />
          <text x="271" y="44" textAnchor="middle" className="sl-svg-label">
            DRIFT GATE
          </text>
          <text x="271" y="62" textAnchor="middle" className="sl-svg-mono">
            &gt; 0.70
          </text>
          <text x="271" y="78" textAnchor="middle" className="sl-svg-mono">
            ROLLBACK
          </text>
          <text x="160" y="118" textAnchor="middle" className="sl-svg-muted-text">
            Adapt on unlabeled shifts with rollback (sample_support)
          </text>
        </g>
      )}

      {key === 'frontier-sensors' && (
        <g>
          {/* Left: Foggy RGB lens blocked */}
          <rect x="14" y="16" width="124" height="86" rx="4" className="sl-svg-panel" />
          <text x="76" y="30" textAnchor="middle" className="sl-svg-label">
            RGB IN BLUR / FOG
          </text>
          <rect x="28" y="42" width="96" height="24" rx="12" className="sl-svg-danger-bg" />
          <line x1="36" y1="54" x2="114" y2="54" className="sl-svg-danger sl-svg-dash" />
          <text x="76" y="86" textAnchor="middle" className="sl-svg-mono">
            100 px blur smear
          </text>

          {/* Right: Event/Radar beam + cryptographic wax seal */}
          <rect x="150" y="16" width="156" height="86" rx="4" className="sl-svg-panel" />
          <text x="228" y="30" textAnchor="middle" className="sl-svg-label">
            EVENT / RADAR + SEAL
          </text>
          <polyline
            points="162,56 178,44 192,66 206,46 220,56 238,56"
            fill="none"
            className="sl-svg-accent"
            strokeWidth="2"
          />
          {/* Wax seal badge */}
          <circle cx="272" cy="56" r="18" className="sl-svg-accent-soft" />
          <circle
            cx="272"
            cy="56"
            r="14"
            className="sl-svg-accent"
            fill="none"
            strokeWidth="1.8"
          />
          <text x="272" y="59" textAnchor="middle" className="sl-svg-mono">
            C2PA
          </text>
          <text x="228" y="86" textAnchor="middle" className="sl-svg-mono">
            0.5 px + SHA seal
          </text>
          <text x="160" y="120" textAnchor="middle" className="sl-svg-muted-text">
            Physical sensors + digests hold limits (boundary_constraint)
          </text>
        </g>
      )}

      {key === 'shield-firewall' && (
        <g>
          {/* Document frame with hidden overlay */}
          <rect x="14" y="16" width="116" height="86" rx="4" className="sl-svg-panel" />
          <text x="72" y="30" textAnchor="middle" className="sl-svg-label">
            INPUT IMAGE
          </text>
          <line x1="26" y1="44" x2="116" y2="44" className="sl-svg-muted" strokeWidth="1.5" />
          <rect x="26" y="52" width="92" height="22" rx="3" className="sl-svg-danger-bg" />
          <text x="72" y="66" textAnchor="middle" className="sl-svg-mono">
            HIDDEN PROMPT
          </text>
          <line x1="26" y1="86" x2="96" y2="86" className="sl-svg-muted" strokeWidth="1.5" />

          {/* Arrow into firewall */}
          <line x1="134" y1="60" x2="162" y2="60" className="sl-svg-danger" strokeWidth="1.8" />
          <polygon points="162,56 170,60 162,64" className="sl-svg-danger-fill" />

          {/* Quarantine box + C2PA lock */}
          <rect x="174" y="16" width="132" height="86" rx="4" className="sl-svg-panel" />
          <text x="240" y="30" textAnchor="middle" className="sl-svg-label">
            QUARANTINE + HASH
          </text>
          <rect x="188" y="40" width="104" height="24" rx="3" className="sl-svg-danger-bg" />
          <text x="240" y="56" textAnchor="middle" className="sl-svg-mono">
            ISOLATED BOX
          </text>
          <rect x="188" y="70" width="104" height="22" rx="3" className="sl-svg-accent-soft" />
          <text x="240" y="85" textAnchor="middle" className="sl-svg-mono">
            C2PA SHA-256 OK
          </text>
          <text x="160" y="120" textAnchor="middle" className="sl-svg-muted-text">
            Quarantine hidden text before reading (boundary_constraint)
          </text>
        </g>
      )}

      {key === 'atlas-multispectral' && (
        <g>
          {/* Cloud layer */}
          <rect x="16" y="16" width="124" height="86" rx="4" className="sl-svg-panel" />
          <text x="78" y="30" textAnchor="middle" className="sl-svg-label">
            CLOUD BLOCKS RGB
          </text>
          <path
            d="M36 58 C36 46, 52 44, 58 50 C64 42, 86 42, 92 52 C104 50, 114 58, 108 66 L40 66 Z"
            className="sl-svg-danger-bg"
          />
          <line x1="74" y1="36" x2="74" y2="52" className="sl-svg-danger" strokeWidth="2" />
          <line x1="68" y1="52" x2="80" y2="52" className="sl-svg-danger" strokeWidth="2" />
          <text x="78" y="88" textAnchor="middle" className="sl-svg-mono">
            RGB stopped by fog
          </text>

          {/* SAR / Multispectral grid */}
          <rect x="154" y="16" width="152" height="86" rx="4" className="sl-svg-panel" />
          <text x="230" y="30" textAnchor="middle" className="sl-svg-label">
            SAR + BAND GRID LOCK
          </text>
          {/* Registration grid */}
          <rect x="174" y="54" width="112" height="36" rx="2" className="sl-svg-accent-soft" />
          <line x1="211" y1="54" x2="211" y2="90" className="sl-svg-muted" strokeWidth="1" />
          <line x1="249" y1="54" x2="249" y2="90" className="sl-svg-muted" strokeWidth="1" />
          <line x1="174" y1="72" x2="286" y2="72" className="sl-svg-muted" strokeWidth="1" />
          {/* Penetrating radar rays */}
          <line x1="194" y1="36" x2="194" y2="86" className="sl-svg-accent" strokeWidth="1.8" />
          <line x1="230" y1="36" x2="230" y2="86" className="sl-svg-accent" strokeWidth="1.8" />
          <line x1="266" y1="36" x2="266" y2="86" className="sl-svg-accent" strokeWidth="1.8" />
          <text x="160" y="120" textAnchor="middle" className="sl-svg-muted-text">
            Radar bands pierce clouds &amp; lock grid (boundary_constraint)
          </text>
        </g>
      )}

      {key === 'flywheel-merkle' && (
        <g>
          {/* 4 linked Merkle blocks */}
          {[
            { x: 16, label: 'B1', sub: 'Spatial', broken: false },
            { x: 92, label: 'B2', sub: 'Reflex', broken: false },
            { x: 168, label: 'B3', sub: 'Shield', broken: true },
            { x: 244, label: 'B4', sub: 'Verify', broken: true },
          ].map((blk, idx) => (
            <g key={blk.label}>
              <rect
                x={blk.x}
                y="26"
                width="60"
                height="62"
                rx="4"
                className={blk.broken ? 'sl-svg-danger-bg' : 'sl-svg-panel'}
              />
              <rect
                x={blk.x}
                y="26"
                width="60"
                height="62"
                rx="4"
                fill="none"
                className={blk.broken ? 'sl-svg-danger' : 'sl-svg-accent'}
                strokeWidth="1.6"
              />
              <text x={blk.x + 30} y="45" textAnchor="middle" className="sl-svg-label">
                {blk.label}
              </text>
              <text x={blk.x + 30} y="60" textAnchor="middle" className="sl-svg-mono">
                {blk.sub}
              </text>
              <text x={blk.x + 30} y="76" textAnchor="middle" className="sl-svg-muted-text">
                {idx === 2 ? 'tamper!' : idx === 3 ? 'broken' : 'sha ok'}
              </text>
              {idx < 3 && (
                <line
                  x1={blk.x + 60}
                  y1="57"
                  x2={blk.x + 76}
                  y2="57"
                  className={idx >= 1 ? 'sl-svg-danger sl-svg-dash' : 'sl-svg-accent'}
                  strokeWidth="2"
                />
              )}
            </g>
          ))}
          <text x="160" y="114" textAnchor="middle" className="sl-svg-muted-text">
            Parent SHA links expose any downstream edit (boundary_constraint)
          </text>
        </g>
      )}

      {key === 'agentic-surveyor' && (
        <g>
          {/* Left: fixed ray hits glass reflection error */}
          <rect x="12" y="14" width="136" height="92" rx="4" className="sl-svg-panel" />
          <text x="80" y="28" textAnchor="middle" className="sl-svg-label">
            FIXED RAY: GLASS TRAP
          </text>
          <circle cx="30" cy="84" r="5" className="sl-svg-ink-fill" />
          <line x1="88" y1="36" x2="88" y2="92" className="sl-svg-muted" strokeWidth="2.5" />
          <line x1="35" y1="80" x2="86" y2="54" className="sl-svg-danger" strokeWidth="1.8" />
          <line x1="86" y1="54" x2="54" y2="40" className="sl-svg-danger sl-svg-dash" />
          <text x="114" y="64" textAnchor="middle" className="sl-svg-mono">
            10.1 px
          </text>
          <text x="114" y="78" textAnchor="middle" className="sl-svg-muted-text">
            error
          </text>

          {/* Right: 2nd-corner re-shoot + residual check locks target */}
          <rect x="158" y="14" width="150" height="92" rx="4" className="sl-svg-panel" />
          <text x="233" y="28" textAnchor="middle" className="sl-svg-label">
            RE-SHOOT + RESIDUAL
          </text>
          <circle cx="176" cy="48" r="5" className="sl-svg-accent-fill" />
          <circle cx="176" cy="86" r="5" className="sl-svg-accent-fill" />
          <line x1="181" y1="50" x2="274" y2="66" className="sl-svg-accent" strokeWidth="1.8" />
          <line x1="181" y1="84" x2="274" y2="66" className="sl-svg-accent" strokeWidth="1.8" />
          <circle cx="274" cy="66" r="8" className="sl-svg-accent-soft" />
          <circle cx="274" cy="66" r="3" className="sl-svg-accent-fill" />
          <text x="233" y="99" textAnchor="middle" className="sl-svg-mono">
            0.36 px · Inv-4 PASS
          </text>
          <text x="160" y="122" textAnchor="middle" className="sl-svg-muted-text">
            Switching cues &amp; checking residuals beats traps (information)
          </text>
        </g>
      )}
    </svg>
  );
};

export default MmlConceptSvg;

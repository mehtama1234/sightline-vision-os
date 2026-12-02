# Signal Desk UI Extensions — `@mehtama1234/signal-desk-ui/vision` Specification

This document defines the exact integration between **Sightline Vision OS** and **`mehtama1234/signal-desk-ui`** (`@mehtama1234/signal-desk-ui` v0.3.0), plus the 6 new vision-native primitives built in `packages/signal-vision-ui` and designed for clean upstreaming as the `./vision` subpath export of `signal-desk-ui`.

---

## 1. Design Principle: Reuse Base Kit, Extend via Optional Subpath

`@mehtama1234/signal-desk-ui` already ships:
- React 18 & 19 compatibility (`"react": "^18.2.0 || ^19.0.0"`)
- Optional `three` peer dependency (`"three": ">=0.150.0"`, `optional: true`)
- Strict CSS cascade layers (`@layer sd.tokens, sd.components, sd.boards;` via `vite.layers.ts`)
- Size-budget enforcement (`size-budget.json`) and consumer smoke checks (`consumer:react`, `consumer:layers`, `consumer:next`, `a11y:signoff`)

**Rule:** Never fork or duplicate base `signal-desk-ui` tokens, surfaces, tables, flow graphs, or research cards. Build `packages/signal-vision-ui` strictly as a sibling extension layer that:
1. Consumes `@mehtama1234/signal-desk-ui/tokens.css`, `fonts.css`, and `style.css`
2. Wraps all custom CSS inside `@layer sd.components { ... }` using `var(--sd-*)` CSS custom properties
3. Keeps `three` as an optional peer dependency so non-3D apps pay zero WebGL/WebGPU bundle weight

---

## 2. Exact Reuse Map (Existing `@mehtama1234/signal-desk-ui` Subpaths)

| Sightline Need | Existing Subpath & Exports | How Sightline Uses It |
|---|---|---|
| Tokens, Typography, Themes | `./tokens.css`, `./tokens.json`, `./fonts.css`, `./style.css` | Light/dark editorial warmth, monospace telemetry counters, zero hardcoded hex colors |
| App Shell & Workspace | `./workspace`, `./surfaces`, `./inputs`, `./grids` | Left product rail, split stage/inspector layout, command inputs, KPI strips |
| Node Graph & Pipeline Wiring | `./flow` (`Flow`, `Panels`, `graph`, `model`) | Sightline Studio DAG control graph & DAG stage status viewer |
| Timeline & Lens Inspection | `./creative` (`TimeScrub`, `Lenses`, `ReviewDeck`) | Base video frame scrubbing and comparative review decks |
| 3D Scene Base | `./three` (`Scene3D`, `Compare3D`, `DrawCloud3D`, `Voxels3D`) | Base Three.js canvas host, orbit camera, and `three.css` styling |
| Drift & Lineage | `./quality` (`AnomalyParts`, `LineageParts`, `Quality`) | Online TTA drift badges and pipeline data lineage strips |
| Human Approval & Rubrics | `./agent` (`Approve`, `Rubric`, `TaskParts`) | Meaning-review approval gates for `draft_awaiting_meaning_review` claims |
| Research "Why This Works" | `src/research/` (`ConceptLadder`, `SixLimits`, `EvidenceChain`, `AgenticKillSwitch`) | Live 5-Rung Why-Ladder drawer & kill-switch semantics |

---

## 3. Six New Primitives for `./vision` (`packages/signal-vision-ui`)

All 6 primitives must support **deterministic offline fixture rendering** (zero live GPU required) and pass `vitest` + Playwright desktop (`1280x800`) and mobile (`390x844`) light/dark visual checks.

### 3.1 `<SplatViewport />` *(Sightline Spatial — extends `./three/Scene3D`)*
```ts
export interface SplatViewportProps {
  splatUrl?: string;                      // Progressive .splat/.ply asset URL (optional in mock mode)
  pointCloudPreview?: Array<[number, number, number, string]>; // Fallback zero-GPU preview
  reprojectionErrorPx: number;            // Invariant 4: > 2.5 flags calibration warning
  metricScaleVariancePct: number;         // Invariant 4: > 5.0 blocks metric certification
  cameraTrajectory?: Array<{ t: number; pos: [number, number, number]; target: [number, number, number] }>;
  segments?: Array<{ id: string; label: string; colorToken: string; centroid: [number, number, number] }>;
  onSelectSegment?: (segmentId: string) => void;
  showMetricRuler?: boolean;
}
```
- **Visual contract:** Renders Three.js WebGPU/WebGL progressive splat canvas (or deterministic SVG/Canvas point-cloud fallback in headless CI without WebGL), metric scale-bar HUD, camera-frustum playback scrubber, and an Invariant-4 Gate pill (`METRIC VERIFIED` vs `CALIBRATION REQUIRED`).

### 3.2 `<CoordEvidenceCanvas />` *(Sightline Verify — new interactive pixel-grounding canvas)*
```ts
export interface GroundedBox {
  claimId: string;
  label: string;
  bboxNorm: [number, number, number, number]; // [x1, y1, x2, y2] in [0, 1]
  confidence: number;
  swapTestPass: boolean;                      // Invariant 2: must be true for claims_allowed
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
}
```
- **Visual contract:** High-res pan/zoom canvas with bidirectional hover linking between claim text rows and `[x1, y1, x2, y2]` bounding boxes, magnifying crop loupe on hover, and explicit `SWAP-TEST PASS` / `BLOCKED: PRIOR HALLUCINATION` badges.

### 3.3 `<ControlGraphStage />` *(Sightline Studio — composes `./creative/TimeScrub` + `./flow`)*
```ts
export interface ControlGuide {
  id: string;
  kind: 'bbox_layout' | 'pose_skeleton' | 'camera_path' | 'identity_lock';
  label: string;
  locked: boolean;
}

export interface ControlGraphStageProps {
  beforeSrc: string;
  afterSrc: string;
  stepsUsed: number;              // e.g. 4 (Rectified Flow) vs 50 (legacy DDPM)
  baselineSteps?: number;         // default 50
  inferenceLatencyMs: number;
  attentionMode: 'full_quadratic' | 'attention_surgery_hybrid';
  guides: ControlGuide[];
  c2paSigned: boolean;
  onToggleGuideLock?: (guideId: string) => void;
}
```
- **Visual contract:** Interactive split before/after comparison slider, toggleable spatial guide overlays, 4-step vs. 50-step speed comparison bar, hybrid-anchor compute-reduction badge, and C2PA signature pill.

### 3.4 `<ReflexTelemetryHUD />` *(Sightline Reflex — upgrades `src/robotics/` + `AgenticKillSwitch`)*
```ts
export interface ReflexSample {
  timestampMs: number;
  system1LatencyMs: number;       // Invariant 3: must stay <= 20.0 ms (50 Hz)
  system2LatencyMs: number;       // Invariant 3: > 200.0 ms triggers SAFE_HOLD
  trackingErrorMm: number;
  safetyState: 'NOMINAL' | 'DEGRADED' | 'SAFE_HOLD';
  interlockReason?: string;
}

export interface ReflexTelemetryHUDProps {
  samples: ReflexSample[];
  budgetSystem1Ms?: number;       // default 20.0
  budgetSystem2Ms?: number;       // default 200.0
  onTriggerSafeHold?: () => void;
}
```
- **Visual contract:** 60 fps HTML5 Canvas oscilloscope plotting System-1 (`<= 20 ms` threshold line) vs. System-2 (`<= 200 ms` threshold line), non-compensatory **`SAFE_HOLD`** red interlock banner whenever any threshold breaches, and manual emergency-hold trigger.

### 3.5 `<SensorSpectrumViewer />` *(Sightline Edge — non-RGB sensor & online TTA viewer)*
```ts
export interface SensorSpectrumViewerProps {
  modality: 'event_camera' | 'sar_backscatter' | 'multispectral_earth' | 'pathology_wsi';
  channels: Array<{ id: string; label: string; active: boolean }>;
  ttaDriftScore: number;          // 0..1 normalized feature shift
  ttaRollbackTriggered: boolean;  // Invariant 5: entropy collapse protection
  quantization: { precision: 'FP32' | 'FP16' | 'FP8' | 'INT4' | 'FP4'; accuracyDeltaPct: number; latencyMs: number };
  onToggleChannel?: (channelId: string) => void;
}
```
- **Visual contract:** Multi-band channel mixer (RGB / NIR / SWIR / SAR / Event polarity), live online TTA drift gauge with rollback indicator, and INT4/FP4 quantization delta pill (`<= 2.0%` green vs. `> 2.0%` blocked).

### 3.6 `<ProvenanceDrawer />` *(Cross-Platform — composes `LineageParts` + `ConceptLadder` + `SixLimits`)*
```ts
export interface ProvenanceDrawerProps {
  bundleSha256: string;
  inputAssetSha256: string;
  c2paVerified: boolean;
  fundamentalLimit: 'information' | 'waiting_or_movement' | 'feedback_or_delay' | 'sample_support' | 'boundary_constraint' | 'incentive_or_proxy_gap';
  cvprSubtheme: string;
  whyLadder: {
    whatChanged: string;
    whyItHelps: string;
    whyThatMatters: string;
    simplePicture: string;
    disproofTest: string;
  };
  reviewStatus: 'draft_awaiting_meaning_review' | 'approved' | 'rejected';
  claimsAllowed: boolean;
}
```
- **Visual contract:** Shared right-hand inspector drawer displaying the SHA-256 chain, C2PA verification badge, raw Evidence Bundle JSON copy/download, and the pinned CVPR 2026 5-Rung Why-Ladder card.

---

## 4. Upstream PR Checklist for `mehtama1234/signal-desk-ui`

Once Codex finishes `packages/signal-vision-ui` in `sightline-vision-os`, upstreaming it into `mehtama1234/signal-desk-ui` requires only:
1. Move `packages/signal-vision-ui/src/*` → `signal-desk-ui/src/vision/*`
2. Add `"./vision"` to `signal-desk-ui/package.json` `exports`
3. Verify `npm run tokens:check && npm run check && npm run consumer:layers && npm run size && npm run a11y:signoff` passes cleanly.

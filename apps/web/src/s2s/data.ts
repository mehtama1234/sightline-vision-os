/* Generated from the approved prototype content (data.js). Every number cites its file:line. */
import type { ModelSpec } from './model';

export const MODEL: ModelSpec = {
  "alt": "Isometric scale model of Sightline Vision OS as an inspection line: ingest, cache, worker pools, the gate arch in rust, evidence bundle, review desk, and a ghost learning loop.",
  "focus": "gate",
  "focusName": "the invariant gate arch",
  "parts": [
    {
      "x": 0.0,
      "y": -62.9,
      "z": 0.0,
      "a": 47.6,
      "b": 42.5,
      "h": 25.5,
      "id": "learn",
      "kind": "ghost",
      "label": "Learning loop",
      "source": "not built",
      "dy": -8.5
    },
    {
      "x": 0.0,
      "y": 0.0,
      "z": 0.0,
      "a": 47.6,
      "b": 37.4,
      "h": 25.5,
      "id": "review",
      "label": "Meaning review",
      "note": "a person approves claims",
      "tx": 2
    },
    {
      "x": 5.1,
      "y": 52.7,
      "z": 0.0,
      "a": 37.4,
      "b": 27.2,
      "h": 17.0,
      "id": "bundle",
      "label": "Evidence Bundle",
      "note": "hashed, signed receipt",
      "sz": 3,
      "dy": 8.5
    },
    {
      "x": 0.0,
      "y": 136.0,
      "z": 0.0,
      "a": 9.35,
      "b": 11.05,
      "h": 25.5,
      "id": "pillarA",
      "dy": 17.0
    },
    {
      "x": 38.25,
      "y": 136.0,
      "z": 0.0,
      "a": 9.35,
      "b": 11.05,
      "h": 25.5,
      "id": "pillarB",
      "dy": 17.0
    },
    {
      "x": 0.0,
      "y": 136.0,
      "z": 25.5,
      "a": 47.6,
      "b": 11.05,
      "h": 8.5,
      "id": "gate",
      "label": "Invariant gates",
      "note": "run even on a cache hit",
      "dy": 17.0
    },
    {
      "x": 0.0,
      "y": 167.45,
      "z": 0.0,
      "a": 47.6,
      "b": 40.8,
      "h": 39.1,
      "id": "workers",
      "label": "Worker pools",
      "note": "8 pools in the mock",
      "slots": 8,
      "tone": "esp",
      "dy": 25.5
    },
    {
      "x": 0.0,
      "y": 221.85,
      "z": 0.0,
      "a": 47.6,
      "b": 32.3,
      "h": 23.8,
      "id": "dag",
      "label": "DAG orchestrator",
      "note": "caches each run",
      "sz": 2,
      "dy": 34.0
    },
    {
      "x": 0.0,
      "y": 271.15,
      "z": 0.0,
      "a": 47.6,
      "b": 37.4,
      "h": 32.3,
      "id": "ingest",
      "label": "Ingest + CAS store",
      "note": "SHA-256 pins input",
      "sx": 3,
      "dy": 42.5
    },
    {
      "x": 11.05,
      "y": 277.1,
      "z": 32.3,
      "a": 25.5,
      "b": 25.5,
      "h": 17.0,
      "id": "lens",
      "kind": "cyl",
      "lens": true,
      "dy": 42.5
    }
  ],
  "focusGroup": [
    "pillarA",
    "pillarB"
  ]
};

export interface Step { title: string; body: string; src: string; part: string; partName: string }

export const STEPS: Step[] = [
  {
    "title": "Pin the input with SHA-256",
    "body": "The upload is hashed. The orchestrator refuses any run whose input is not pinned.",
    "src": "packages/orchestrator/dag.py:71-72",
    "part": "ingest",
    "partName": "Ingest + CAS store"
  },
  {
    "title": "Hash the parameters, check the cache",
    "body": "The cache key is the input hash, the model version and the parameter hash.",
    "src": "packages/core/crypto.py:47 · packages/orchestrator/dag.py:74-80",
    "part": "dag",
    "partName": "DAG orchestrator"
  },
  {
    "title": "Run the worker pool",
    "body": "The orchestrator calls the worker. Offline, a deterministic mock worker answers.",
    "src": "packages/orchestrator/dag.py:84-91",
    "part": "workers",
    "partName": "Worker pools"
  },
  {
    "title": "Run the gate, every time",
    "body": "The gate runs even when the cache answers. A failed gate cannot be averaged away.",
    "src": "packages/orchestrator/dag.py:96-98 · packages/core/invariants.py",
    "part": "gate",
    "partName": "Invariant gates"
  },
  {
    "title": "Seal the Evidence Bundle",
    "body": "The result is written as canonical JSON and its own SHA-256 is stored with it.",
    "src": "packages/core/crypto.py:84",
    "part": "bundle",
    "partName": "Evidence Bundle"
  },
  {
    "title": "A person reviews the meaning",
    "body": "Claims stay draft. A separate review call records Approve, Request revision or Reject.",
    "src": "apps/api/main.py:1232 · packages/products/verify/pipeline.py:94",
    "part": "review",
    "partName": "Meaning review desk"
  }
];

export type ClaimKind = 'code' | 'doc' | 'run' | 'conflict' | 'unknown';

export interface Claim { id: string; claim: string; value: string; kind: ClaimKind; src: string; quote?: string; note?: string }

export const CLAIMS: Claim[] = [
  {
    "id": "C-01",
    "claim": "Fast-loop (System-1) latency budget",
    "value": "20.0 ms",
    "kind": "code",
    "src": "packages/core/invariants.py:19",
    "quote": "SYSTEM1_LATENCY_BUDGET_MS = 20.0"
  },
  {
    "id": "C-02",
    "claim": "Planning (System-2) latency budget",
    "value": "200.0 ms",
    "kind": "code",
    "src": "packages/core/invariants.py:20",
    "quote": "SYSTEM2_LATENCY_BUDGET_MS = 200.0"
  },
  {
    "id": "C-03",
    "claim": "Spatial: largest allowed reprojection error",
    "value": "2.5 px",
    "kind": "code",
    "src": "packages/core/invariants.py:23",
    "quote": "SPATIAL_MAX_REPROJECTION_PX = 2.5"
  },
  {
    "id": "C-04",
    "claim": "Spatial: largest allowed scale variance",
    "value": "5.0 %",
    "kind": "code",
    "src": "packages/core/invariants.py:24",
    "quote": "SPATIAL_MAX_SCALE_VARIANCE_PCT = 5.0"
  },
  {
    "id": "C-05",
    "claim": "Spatial: lowest allowed viewport rate — a hard block the agent guide leaves out",
    "value": "60.0 fps",
    "kind": "conflict",
    "note": "AGENTS.md:18 lists only reprojection and scale variance for the Spatial gate.",
    "src": "packages/core/invariants.py:25",
    "quote": "SPATIAL_MIN_VIEWPORT_FPS = 60.0"
  },
  {
    "id": "C-06",
    "claim": "Edge: largest allowed accuracy drop",
    "value": "2.0 %",
    "kind": "code",
    "src": "packages/core/invariants.py:28",
    "quote": "EDGE_MAX_ACCURACY_DELTA_PCT = 2.0"
  },
  {
    "id": "C-07",
    "claim": "Edge: largest allowed drift score",
    "value": "0.75",
    "kind": "code",
    "src": "packages/core/invariants.py:29",
    "quote": "EDGE_MAX_TTA_DRIFT_SCORE = 0.75"
  },
  {
    "id": "C-08",
    "claim": "Shield: largest allowed perturbation drift",
    "value": "0.12",
    "kind": "code",
    "src": "packages/core/invariants.py:287",
    "quote": "SHIELD_MAX_PERTURBATION_DRIFT = 0.12"
  },
  {
    "id": "C-09",
    "claim": "Atlas: largest allowed cloud cover",
    "value": "35.0 %",
    "kind": "code",
    "src": "packages/core/invariants.py:293",
    "quote": "ATLAS_MAX_CLOUD_COVER_PCT = 35.0"
  },
  {
    "id": "C-10",
    "claim": "Largest upload accepted",
    "value": "128 MiB",
    "kind": "code",
    "src": "apps/api/main.py:153",
    "quote": "MAX_ASSET_UPLOAD_BYTES = 128 * 1024 * 1024"
  },
  {
    "id": "C-11",
    "claim": "Studio baseline steps in the mock worker",
    "value": "50",
    "kind": "code",
    "src": "packages/workers/mock_worker.py:164",
    "quote": "baseline_steps = 50"
  },
  {
    "id": "C-12",
    "claim": "Number of products — README says five; the app routes seven plus a chain screen",
    "value": "5 vs 7",
    "kind": "conflict",
    "note": "apps/web/src/App.tsx:41-48 routes Spatial, Studio, Verify, Reflex, Edge, Shield, Atlas and Flywheel.",
    "src": "README.md:3",
    "quote": "> **One Composable Visual Intelligence Platform. Five North-Star Products. Built on `@<owner>/signal-desk-ui` + `./vision` extensions, grou…"
  },
  {
    "id": "C-13",
    "claim": "Number of invariants — docs say six; the code has eight gate evaluators",
    "value": "6 vs 8",
    "kind": "conflict",
    "note": "packages/core/invariants.py defines evaluate_invariant_1 to evaluate_invariant_8 (Shield is 7, Atlas is 8).",
    "src": "AGENTS.md:3",
    "quote": "…h trace in **`<owner>/sightline-vision-os`** must obey both the **6 Non-Negotiable Visual OS Invariants** and the **First-Principles Research + Mental-M…"
  },
  {
    "id": "C-14",
    "claim": "Number of worker pools — the docstring says six; the dispatch has eight",
    "value": "6 vs 8",
    "kind": "conflict",
    "note": "packages/workers/mock_worker.py:55-64 dispatches to 8 pools; shield_guard and atlas_eo were added.",
    "src": "packages/workers/mock_worker.py:1",
    "quote": "\"\"\"Deterministic Zero-GPU MockVisionWorker implementing all 6 distinct worker pools (ADR-003).\"\"\""
  },
  {
    "id": "C-15",
    "claim": "Safe hold on low confidence — the guide says it; the gate has no confidence check",
    "value": "—",
    "kind": "conflict",
    "note": "The Reflex gate checks only the two latencies and kinematic bounds (packages/core/invariants.py:120-127); the telemetry frame has no confidence field (packages/core/models.py:146-158).",
    "src": "AGENTS.md:16",
    "quote": "…20.0 ms` (`50 Hz`). If System-2 planning latency exceeds `200.0 ms`, confidence drops below safety threshold, or kinematic/collision envelopes are breached, the controller MUST t…"
  },
  {
    "id": "C-16",
    "claim": "Spatial 3D world built in under 15 s — README only; no gate checks it",
    "value": "< 15 s",
    "kind": "doc",
    "note": "The mock formula splat_refine_s = 3.8 + view_count * 0.317 (packages/workers/mock_worker.py:118) gives 11.41 s at 24 views.",
    "src": "README.md:13",
    "quote": "…rough → metric-accurate, click-to-segment 3D Gaussian Splat world in `< 15 s` | `information` | `<SplatViewport />` *(extends `./three`)* |"
  },
  {
    "id": "C-17",
    "claim": "Worker circuit breaker after consecutive timeouts — docs only, no code found",
    "value": "—",
    "kind": "unknown",
    "note": "A search of packages/ and apps/api/ finds no 429, queue-depth or timeout-counter logic.",
    "src": "docs/vision/SECURITY-AND-RECOVERY.md:94",
    "quote": "…*Level 3 — Fail-Closed Circuit Open** | Worker pool unhealthy (`>= 5` consecutive timeouts or `> 200 ms` System-2 stall) | **Reflex:** Immediate `SAFE_HOLD` int…"
  },
  {
    "id": "C-18",
    "claim": "Research corpus behind the tagline (papers)",
    "value": "4,073",
    "kind": "unknown",
    "note": "Lives in a separate research repo; not checkable here.",
    "src": "README.md:3",
    "quote": "…on `@<owner>/signal-desk-ui` + `./vision` extensions, grounded in 4,073 CVPR 2026 papers, 65 canonical subthemes, 29 industrial labs, and 6 f…"
  },
  {
    "id": "C-19",
    "claim": "Python tests re-run here",
    "value": "236 passed · 6 skipped",
    "src": "pytest tests specs/acceptance · re-run 2026-12-12",
    "kind": "run",
    "note": "The 6 skips are opt-in Postgres tests (need a database URL)."
  },
  {
    "id": "C-20",
    "claim": "Acceptance tests in the gate file — an ADR says 8/8",
    "value": "8 / 8",
    "kind": "run",
    "note": "Re-run here: 8 passed.",
    "src": "specs/ADRs/ADR-004-flywheel-security-cost-and-extensions.md:32",
    "quote": "…`pytest specs/acceptance/test_invariants.py -v` remains 100% passing (8/8 tests, 5 baseline golden fixtures preserved)."
  }
];

export const CLAIM_KIND_LABEL: Record<ClaimKind, string> = {
  code: 'In the code',
  doc: 'Stated in docs',
  run: 'Re-run here',
  conflict: 'Conflict',
  unknown: 'Unknown',
};

/** Parts the repo says are not built. Drawn as ghosts, never as zeros. */
export const GHOSTS = [
  {
    tag: 'learning',
    name: 'Learning loop',
    why: 'Redaction, training export and model promotion are written as “not implemented”.',
    needs: 'docs/vision/DATA-CALIBRATION-FLYWHEEL.md:3 → an implemented export',
  },
  {
    tag: 'deploy',
    name: 'Production deployment',
    why: 'The runbook says production infrastructure is not yet provisioned.',
    needs: 'dated staging drill evidence',
  },
  {
    tag: 'load',
    name: 'Compute load ladder',
    why: 'Docs describe a 429 and circuit-breaker ladder; no code implements it.',
    needs: 'orchestrator or worker code',
  },
] as const;

export const ALWAYS = [
  { eyebrow: 'Always · 01', plain: 'The input is pinned', turn: 'before any model sees it.' },
  { eyebrow: 'Always · 02', plain: 'A good average', turn: 'never buys back a failed gate.' },
  { eyebrow: 'Always · 03', plain: 'Claims stay draft', turn: 'until a person reviews them.' },
] as const;

export interface DeckItem {
  big: string;
  label: string;
  src?: string;
}

export interface Slide {
  title: string;
  dark: boolean;
  eyebrow: string;
  h2: string;
  h2Turn: string;
  kind: 'model' | 'steps' | 'nums' | 'ghosts';
  items: DeckItem[];
  cap?: string;
  dwg: string;
}

export const SLIDES: Slide[] = [
  {
    title: 'Title',
    dark: true,
    eyebrow: 'Sightline Vision OS · deck',
    h2: 'One line for every image.',
    h2Turn: 'Gates that cannot be averaged away.',
    kind: 'model',
    items: [],
    cap: 'FIG. D1 — The inspection line, assembled. Rust: the gates.',
    dwg: 'SL-D01',
  },
  {
    title: 'How',
    dark: false,
    eyebrow: 'How it works',
    h2: 'Pin, check, seal.',
    h2Turn: 'Then a person reviews.',
    kind: 'steps',
    items: [
      { big: '1', label: 'Every input is pinned with SHA-256.' },
      { big: '2', label: 'The gate runs on every run, cache or not.' },
      { big: '3', label: 'The result is sealed; claims stay draft.' },
    ],
    dwg: 'SL-D02',
  },
  {
    title: 'Proof',
    dark: false,
    eyebrow: 'Proof · what runs here',
    h2: 'The limits are constants.',
    h2Turn: 'The tests pass offline.',
    kind: 'nums',
    items: [
      { big: '20.0 ms', label: 'fast-loop budget', src: 'invariants.py:19' },
      { big: '200.0 ms', label: 'planning budget', src: 'invariants.py:20' },
      { big: '236', label: 'tests passed, 6 skipped', src: 're-run 2026-12-12' },
    ],
    dwg: 'SL-D03',
  },
  {
    title: 'What is not proven',
    dark: false,
    eyebrow: 'What is not proven',
    h2: 'No learning loop.',
    h2Turn: 'No production run yet.',
    kind: 'ghosts',
    items: [
      { big: '—', label: 'Learning loop', src: 'source: not implemented' },
      { big: '—', label: 'Production deploy', src: 'source: staging drill' },
      { big: '—', label: 'Compute load ladder', src: 'source: no code yet' },
    ],
    cap: 'FIG. D4 — Ghosts: dashed and hatched until built.',
    dwg: 'SL-D04',
  },
  {
    title: 'Where the docs disagree',
    dark: true,
    eyebrow: 'Honesty',
    h2: 'The docs undercount the code.',
    h2Turn: 'We show both.',
    kind: 'nums',
    items: [
      { big: '5 vs 7', label: 'products', src: 'README.md · App.tsx' },
      { big: '6 vs 8', label: 'gates', src: 'AGENTS.md · invariants.py' },
      { big: '6 vs 8', label: 'worker pools', src: 'mock_worker.py:1 · :55-64' },
    ],
    dwg: 'SL-D05',
  },
];

/**
 * Where each gated metric's limit lives in code. The API does not serve these
 * constants, so the gate board shows the limit as a ghost that names this
 * source, unless the run's own gate evaluation reports it (`detailKey`).
 */
export const METRIC_LIMITS: Record<string, { label: string; cmp: '≤' | '≥'; src: string; detailKey?: string }> = {
  reprojection_error_px: { label: 'Reprojection error', cmp: '≤', src: 'packages/core/invariants.py:23' },
  metric_scale_variance_pct: { label: 'Scale variance', cmp: '≤', src: 'packages/core/invariants.py:24' },
  viewport_fps: { label: 'Viewport rate', cmp: '≥', src: 'packages/core/invariants.py:25' },
  accuracy_delta_pct: { label: 'Accuracy drop', cmp: '≤', src: 'packages/core/invariants.py:28' },
  tta_drift_score: { label: 'Drift score', cmp: '≤', src: 'packages/core/invariants.py:29', detailKey: 'max_drift_score' },
  perturbation_cosine_drift: { label: 'Perturbation drift', cmp: '≤', src: 'packages/core/invariants.py:287', detailKey: 'max_perturbation_drift' },
  radiometric_calibration_error_pct: { label: 'Radiometric error', cmp: '≤', src: 'packages/core/invariants.py:290' },
  cross_band_agreement_score: { label: 'Cross-band agreement', cmp: '≥', src: 'packages/core/invariants.py:291' },
  geo_or_scale_registration_px: { label: 'Registration', cmp: '≤', src: 'packages/core/invariants.py:292' },
  cloud_cover_pct: { label: 'Cloud cover', cmp: '≤', src: 'packages/core/invariants.py:293' },
};

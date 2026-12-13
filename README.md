# Sightline Vision OS (`sightline-vision-os`)

> **One Composable Visual Intelligence Platform. Five North-Star Products, plus Shield and Atlas in code. Built on `@mehtama1234/signal-desk-ui` + `./vision` extensions, grounded in 4,073 CVPR 2026 papers, 65 canonical subthemes, 29 industrial labs, and 6 fundamental limits.**

---

## What Is Sightline Vision OS?

For twenty years, computer vision teams rebuilt disconnected silos for 3D reconstruction, video generation, document/UI understanding, robotics control, and edge sensors. **Sightline Vision OS** unifies those silos into **one composable 4-plane visual platform** powering **five North-Star products** (the code also routes Shield and Atlas):

| Product | Plain-Language Job | Fundamental Limit Attacked | Signal Desk UI `./vision` Primitive |
|---|---|---|---|
| **Sightline Spatial** | Phone walk-through → metric-accurate, click-to-segment 3D Gaussian Splat world in `< 15 s` (target; not yet measured) | `information` | `<SplatViewport />` *(extends `./three`)* |
| **Sightline Studio** | Sub-second 4-step layout/pose-locked image editing + fast hybrid-anchor video with C2PA receipts | `waiting_or_movement` + `boundary_constraint` | `<ControlGraphStage />` *(composes `./creative` + `./flow`)* |
| **Sightline Verify** | Zero-hallucination document, chart & GUI agent: every claim pinned to `[x1, y1, x2, y2]` + swap-test verified | `incentive_or_proxy_gap` | `<CoordEvidenceCanvas />` |
| **Sightline Reflex** | Real warehouse/factory logs → 3DGS/World-Model sim + 50 Hz (`<= 20 ms`) safety-gated dual-speed robot controller | `feedback_or_delay` | `<ReflexTelemetryHUD />` *(upgrades `robotics` + `AgenticKillSwitch`)* |
| **Sightline Edge** | Private, offline medical/satellite/event-camera copilot with online TTA drift guard & INT4 NPU runtime | `sample_support` + `boundary_constraint` | `<SensorSpectrumViewer />` |
| **Cross-Platform** | C2PA cryptographic provenance tree + Evidence Bundle JSON + live CVPR 2026 *"Why This Works"* 5-Rung Why-Ladder | All 6 limits | `<ProvenanceDrawer />` *(composes `LineageParts` + `ConceptLadder`)* |

---

## Repository Organization (Fleet Standard)

- **Product Platform Repo (this repo):** [`mehtama1234/sightline-vision-os`](https://github.com/mehtama1234/sightline-vision-os) — Specs, OpenAPI/WebSocket/Evidence-Bundle contracts, ADRs, Signal Desk UI `./vision` extensions, golden zero-GPU fixtures, executable acceptance tests, and Codex build handoff.
- **Background Research Repo:** [`mehtama1234/cv-conference-analysis`](https://github.com/mehtama1234/cv-conference-analysis) — 4,073 CVPR 2026 papers, 65 subthemes, 8 deep surveys (45k+ words), 8 validated MML briefs, 8 Zero-GPU verification labs (8/8 PASS), and 24 NotebookLM podcast kits.
- **Frontend Design System:** [`mehtama1234/signal-desk-ui`](https://github.com/mehtama1234/signal-desk-ui) (`@mehtama1234/signal-desk-ui` v0.3.0) — Base design tokens, CSS cascade layers (`@layer sd.tokens, sd.components, sd.boards`), `./three`, `./flow`, `./creative`, `./quality`, `./agent`, `./workspace`, extended with `./vision`.

```text
sightline-vision-os/
├── AGENTS.md                                   # Visual OS invariants (6 documented; code enforces 8) + MML contract
├── CODEX-PROMPT.md                             # Copy-paste Stage A + Stage B Master Kickoff Prompt for Codex
├── docs/vision/
│   ├── PLATFORM-NORTH-STAR.md                  # Visionary thesis, 4-Plane architecture & Build-vs-Adopt split
│   ├── PRODUCT-PORTFOLIO.md                    # Deep blueprints for all 5 North-Star products
│   ├── SYSTEM-DESIGN-BACKEND.md                # FastAPI, DAG Orchestrator, GPU/Edge Workers, Postgres/pgvector
│   ├── SYSTEM-DESIGN-FRONTEND.md               # App shell, state, realtime & @mehtama1234/signal-desk-ui wiring
│   ├── SIGNAL-UI-KIT-EXTENSIONS.md             # Exact TypeScript props & CSS layer contract for ./vision subpath
│   └── CODEX-HANDOFF-SPEC.md                   # 6 bounded build waves & verification gates
├── specs/
│   ├── contracts/
│   │   ├── openapi.yaml                        # Complete OpenAPI 3.1 REST + SSE contract
│   │   ├── ws-telemetry.schema.json            # 50 Hz Dual-Speed VLA Reflex WebSocket schema
│   │   └── evidence-bundle.schema.json         # Deterministic SHA-256 + C2PA Evidence Bundle schema
│   ├── ADRs/
│   │   ├── ADR-001-signal-desk-ui-vision-subpath.md
│   │   ├── ADR-002-non-compensatory-visual-safety-gates.md
│   │   ├── ADR-003-offline-zero-gpu-mock-runtime.md
│   │   ├── ADR-004-flywheel-security-cost-and-extensions.md
│   │   ├── ADR-005-agentic-procedure-search-and-offline-distillation.md
│   │   ├── ADR-006-versioned-learning-data-handling-policy.md
│   │   └── ADR-007-attested-learning-evaluation-runners.md
│   ├── EXTENSION-GUIDE.md                      # How to add Product 6+ or a new CVPR/SIGGRAPH module
│   ├── fixtures/                               # 5 golden zero-GPU fixtures (one per North-Star product)
│   └── acceptance/
│       └── test_invariants.py                  # Runnable pytest suite validating contracts, fixtures & invariants
└── knowledge/cvpr-2026/
    └── TRACEABILITY-MATRIX.md                  # Pinned evidence map back to cv-conference-analysis
```

---

## Quick Verification (Zero-GPU, Offline)

Run the acceptance invariant suite immediately:

```bash
pytest specs/acceptance/test_invariants.py -v
```

To hand off to Codex for full monorepo implementation (`packages/`, `apps/api`, `apps/web`), copy and paste [`CODEX-PROMPT.md`](CODEX-PROMPT.md).

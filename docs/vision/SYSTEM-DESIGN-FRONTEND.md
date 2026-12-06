# Sightline Vision OS — Frontend System Design (`apps/web`)

## 1. Stack & Design System Integration
- **Framework:** Next.js 15 (App Router) or Vite + React 19 + TypeScript (strict)
- **Design System:** version-pinned `@mehtama1234/signal-desk-ui` public `./vision` entry for reusable primitives and tokens; product adapters and application shell remain local
- **CSS Architecture:** Strict adherence to `@layer sd.tokens, sd.components, sd.boards;` — app-level overrides stay unlayered or in `sd.components` using `var(--sd-*)` tokens only. Zero hardcoded colors.
- **State & Realtime:**
  - **TanStack Query:** REST caching for `/v1/assets`, `/v1/spatial/reconstruct`, `/v1/studio/generate`, `/v1/edge/tta-heartbeat`, `/v1/research/trace/{product}`
  - **Zustand:** Interactive viewport camera pose, active claim selection, guide lock state, and right-inspector tab state
  - **Native `EventSource` (SSE):** Streaming coordinate-pinned tokens from `/v1/verify/query`
  - **Native `WebSocket`:** 50 Hz telemetry stream from `/v1/reflex/stream` rendered onto an off-React-render HTML5 Canvas (`requestAnimationFrame` ring buffer so 50 Hz messages never cause React re-render jank)

---

## 2. Unified Sightline Studio Shell

All 5 North-Star products share **one consistent 3-pane workspace** built with `@mehtama1234/signal-desk-ui/workspace`:

```text
+----------------------------------------------------------------------------------+
| Top Bar: Sightline Vision OS  |  Active Asset SHA-256  |  Gate Status  | Theme   |
+-------------------+------------------------------------------+-------------------+
| Left Rail         | Center Stage (Product-Specific Viewport) | Right Inspector   |
| - Spatial         |                                          | - Gate Scorecard  |
| - Studio          |  Spatial -> <SplatViewport />            | - Provenance/C2PA |
| - Verify          |  Studio  -> <ControlGraphStage />        | - Why This Works  |
| - Reflex          |  Verify  -> <CoordEvidenceCanvas />      |   (CVPR 2026 MML) |
| - Edge            |  Reflex  -> <ReflexTelemetryHUD />       |                   |
|                   |  Edge    -> <SensorSpectrumViewer />     | <ProvenanceDrawer>|
| Asset Queue       |                                          |                   |
| (SHA-256 pinned)  |                                          |                   |
+-------------------+------------------------------------------+-------------------+
```

---

## 3. Golden Offline Mode & Playwright E2E Contract

1. **Zero-GPU Demo Switch:** When `NEXT_PUBLIC_SIGHTLINE_MODE=mock` (default in CI), every product view loads its corresponding golden fixture from `specs/fixtures/*.json` via `apps/api` (FastAPI `MockVisionWorker`) so every slider, bounding-box hover, 50 Hz oscilloscope spike, `SAFE_HOLD` trigger, and C2PA provenance drawer works identically offline.
2. **Responsive & Theme Signoff:**
   - Desktop viewport: `1280×800` (Light & Dark themes)
   - Mobile viewport: `390×844` (Right Inspector collapses into a slide-over drawer; zero horizontal overflow)
   - Zero uncaught `console.error` or failed network requests across all 5 product routes (`/spatial`, `/studio`, `/verify`, `/reflex`, `/edge`).

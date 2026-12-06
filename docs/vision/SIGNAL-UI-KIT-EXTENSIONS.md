# Signal Desk UI Consumption

Sightline Studio consumes the public `@mehtama1234/signal-desk-ui` package directly. The `./vision` entry owns reusable vision components; this repository owns API adapters, product navigation, product-specific panels, and the application shell.

## Public package boundary

- Import components and types from `@mehtama1234/signal-desk-ui/vision`.
- Import shared design tokens from `@mehtama1234/signal-desk-ui/tokens.css` and vision component styles from `@mehtama1234/signal-desk-ui/css/vision.css`.
- Preserve the upstream cascade order `@layer sd.tokens, sd.components, sd.boards`; in particular, shared primitives are styled within `@layer sd.components` and consumers must not reach into kit internals.
- Pin consumers to an immutable package version or Git commit. The current Git source is recorded in `apps/web/package.json` and `pnpm-lock.yaml`.
- Run the upstream package's own type, unit, size, and release checks in its repository. Run app integration typecheck, build, and Playwright checks here.

## Component mapping

| Sightline surface | Shared component |
|---|---|
| Spatial reconstruction | `SplatViewport` |
| Verify and Shield evidence coordinates | `CoordEvidenceCanvas` |
| Studio generation controls | `ControlGraphStage` |
| Reflex telemetry and interlock | `ReflexTelemetryHUD` |
| Edge and Atlas sensor channels | `SensorSpectrumViewer` |
| Evidence provenance | `ProvenanceDrawer` |

The six public `./vision` components covered by this contract are `SplatViewport`, `CoordEvidenceCanvas`, `ControlGraphStage`, `ReflexTelemetryHUD`, `SensorSpectrumViewer`, and `ProvenanceDrawer`.

Do not copy component implementations or base styles into this repository. Keep product-specific status, run history, and gate scorecards in the app when their interaction differs from the reusable component contract.

## Future graphics entry

Lumen's current workflows need a contact oscilloscope, relighting scrubber, OpenUSD hierarchy inspector, and geometry gate panel. These belong in a future `@mehtama1234/signal-desk-ui/graphics` entry only after design-canvas review, accessible interaction specifications, example data, and per-entry size budgets are complete. Until then, Lumen keeps its product-specific controls and consumes shared tokens and shared evidence/MML types from `./vision` where their semantics match.

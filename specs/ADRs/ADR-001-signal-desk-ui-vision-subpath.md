# ADR-001: Extend `@mehtama1234/signal-desk-ui` via Optional `./vision` Subpath

- **Status:** Accepted
- **Date:** 2026-12-02

## Context
Sightline Vision OS requires 6 interactive visual primitives (3DGS progressive splat viewport, coordinate-grounded evidence canvas, controllable generation stage, 50 Hz WebSocket reflex oscilloscope, non-RGB sensor/TTA viewer, and C2PA/Why-Ladder provenance drawer). Our organization already maintains `@mehtama1234/signal-desk-ui` (`v0.3.0`) with strict CSS cascade layers (`@layer sd.tokens, sd.components, sd.boards`), `size-budget.json` limits, and optional `three` peer dependency.

## Decision
1. Reuse `@mehtama1234/signal-desk-ui` tokens, typography, `./workspace`, `./surfaces`, `./flow`, `./creative`, `./three`, `./quality`, `./agent`, and `src/research/` (`ConceptLadder`, `SixLimits`, `EvidenceChain`, `AgenticKillSwitch`) directly.
2. Build the 6 new interactive primitives in `packages/signal-vision-ui` strictly inside `@layer sd.components` using `var(--sd-*)` tokens and optional `three` peer dependency, designed to upstream cleanly as `@mehtama1234/signal-desk-ui/vision`.

## Consequences
- Zero bundle bloat for non-vision consumers of `signal-desk-ui`.
- Shared visual language across `sightline-vision-os`, `world-models-os`, and `governed-physical-ai-platform`.

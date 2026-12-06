# ADR-005: AST-Sandboxed Agentic Procedure Search & Offline Hill-Climbing Distillation

- **Status:** Proposed (Stage A Extension Blueprint)
- **Date:** 2026-12-04
- **Research Grounding:** `arXiv:2612.06322` (*Agentic Geometric Perception*), `arXiv:2606.13673` (*SpatialClaw*, NeurIPS 2026), `arXiv:2612.05579` (*Agentic Hill Climbing*), `arXiv:2607.08124` (*TTHE*), and `mehtama1234/cv-conference-analysis/research/deep-surveys/09-cross-field-agentic-procedure-search.md` (`labs/lab09_agentic_procedure_search.py`).

## Context
Sightline Vision OS currently executes fixed per-product DAGs in `packages/orchestrator/`. While deterministic and fast, fixed pipelines fail on in-the-wild edge cases that break baked-in assumptions (e.g., glass reflections fooling optical flow, low-overlap multi-view pairs, or novel manipulation failures). Conversely, running a multi-turn coding agent directly inside real-time loops violates our 50 Hz (`<= 20.0 ms`) Reflex invariant, and unsupervised agent self-checks still fail on uncalibrated single-view absolute scale.

## Decision
1. **Optional Agentic Procedure Search Mode for Spatial & Verify (Async / Hard-Case Path):**
   - Expose an AST-checked, network-isolated Python kernel pre-loaded with Sightline's existing worker callables (`perception`, `geometry`, `vlm`, `draw/crop`) so hard inputs can run per-sample program synthesis when fixed DAGs return `CALIBRATION_REQUIRED` or `GATED_BLOCKED`.
   - **Non-Compensatory Outer Gate:** Every agent-synthesized output MUST still pass **Invariant 1** (SHA-256 Evidence Bundle recording the synthesized script hash), **Invariant 2** (Coord + Swap-Test), and **Invariant 4** (`reprojection_error_px <= 2.5`, `metric_scale_variance_pct <= 5.0`)—directly preventing the uncalibrated single-view scale failure documented in `arXiv:2612.06322`.
2. **Offline Agentic Hill-Climbing for Sightline Reflex (Never Online in 50 Hz Loop):**
   - **Hard Law:** Coding agents NEVER run inside the 50 Hz System-1 reflex loop (`Invariant 3`).
   - Instead, recorded `SAFE_HOLD` failure traces enter the **Cross-Product Flywheel** (`packages/storage/`), where an offline agent runs simulation-grounded *prefix → edit → resume* search (referencing `arXiv:2612.05579`) and distills verified corrections back into the fast real-time policy checkpoint.

## Consequences
- Captures the 5.8× / +11–24 pt accuracy upside of per-sample code-as-action-interface on hard in-the-wild cases without sacrificing 50 Hz physical safety or metric certification.

## Current implementation boundary

The current endpoints are proof-of-contract prototypes. Spatial search validates candidate Python syntax against an AST denylist and evaluates caller-provided metric values; it does not execute the candidate script, perform synthesis, or load worker callables. Reflex distillation evaluates caller-provided simulated timings and bounds; it does not verify a stored SAFE_HOLD trace, run a simulation, train a model, or activate a checkpoint. Both routes require explicit route capabilities, persist draft-only evidence in the verified tenant, and must not be treated as deployed agent execution or model learning.

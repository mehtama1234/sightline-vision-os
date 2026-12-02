# ADR-003: Deterministic Zero-GPU `MockVisionWorker` Runtime for CI & Codex

- **Status:** Accepted
- **Date:** 2026-12-02

## Context
Production vision backbones (`VGGT`, `gsplat`, `FLUX`, `Qwen2.5-VL`, `Cosmos`) require H100/A100 GPUs and large weights, which breaks fast local iteration, deterministic CI, and autonomous Codex verification.

## Decision
Every worker pool implements one uniform `VisionWorker` contract whose default mode (`SIGHTLINE_WORKER_MODE=mock`) executes deterministically on CPU using `specs/fixtures/*.json` and real mathematical gate evaluators (SHA-256 hashing, bounding-box/swap-test checks, latency/interlock checks, quantization/drift gates). Production GPU adapters plug in behind the identical interface via `SIGHTLINE_WORKER_MODE=gpu`.

## Consequences
100% of unit, integration, contract, and Playwright E2E tests run offline in seconds with zero GPUs and zero paid API keys.

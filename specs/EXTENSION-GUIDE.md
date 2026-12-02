# Sightline Vision OS — Extension Guide (Adding Product 6+ or New Vision Modules)

Every new product or CVPR/SIGGRAPH capability added to `sightline-vision-os` MUST follow this 5-step checklist so platform invariants never erode:

1. **Pin Research Evidence First:** Add the paper/subtheme/lab reference to `knowledge/cvpr-2026/TRACEABILITY-MATRIX.md` (or `knowledge/siggraph-2026/`) with explicit `source_sha256` and `fundamental_limit`.
2. **Define the Non-Compensatory Gate:** Declare the quantitative disproof threshold (latency, error, drift, grounding, or provenance) in `AGENTS.md` and `specs/ADRs/`.
3. **Extend Contracts & Fixtures:** Add endpoints to `specs/contracts/openapi.yaml`, add a deterministic zero-GPU fixture in `specs/fixtures/<product>_*.json`, and register it in `specs/acceptance/test_invariants.py`.
4. **Implement `MockVisionWorker` Before GPU Adapter:** Ensure `pytest specs/acceptance/test_invariants.py` passes offline with zero GPUs before wiring CUDA/vLLM/TensorRT adapters.
5. **Reuse `@mehtama1234/signal-desk-ui` + `./vision`:** Compose existing `@mehtama1234/signal-desk-ui` surfaces and add any new visual primitive strictly under `packages/signal-vision-ui` inside `@layer sd.components`.

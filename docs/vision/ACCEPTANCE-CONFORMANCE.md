# Fixture-Only Acceptance Conformance

The baseline invariant suite (`specs/acceptance/test_invariants.py`) checks repository-owned golden fixtures and contracts. It is not a model benchmark and does not establish that an evaluation runner executed a particular image or computed truthful model metrics.

After a clean checkout with the locked development dependencies installed, run:

```bash
uv run --locked --extra dev python scripts/run-acceptance-conformance.py \
  --output /tmp/sightline-acceptance-conformance.json
```

The runner records the source commit, a SHA-256 over `AGENTS.md`, the acceptance test and all fixture JSON, interpreter/pytest versions, and sorted per-test outcomes. The report has a canonical SHA-256 over its contents and is validated against `specs/contracts/acceptance-conformance-attestation.v1.schema.json`.

The child process uses fixture-only worker mode, hides CUDA/HIP devices, sets offline model-hub flags, and removes common credential variables. The runner does not enforce operating-system network isolation; its report says so explicitly. Treat this as reproducible repository conformance evidence, not as independent runner or model-performance attestation.

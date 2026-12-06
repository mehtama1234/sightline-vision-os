# Fixture-Only Acceptance Conformance

The conformance run covers `specs/acceptance/test_invariants.py` and `specs/acceptance/test_v2_extensions.py`: baseline invariants 1–6, the Shield/Atlas invariants 7–8, local CPU product paths, and mock storage/flywheel integration against repository-owned fixtures and contracts. It is not a model benchmark and does not establish that an evaluation runner executed a particular image or computed truthful learned-model metrics.

After a clean checkout with the locked development dependencies installed, run:

```bash
uv run --locked --extra dev python scripts/run-acceptance-conformance.py \
  --output /tmp/sightline-acceptance-conformance.json
```

The runner records the source commit, a SHA-256 over the acceptance tests, all fixture JSON, contract files and invariant definitions, interpreter/pytest versions, and sorted per-test outcomes. The report has a canonical SHA-256 over its contents and is validated against `specs/contracts/acceptance-conformance-attestation.v1.schema.json`.

The child process uses mock and local CPU paths, hides CUDA/HIP devices, sets offline model-hub flags, and removes common credential variables. The runner does not enforce operating-system network isolation; its report says so explicitly. Treat this as reproducible repository conformance evidence, not as independent runner or model-performance attestation.

# ADR-007: Attested Learning Evaluation Runners

**Status:** Accepted; v2 receipt/API implemented, pending hosted CI and runner-key enrollment  
**Date:** 2026-12-05  
**Scope:** Gate 5 evaluation evidence; no model promotion

## Context

The v1 learning evaluation receipt verifies its schema, exact eight-gate coverage, non-compensatory decision, and canonical digest. The authenticated ingestion route also binds the receipt to the caller's tenant, active consent, current review, and immutable dataset revision. These checks do not establish which process produced caller-supplied metrics. A controller credential and a content digest are not a runner attestation.

## Decision

1. Preserve v1 receipt bytes, history verification, reads, and existing API behavior. Do not reinterpret an old v1 digest as proof of runner identity.
2. Add an additive v2 evaluation submission and receipt contract. A runner signs the canonical submission with Ed25519 outside the API process. The signature binds the evaluation ID, tenant-binding digest, dataset revision, candidate and baseline model digests, suite and runner image digests, all eight gate results, decision, timestamp, runner ID, and key ID.
3. The API compares the signed tenant-binding digest to a domain-separated digest derived from the authenticated tenant. It never trusts a tenant ID from the request. The API also matches the submitted key ID, runner ID, and public key against its configured trusted-key registry before persisting.
4. The stored v2 receipt carries the signed statement, signature, server-derived tenant and recorder IDs, and a canonical receipt digest. Storage verifies the receipt and signature mathematically. API ingestion verifies that the signing key was trusted at the time of submission. Keeping the public key in the immutable receipt allows historical integrity checks after a key is rotated out of the active trust configuration.
5. Unknown, revoked, or mismatched keys, invalid signatures, cross-tenant replay, schema mismatch, failed hard gates reported as `PASS`, stale consent/review, or ineligible dataset state fail closed. Key removal blocks future submissions; it does not rewrite or invalidate an already stored historical receipt.
6. V2 receipts are evaluation evidence only. They do not authorize training, calibration, dataset payload materialization, checkpoint activation, or model promotion. An independently controlled key store, measured runner image, metric provenance, transformation execution receipts, rollback, and forgetting remain separate release gates.

## Compatibility and rollout

- Keep v1 immutable and readable; add the v2 schema and routes without modifying v1 storage rows.
- Require `learning:evaluation:record` and `learning:evaluation:read` on v2 routes using the existing server-resolved principal.
- Configure only runner public keys and stable runner IDs in `SIGHTLINE_LEARNING_EVALUATION_RUNNER_KEYS_JSON`; private signing keys remain in the isolated runner's secret store or HSM and never enter the API environment.
- An empty or malformed trust registry denies v2 ingestion. Local tests generate ephemeral keys; no production runner key is created or committed.
- Existing deployment must explicitly enroll a runner public key before v2 ingestion can operate. This is a deliberate fail-closed rollout prerequisite.

## Consequences

V2 makes receipt origin and tenant binding verifiable while preserving old receipts. It does not prove that the runner image is benign, the measured metrics are correct, or the signed gate calculations followed the intended physics. Those claims need independent runner isolation, reproducible image/source evidence, metric-level validation, and human-owned trust configuration. No model activation path is introduced.

# ADR-007: Attested Learning Evaluation Runners

**Status:** Accepted; v2 receipt/API implemented, pending hosted CI and runner-key enrollment  
**Date:** 2026-12-05  
**Scope:** Gate 5 evaluation evidence; no model promotion

## Context

The v1 learning evaluation receipt verifies its schema, exact eight-gate coverage, non-compensatory decision, and canonical digest. The authenticated ingestion route also binds the receipt to the caller's tenant, active consent, current review, and immutable dataset revision. These checks do not establish which process produced caller-supplied metrics. A controller credential and a content digest are not a runner attestation.

## Decision

1. Preserve v1 receipt bytes, history verification, reads, and existing API behavior. Do not reinterpret an old v1 digest as proof of runner identity.
2. Add an additive v2 evaluation submission and receipt contract. A runner signs the canonical submission with Ed25519 outside the API process. The signature binds the evaluation ID, tenant-binding digest, dataset revision, candidate and baseline model digests, suite and runner image digests, all eight gate results, decision, timestamp, runner ID, and key ID.
3. The API compares the signed tenant-binding digest to a domain-separated digest derived from the authenticated tenant. It never trusts a tenant ID from the request. The active trust registry binds each key ID to one runner ID, public key, runner image SHA-256, and explicit allowlist of suite revisions. The API rejects even a valid signature if the claimed image or suite is outside that enrollment.
4. The stored v2 receipt carries the signed statement, signature, server-derived tenant and recorder IDs, and a canonical receipt digest. Storage verifies the receipt and signature mathematically. API ingestion verifies that the signing key was trusted at the time of submission. Keeping the public key in the immutable receipt allows historical integrity checks after a key is rotated out of the active trust configuration.
5. Unknown, revoked, or mismatched keys, invalid signatures, cross-tenant replay, schema mismatch, failed hard gates reported as `PASS`, stale consent/review, or ineligible dataset state fail closed. Key removal blocks future submissions; it does not rewrite or invalidate an already stored historical receipt.
6. V2 receipts are evaluation evidence only. They do not authorize training, calibration, dataset payload materialization, checkpoint activation, or model promotion. An independently controlled key store, measured runner image, metric provenance, transformation execution receipts, rollback, and forgetting remain separate release gates.

## Compatibility and rollout

- Keep v1 immutable and readable; add the v2 schema and routes without modifying v1 storage rows.
- Require `learning:evaluation:record` and `learning:evaluation:read` on v2 routes using the existing server-resolved principal.
- Configure runner public keys, stable runner IDs, pinned image SHA-256 digests, and explicit suite revision allowlists in `SIGHTLINE_LEARNING_EVALUATION_RUNNER_KEYS_JSON`; private signing keys remain in the isolated runner's secret store or HSM and never enter the API environment.
- The environment value is a JSON object keyed by key ID. Each entry must contain exactly `runner_id`, `public_key_base64`, `runner_image_sha256`, and a non-empty, duplicate-free `allowed_suite_revisions` array (maximum 64 revisions). No wildcard revisions are accepted. For example:
  ```json
  {
    "runner-key-2026-01": {
      "runner_id": "isolated-cpu-evaluator",
      "public_key_base64": "<raw-ed25519-public-key-base64>",
      "runner_image_sha256": "<64-character-lowercase-sha256>",
      "allowed_suite_revisions": ["visual-gates-2026-01"]
    }
  }
  ```
- Enrollment is an operator-owned assertion. Digest allowlisting rejects accidental or unauthorized claim changes; it does not remotely measure or attest what code actually executed.
- Runner producers call `sign_learning_evaluation_runner_submission` with the enrolled public key and a byte-signing callback. Local Ed25519 keys and external HSM/KMS signing adapters use the same canonical statement; the helper verifies the returned signature against that public key before producing the submission.
- An empty or malformed trust registry denies v2 ingestion. Local tests generate ephemeral keys; no production runner key is created or committed.
- Existing deployment must explicitly enroll a runner public key before v2 ingestion can operate. This is a deliberate fail-closed rollout prerequisite.

## Consequences

V2 makes receipt origin, tenant binding, and enrollment policy for suite/image claims verifiable while preserving old receipts. Matching an image digest against trusted configuration does not prove that the runner actually executed those bytes, that they are benign, that metrics are correct, or that gate calculations followed intended physics. Those claims need measured runner isolation, reproducible image/source evidence, metric-level validation, and human-owned trust configuration. No model activation path is introduced.

# ADR-006: Versioned Tenant Data Handling Policy for Learning

**Status:** Accepted architecture; implementation required before any learning payload is materialized  
**Date:** 2026-12-05  
**Scope:** Gate 5 reviewed learning loop

## Context

Sightline now records tenant-scoped consent, lineage-only dataset revisions, and evaluation receipts. Consent events currently identify a `policy_revision`, but the revision does not carry a verifiable policy snapshot. A policy assembled from request fields at grant time would let a caller choose its own retention and privacy settings, and changing the existing v1 event schema would invalidate immutable histories and deployed clients.

The platform must preserve two different facts: a tenant data controller declares the policy and the platform enforces the declared, versioned controls. The platform must not infer lawful basis, choose a legally appropriate retention period, or imply that a digest proves a redaction or privacy transformation was performed.

## Decision

1. **Keep v1 immutable.** The `learning-consent-event.v1` schema and stored events remain valid and readable. Existing v1 consent chains remain revocable and auditable. They are historical authorization records; they do not satisfy new policy-bound learning admission.
2. **Add a v2 consent event for new use.** A v2 grant embeds a canonical, versioned data-handling policy snapshot and its digest. Later events in that consent chain use v2. A new consent ID is required to upgrade an old v1 grant; old chain entries are never rewritten or mixed with v2 events.
3. **Bind policy to the verified tenant controller.** The API derives tenant and actor identity from the authenticated principal. The controller supplies an opaque legal-basis reference and the approved policy contents. The platform records who declared it; it does not validate the legal interpretation.
4. **Make the policy explicit and immutable.** At minimum the snapshot declares allowed use scopes and purpose, source/data categories, a `retention_anchor` of `asset_registered_at`, a retention interval, the expiry action, a redaction transformation profile digest, a differential-privacy profile digest, and policy revision. The canonical hash covers every field. Reusing a tenant policy revision with different contents must be rejected by the policy registry before production learning use.
5. **Enforce at every use boundary.** Grant, dataset admission, and evaluation recheck tenant ownership, current approval and consent, source availability/integrity, policy digest, scope, and retention expiry measured from the source asset's registration timestamp. Missing policy, unsupported policy version, or expired source fails closed. Existing evaluations remain readable as historical records.
6. **Separate usage expiry from deletion.** Expiry blocks new learning use. It does not silently delete the original Evidence Bundle or CAS object, which may be retained under a separate operational or legal policy. Any future deletion workflow must support legal hold, dry-run inventory, tenant-scoped authorization, retryable tombstones, and independent completion evidence.
7. **Do not materialize or train until transformations are real.** A profile digest is a reference, not proof of execution. Before dataset payload creation, the platform must run a deterministic, versioned redaction/DP pipeline, record its executable and configuration digests plus per-source transformation receipts, and verify outputs. No model promotion is permitted until runner and metric attestations, non-compensatory thresholds, revocation exclusion, and rollback/forgetting are proven.

## Compatibility and rollout

- Keep v1 grant/read/revoke semantics available for existing clients and histories. New v1 grants may be retained for legacy workflow compatibility, but they are not eligible for new dataset admissions or evaluation after the v2 policy gate ships.
- Introduce v2 contract and API routes additively. Do not mutate SQLite/PostgreSQL v1 rows; add version-aware verification and persistence.
- New v2 grants and v2 dataset manifests bind to separate v2 endpoints. A tenant's scoped `learning:consent` and `learning:dataset:admit` capabilities are enforced on both versions; v1 dataset writes are no longer registered.
- Existing v1 dataset revisions and evaluation receipts remain readable and restorable. They cannot be promoted into a future learning payload without an explicit new v2 consent and a new policy-bound dataset revision.
- Require a backfill/report command that lists tenant-scoped legacy grants and their use eligibility. The command must be read-only; tenant controllers decide whether to issue new consent.
- Gate rollout on migration tests for mixed v1/v2 storage, v1 replay and revoke, v2 hash/chain verification, cross-tenant denial, policy revision immutability, expiry, restored histories, and fail-closed missing transformation receipts.

## Consequences

This adds a versioned contract and rollout path rather than changing the meaning of stored v1 records. It intentionally does not make old consent sufficient for new learning. Tenants must provide their actual policy values and legal references. Redaction, DP, deletion, signed runner attestation, and model activation remain separate implementation gates; policy metadata alone must never be described as a completed privacy control.

## Rejected alternatives

- **Add required fields to v1.** Rejected because it invalidates immutable events and breaks stored clients.
- **Trust policy fields supplied on each grant request.** Rejected because request-controlled settings are not an authoritative tenant policy registry and can be altered between uses.
- **Use only a mutable policy registry pointer.** Rejected because later policy edits could silently change the meaning of an existing consent.
- **Treat expiry as automatic CAS deletion.** Rejected because learning-use retention and operational/legal evidence retention have different purposes and authorities.

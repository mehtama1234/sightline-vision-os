# Learning Consent and Evidence Admission

**Status:** Target contract; no learning dataset or training path is enabled
**Scope:** Sightline reviewed claims and future calibration/training datasets

## Product boundary

Meaning Review answers whether a human accepts a claim for its reviewed workflow. It does not grant permission to reuse the claim, source image, or surrounding capture for model training or calibration. Those permissions must be explicit, tenant-scoped, purpose-bound, and independently revocable.

The long-term path is:

1. A capture is ingested with its immutable digest, tenant ownership, provenance state, and Evidence Bundle lineage.
2. Deterministic grounding and independent hard gates pass. The claim remains draft until an authenticated reviewer approves it.
3. An authorized tenant data controller grants a separate consent for exactly one reviewed claim, evidence digest, allowed use (`training` or `calibration`), purpose, and policy revision.
4. Dataset admission checks tenant ownership, the full parent chain, the approved review receipt, active consent, source retention status, and the candidate's evaluation policy. Any missing or mismatched fact denies admission.
5. An immutable dataset revision records the admitted example digests, source receipts, policy, and evaluation manifest. Model changes remain disabled until a versioned evaluation passes every hard threshold.
6. A failed evaluation, withdrawn consent, or policy breach blocks future use and triggers the declared rollback/retraining procedure. Existing model versions retain their dataset and evaluation lineage.

## Consent event contract

`specs/contracts/learning-consent-event.schema.json` defines a grant or revocation event. Every event binds:

- One stable consent ID, tenant, Evidence Bundle digest, claim ID, and Meaning Review receipt digest.
- Exactly one use scope, a human-readable purpose, and an immutable policy revision.
- A stable actor principal, event sequence, previous event digest, and canonical event digest.

`packages/core/learning_consent.py` verifies canonical event digests, sequential indices, single-scope continuity, and grant/revocation order. A revoked history is valid but inactive; malformed history is rejected. A new grant requires a new consent ID so a stale receipt cannot silently reactivate.

The SQLite and PostgreSQL repositories now persist these events in a tenant-partitioned append-only table. Event replay is idempotent for the same tenant and event ID/content. The event digest chain is not a signature or an independent audit anchor. A future write API must derive the actor from a verified tenant-scoped credential with an explicit `learning:consent` capability; caller-supplied tenant and actor identifiers are not authoritative. Event tips must be exported to an independently controlled audit system before production use.

## Admission invariants

- A review receipt is necessary for a claim example but never substitutes for consent.
- Bundle, review, claim, and consent tenant IDs and digests must agree exactly.
- Only an approved review for a passing evidence chain can proceed; `revise`, `reject`, failed gates, ungrounded claims, or invalid provenance are denied.
- Training and calibration are separate scopes. Consent for one cannot authorize the other or an unspecified future purpose.
- Revocation prevents new dataset admissions immediately after the revocation is committed. Existing dataset versions retain an auditable source record; model rollback or retraining rules must be explicit because deleting a source record cannot prove that learned weights forgot it.
- Evaluation thresholds are non-compensatory. A strong aggregate score cannot override any failed safety, provenance, consent, privacy, or subgroup threshold.
- Dataset revisions and model evaluations are immutable and record parent revisions so a rollback points to a previously evaluated model and dataset state.

## Current implementation and remaining work

The event schema, history verifier, and append-only SQLite/PostgreSQL persistence are implemented and tested, including mutation, cross-tenant, replay, concurrent SQLite writers, and revoked-state cases. No consent API binds events to stored review lineage or an authenticated tenant data-controller session, and no training/calibration dataset or model update path consumes this contract. Consequently, the platform must continue to treat all review receipts as review-only evidence and must not reuse them for learning.

Close Gate 5 by adding authenticated tenant consent storage and revocation, API-level admission checks over actual stored run/review lineage, immutable dataset revision manifests, versioned evaluation runs with hard thresholds, and a tested rollback that proves invalid or revoked examples cannot enter an active model. Include the consent event chain in backup/restore evidence and tenant-isolation tests.

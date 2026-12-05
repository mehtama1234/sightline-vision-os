# Learning Consent and Evidence Admission

**Status:** Authenticated consent and immutable lineage-only dataset revision admission implemented; no training or calibration path is enabled
**Scope:** Sightline reviewed claims and future calibration/training datasets

## Product boundary

Meaning Review answers whether a human accepts a claim for its reviewed workflow. It does not grant permission to reuse the claim, source image, or surrounding capture for model training or calibration. Those permissions must be explicit, tenant-scoped, purpose-bound, and independently revocable.

The long-term path is:

1. A capture is ingested with its immutable digest, tenant ownership, provenance state, and Evidence Bundle lineage.
2. Deterministic grounding and independent hard gates pass. The claim remains draft until an authenticated reviewer approves it.
3. An authorized tenant data controller grants a separate consent for exactly one reviewed claim, evidence digest, allowed use (`training` or `calibration`), purpose, and policy revision.
4. Dataset admission checks tenant ownership, the full parent chain, the approved review receipt, active consent, source retention status, and the candidate's evaluation policy. Any missing or mismatched fact denies admission.
5. An immutable dataset revision records a source receipt, policy, scope, tenant, actor, and parent digest. The current endpoint records `example_count: 1` as an admission lineage marker; it does not materialize a training example or dataset payload. Model changes remain disabled until versioned evaluation passes every hard threshold.
6. A failed evaluation, withdrawn consent, or policy breach blocks future use and triggers the declared rollback/retraining procedure. Existing model versions retain their dataset and evaluation lineage.

## Consent event contract

`specs/contracts/learning-consent-event.schema.json` defines a grant or revocation event. Every event binds:

- One stable consent ID, tenant, Evidence Bundle digest, claim ID, and Meaning Review receipt digest.
- Exactly one use scope, a human-readable purpose, and an immutable policy revision.
- A stable actor principal, event sequence, previous event digest, and canonical event digest.

`packages/core/learning_consent.py` verifies canonical event digests, sequential indices, single-scope continuity, and grant/revocation order. A revoked history is valid but inactive; malformed history is rejected. A new grant requires a new consent ID so a stale receipt cannot silently reactivate.

The SQLite and PostgreSQL repositories persist these events in a tenant-partitioned append-only table. `POST /v1/learning/consents` requires a server-configured tenant principal with the `learning:consent` capability, derives actor and tenant IDs from the verified principal, and checks the tenant-owned Verify run, every bundle digest in its parent chain, the grounded claim, and the latest approved Meaning Review receipt before granting consent. `GET /v1/learning/consents/{consent_id}` returns the verified tenant-scoped chain; `POST /v1/learning/consents/{consent_id}/revoke` appends an immediate revocation. Both writes accept idempotency keys. Caller-supplied actor and tenant headers are ignored. The event digest chain is not a signature or an independent audit anchor. Event tips must be exported to an independently controlled audit system before production use.

## Admission invariants

- A review receipt is necessary for a claim example but never substitutes for consent.
- Bundle, review, claim, and consent tenant IDs and digests must agree exactly.
- Only an approved review for a passing evidence chain can proceed; `revise`, `reject`, failed gates, ungrounded claims, or invalid provenance are denied.
- Training and calibration are separate scopes. Consent for one cannot authorize the other or an unspecified future purpose.
- Revocation prevents new dataset admissions immediately after the revocation is committed. Existing dataset versions retain an auditable source record; model rollback or retraining rules must be explicit because deleting a source record cannot prove that learned weights forgot it.
- Evaluation thresholds are non-compensatory. A strong aggregate score cannot override any failed safety, provenance, consent, privacy, or subgroup threshold.
- Dataset revisions and model evaluations are immutable and record parent revisions so a rollback points to a previously evaluated model and dataset state.

## Versioned policy evolution

`specs/ADRs/ADR-006-versioned-learning-data-handling-policy.md` defines the compatibility path for the remaining privacy gate. The additive contract foundation is now present: `specs/contracts/learning-consent-event-v2.schema.json`, `specs/contracts/learning-data-handling-policy.schema.json`, and the version-dispatching consent history verifier accept and hash-chain complete v1 or v2 records while rejecting mixed-version histories and policy binding mismatches. Existing v1 consent histories remain immutable and readable, while new learning use must move through a v2 consent that embeds a canonical tenant-controller policy snapshot. V1 authorization will not be silently reinterpreted as permission to create policy-bound learning payloads. Expiry will block future learning use; source deletion remains a separate tenant-authorized retention workflow. A policy digest does not prove that redaction or differential privacy ran, so payload materialization and model activation stay disabled until transformation and runner evidence exists.

The authenticated `/v2/learning/consents` endpoint now constructs policy tenant/controller identity from the verified principal and records a canonical v2 event. V2 grants require the policy to include the source media category and grounded claim. `/v2/learning/datasets/{dataset_id}/revisions` requires active v2 consent and writes a v2 manifest containing the policy digest; legacy v1 grants remain readable and revocable but cannot create new revisions or authorize evaluations. Existing v1 dataset histories remain readable and immutable; a new policy-bound dataset uses a new dataset ID and v2 revision chain. V2 consent read and revoke routes are available under `/v2`, and the v1 routes continue to handle legacy histories.

The current policy fixes `retention_anchor` to the tenant asset's `registered_at` time. Consent grant, dataset admission, and evaluation fail closed when that registration time is invalid or the declared interval has elapsed. This blocks future learning use only; source bytes and evidence records are retained. The controller's legal-basis reference is opaque platform metadata, and the redaction/DP profile digests are not proof that either transformation ran. A durable tenant policy-revision registry now binds each tenant and revision to one immutable, digest-verified snapshot; same-content retries are idempotent and conflicting reuse is rejected. Expiry scheduling, deletion workflow, legal hold, and transformation execution receipts remain open. See [the v2 Gate 5 evidence](evidence/gate5-policy-bound-v2-admission-current-source-2026-12-05.json).

## Current implementation and remaining work

The event schema, history verifier, append-only SQLite/PostgreSQL persistence, and authenticated tenant consent/revocation API bind grants to stored run, bundle, claim, and approved review lineage. Dataset revision admission now has a versioned manifest schema, canonical digest and parent-chain checks, and tenant-scoped append-only SQLite/PostgreSQL tables. The API requires active consent and rechecks the current review receipt before adding a revision; deterministic idempotency, tenant isolation, reads, and revoked-consent denial have end-to-end coverage. The source record is lineage-only: no example payload is exported or transformed, and no training/calibration, evaluation, or model update path consumes it. Model changes therefore remain disabled.

`specs/contracts/learning-evaluation-result.schema.json` defines an immutable evaluation receipt bound to the dataset revision, candidate and baseline model digests, suite revision, runner image, and exactly one result per platform invariant. `packages/core/learning_evaluation.py` verifies schema, exact gate coverage, canonical result digest, and non-compensatory decision consistency; any non-`PASS` gate forces a `FAIL` decision. This verifier checks receipt integrity only: metric digests do not prove metric correctness, and the receipt is neither signed nor independently anchored. It is not wired to dataset admission or model activation, and cannot authorize promotion.

Before an evaluation runner consumes a dataset, `verify_learning_dataset_evaluation_eligibility` checks the complete manifest chain, tenant binding, active and intact consent for every admitted source, exact consent/source/scope/policy lineage, and a caller-supplied current approved review receipt digest. A revoked consent, missing consent history, tenant mismatch, or changed review receipt denies eligibility. The caller must fetch and authenticate current consent and review state; the helper itself does not load state, and no evaluation runner currently calls it. Thus this closes a reusable verification gap but does not yet prove that invalid or revoked sources are excluded from a live model update.

`POST /v1/learning/evaluations` now provides an authenticated ingestion boundary for evaluation receipts. It requires `learning:evaluation:record`, binds tenant and actor from the verified principal, confirms the referenced dataset revision exists, resolves consent chains and current approved reviews for every source in the dataset, and rejects receipt submission when eligibility fails. `GET /v1/learning/evaluations/{evaluation_id}` requires `learning:evaluation:read` and returns only the tenant's immutable record. SQLite and PostgreSQL repository implementations enforce canonical receipt verification, deterministic replay, tenant isolation, and append-only persistence. This stores claims from the authorized runner; it does not independently attest the runner image or verify metric computation. No model activation route consumes these records.

Consent grant, dataset admission, and evaluation re-resolve the Verify bundle's source asset within the authenticated tenant and verify the CAS bytes against their content digest. Missing bytes or an integrity error deny the learning action. This proves source availability and integrity at the time of the action, not a retention duration, expiry schedule, deletion policy, or legal basis.

Consent, dataset, and evaluation lineage now survive both the SQLite/CAS restore integration and a disposable PostgreSQL/S3-compatible recovery drill. The signed backup manifest anchors the consent tip, dataset revision tip, and evaluation receipt digest alongside the Evidence Bundle. These are local rehearsals using stopped writers and an ephemeral signing key; managed-provider atomic snapshots, independent key custody, retention, and measured RTO/RPO remain open. Install the lockfile-backed `recovery` extra to run `scripts/fleet-postgres-s3-recovery-drill.py`.

Next, define lawful privacy, redaction, retention, and differential-privacy controls before materializing examples; authenticate and independently attest the evaluation runner; bind signed results to immutable datasets and models; then prove invalid or revoked examples cannot enter an active model and implement tested rollback/forgetting. Evaluation receipt backup/restore anchoring, external audit anchoring, and production key/identity operations remain open.

See [immutable policy revision registry evidence](evidence/gate5-immutable-policy-revision-registry-2026-12-05.json) for implementation and verification.

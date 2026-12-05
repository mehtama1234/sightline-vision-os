# ADR-005: Unified Fleet Contracts and Local Bridge

- **Status:** Accepted for the deterministic local integration; production controls remain open.
- **Date:** 2026-12-04
- **Owners:** Sightline, Lumen, Signal Desk UI

## Context

Sightline owns capture, grounded claims, and local action safety. Lumen owns scene reconstruction, contact physics, relighting, and digital-twin comparison. Sharing implementation packages or a mutable database would couple their release and failure domains. The cross-service boundary needs to preserve canonical evidence identity and hard gates.

## Decisions

1. Keep Sightline and Lumen as independently deployable APIs and workers. Compose them through HTTP only.
2. Preserve Evidence Bundle v1.0.0 canonical JSON hashing (sorted keys, compact separators, UTF-8; omit `bundle_sha256` from the hashed object). The receiver recomputes the digest before processing.
3. Keep `canonical-evidence-bundle.schema.json` byte-identical in both repositories. It defines the 12 shared envelope fields and requires a valid producer trace: Sightline's `cvpr_trace` or Lumen's `siggraph_trace`. Keep each `evidence-bundle.schema.json` as its local product-detail schema; do not use those local variants to validate the peer's output.
4. Accept the two producer trace extensions (`cvpr_trace` and `siggraph_trace`) while requiring their respective provenance fields. Do not normalize one research source into the other.
5. Current local flow is `Sightline Spatial → Lumen Surface → Contact → Shader → Motion → Twin → Sightline Reflex → Shield → Verify`. Each downstream bundle includes `parent_bundle_sha256`; Twin additionally identifies the Sightline source digest. Each service evaluates its own gates, upstream Lumen failure triggers Reflex `SAFE_HOLD`, Shield runs before claim grounding, and the chain reports the most restrictive outcome.
6. Reflex remains local to Sightline. A passing graphics result cannot waive a Reflex safety hold. Generated claims remain drafts and `claims_allowed: false`.
7. Sightline consumes relevant Signal Desk components from its public `./vision` export at an immutable source commit. Lumen consumes the public `Button`, shared core/vision CSS, and applicable types. Do not force a Sightline evidence widget into Lumen's OpenUSD/physics workflows when the semantics do not match.
8. The local Compose profile uses mock workers, Postgres 16 with pgvector, separate local CAS volumes by default, and one gateway. Both APIs can select optional S3/R2 CAS adapters; external object storage and telemetry remain deployment adapters, not prerequisites for deterministic local verification.
9. The Sightline→Lumen interop route requires a bearer service secret and fails closed if none is configured. Compose uses a clearly labeled local-only default; deployed environments must inject rotated secrets and TLS through their secret manager.
10. Standalone and fleet Verify outputs remain `draft_awaiting_meaning_review` with every automated claim's `claims_allowed` set to false. Meaning Review v1 requires a configured bearer token mapped to a server-side reviewer ID, an idempotency key, rationale, and exact Evidence Bundle digest. Approval is allowed only for a grounded claim whose C2PA status, bundle digest, and every stored ancestor gate pass. It creates a separate hash-pinned receipt and never mutates the source bundle. Multi-user federation, signed/non-repudiable receipts, and external audit retention remain deployment work.

## Consequences and remaining work

The local bridge makes a full-chain handoff, review, and retry testable without GPUs or hosted services. Service authentication, Postgres-backed Lumen bundle retrieval, atomic idempotent response storage, independent `fleet-spatial-v1` checks, and configured-reviewer receipts are implemented. All five Lumen hard gates have worker-level fault coverage, and isolated Compose integrations verify a Contact fault crossing the actual HTTP boundary into Reflex `SAFE_HOLD`. The bridge is still not ready for exposure beyond the trusted Compose network: secret rotation/TLS, per-user reviewer federation, signed audit retention/compaction, camera-calibration provenance and pixel-grid transform adoption, and operational rate limits remain open. No `./graphics` Signal Desk primitives are added until the design-canvas process approves a concrete gap.

## Verification

- Lumen unit/integration tests validate canonical digest acceptance, tamper rejection, product order, and every parent edge.
- Sightline Compose E2E posts one Spatial capture into the full nine-bundle chain, checks persisted run records, and injects Reflex and Shield failures. An isolated Compose run additionally injects a Lumen Contact worker fault and verifies the resulting Sightline `SAFE_HOLD`.
- Both consumer apps are checked at desktop/mobile viewports and light/dark themes through the unified gateway.

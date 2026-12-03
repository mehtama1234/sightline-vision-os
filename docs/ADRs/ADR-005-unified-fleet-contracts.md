# ADR-005: Unified Fleet Contracts and Local Bridge

- **Status:** Accepted for the deterministic local integration; production controls remain open.
- **Date:** 2026-12-03
- **Owners:** Sightline, Lumen, Signal Desk UI

## Context

Sightline owns capture, grounded claims, and local action safety. Lumen owns scene reconstruction, contact physics, relighting, and digital-twin comparison. Sharing implementation packages or a mutable database would couple their release and failure domains. The cross-service boundary needs to preserve canonical evidence identity and hard gates.

## Decisions

1. Keep Sightline and Lumen as independently deployable APIs and workers. Compose them through HTTP only.
2. Preserve Evidence Bundle v1.0.0 canonical JSON hashing (sorted keys, compact separators, UTF-8; omit `bundle_sha256` from the hashed object). The receiver recomputes the digest before processing.
3. Accept the two producer trace extensions (`cvpr_trace` and `siggraph_trace`) while requiring their respective provenance fields. Do not normalize one research source into the other.
4. Current local flow is `Sightline Spatial → Lumen Surface → Contact → Shader → Twin → Sightline Reflex`. Each downstream bundle includes `parent_bundle_sha256`; Twin additionally identifies the Sightline source digest. Each service evaluates its own gates, and the chain reports the most restrictive outcome.
5. Reflex remains local to Sightline. A passing graphics result cannot waive a Reflex safety hold. Generated claims remain drafts and `claims_allowed: false`.
6. Both web apps consume Signal Desk UI from its public `./vision` export at an immutable source commit. No duplicated component implementation is maintained in the product repos.
7. The local Compose profile uses mock workers, Postgres 16 with pgvector, local CAS, and one gateway. GPU workers, object storage, and telemetry are deployment adapters, not prerequisites for deterministic local verification.

## Consequences and remaining work

The local bridge makes a nominal full-chain handoff testable without GPUs or hosted services. The current bridge is not ready for exposure beyond the trusted Compose network: service authentication, durable Lumen-side evidence storage, retry/idempotency handling, comprehensive gate-failure cases, and operational rate limits are not yet implemented. No `./graphics` Signal Desk primitives are added until the design-canvas process approves a concrete gap.

## Verification

- Lumen unit/integration tests validate canonical digest acceptance, tamper rejection, product order, and every parent edge.
- Sightline Compose E2E posts one Spatial capture into the full chain and asserts the final six-bundle lineage.
- Both consumer apps are checked at desktop/mobile viewports and light/dark themes through the unified gateway.

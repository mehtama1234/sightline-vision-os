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
4. Current local flow is `Sightline Spatial → Lumen Surface → Contact → Shader → Motion → Twin → Sightline Reflex → Shield → Verify`. Each downstream bundle includes `parent_bundle_sha256`; Twin additionally identifies the Sightline source digest. Each service evaluates its own gates, upstream Lumen failure triggers Reflex `SAFE_HOLD`, Shield runs before claim grounding, and the chain reports the most restrictive outcome.
5. Reflex remains local to Sightline. A passing graphics result cannot waive a Reflex safety hold. Generated claims remain drafts and `claims_allowed: false`.
6. Both web apps consume Signal Desk UI from its public `./vision` export at an immutable source commit. No duplicated component implementation is maintained in the product repos.
7. The local Compose profile uses mock workers, Postgres 16 with pgvector, local CAS, and one gateway. GPU workers, object storage, and telemetry are deployment adapters, not prerequisites for deterministic local verification.
8. The Sightline→Lumen interop route requires a bearer service secret and fails closed if none is configured. Compose uses a clearly labeled local-only default; deployed environments must inject rotated secrets and TLS through their secret manager.
9. Automated Verify output in the fleet chain is always persisted as `draft_awaiting_meaning_review` with every claim's `claims_allowed` set to false. Cryptographic and model gates establish evidence quality, not human meaning approval; no promotion path exists until a separately authenticated review workflow is implemented.

## Consequences and remaining work

The local bridge makes a full-chain handoff and retry testable without GPUs or hosted services. Service authentication, Postgres-backed Lumen bundle retrieval, and atomic idempotent response storage are implemented. The current bridge is still not ready for exposure beyond the trusted Compose network: secret rotation/TLS, retention/compaction, coordinate contract enforcement, comprehensive failure injection for every graphics gate, and operational rate limits remain open. No `./graphics` Signal Desk primitives are added until the design-canvas process approves a concrete gap.

## Verification

- Lumen unit/integration tests validate canonical digest acceptance, tamper rejection, product order, and every parent edge.
- Sightline Compose E2E posts one Spatial capture into the full nine-bundle chain, checks persisted run records, and injects Reflex and Shield failures.
- Both consumer apps are checked at desktop/mobile viewports and light/dark themes through the unified gateway.

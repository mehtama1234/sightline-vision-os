# Unified Visual & Graphics OS Threat Model

**Status:** Architecture baseline for the active platform goal  
**Scope:** Sightline, Lumen, Signal Desk UI, cross-service Evidence Bundle exchange  
**Trust posture:** Fail closed; generated content is untrusted until evidence and review gates pass

## Assets and security objectives

| Asset | Objective |
|---|---|
| Source captures, sensor streams, scene files | Preserve byte identity, provenance, access policy, and retention intent |
| Coordinate frames, units, calibration, and transforms | Prevent a plausible-looking but spatially unsafe interpretation |
| Evidence Bundles and parent links | Detect modification, replay, substitution, truncation, and lineage forks |
| Claims, actions, and review decisions | Bind each result to support; prevent drafts from becoming trusted labels or commands |
| CAS objects, metadata, and model jobs | Isolate tenants, prevent unauthorized reads/writes, and avoid budget exhaustion |
| Reflex loop and actuator boundary | Keep local timing and safety authority independent of cloud availability |

## Trust boundaries

1. **Ingest boundary:** uploads, cameras, third-party annotations, and scene packages are attacker-controlled until size/type checks, content hashing, malware/payload inspection, and provenance checks complete.
2. **Service boundary:** Sightline and Lumen are independent principals. Verify bearer credentials, schema/version, canonical digest, input identity, and expected parent digest at each handoff. Network location alone does not establish trust.
3. **Worker boundary:** GPU workers receive scoped immutable job inputs and write only content-addressed outputs for that job. Workers do not hold Reflex actuator credentials.
4. **Review boundary:** models, pipeline gates, and C2PA metadata do not confer human meaning approval. Until Meaning Review, status remains `draft_awaiting_meaning_review` and `claims_allowed` stays false.
5. **Action boundary:** the on-device Reflex interlock owns final motion authority. A remote PASS, timeout, missing telemetry, invalid transform, or stale state cannot bypass its local SAFE_HOLD behavior.
6. **Presentation boundary:** browser components display evidence but never decide its cryptographic validity or gate outcome. UI state is not a source of authorization.

## Threats and controls

| Threat | Required control | Current state |
|---|---|---|
| Prompt injection hidden in pixels, text, metadata, or scene files | Treat all content as data; isolate parsers; Shield scans; no model-generated instruction can grant authority | Shield pipeline exists; broad multimodal corpus and parser-isolation tests remain open |
| Evidence mutation or a substituted parent | Recompute canonical SHA-256 on receive; bind every child to the exact parent digest; reject missing, mismatched, or cyclic lineage | Local Spatial→Lumen→Reflex→Shield→Verify path checks digest and parent chain; add fork/replay/idempotency tests |
| Unauthorized service caller | Per-service credential, constant-time comparison, secret rotation, TLS/mTLS in deployed environments, least privilege | Lumen bridge now fails closed without `LUMEN_INTEROP_TOKEN`; local Compose shares a development secret; rotation/TLS deployment remain open |
| Coordinate, axis, scale, or time-base confusion | Require declared frame IDs, axis/up convention, unit, calibration transform, and timestamp clock; block action when missing or stale | Source bbox is normalized; a fleet-wide typed transform/time contract and API enforcement remain open |
| Unsafe geometry/physics hidden by a good average score | Independent non-compensatory gates; aggregate to the most restrictive status; preserve per-gate evidence | Product gates exist; full chained threshold/fault-injection tests remain open |
| Replay, duplicate dispatch, or concurrent retry | Deterministic idempotency key tied to the canonical source digest and request parameters; durable request/result record; uniqueness constraint | Lumen stores the idempotent response and five Evidence Bundles transactionally in Postgres; retention limits and broader replay/fault tests remain open |
| Poisoned feedback or unreviewed labels | Keep draft status and claims disabled; require named reviewer, decision timestamp, and source evidence before promotion | Draft defaults exist; signed review workflow and promotion ledger remain open |
| Tenant data leakage or CAS enumeration | Tenant-scoped object authorization, opaque IDs, scoped presigned URLs, encryption, retention/deletion policy | Local CAS is content-addressed; multi-tenant authorization and production object-store policy remain open |
| GPU cost exhaustion or worker abuse | Admission control, tenant budgets, concurrency caps, cancellation, queue quotas, and immutable job manifests | Cost-governor architecture is documented; runtime enforcement remains open |
| Remote outage or latency threatens robot safety | Keep the 50 Hz Reflex interlock local; remote work is advisory and bounded by deadlines | Reflex mock/local control exists; device deployment and disconnect/failsafe qualification remain open |

## Security invariants

- A cryptographic digest proves byte integrity, not truth, origin, safety, or human approval.
- A bundle cannot elevate `claims_allowed`, lower a gate status, or rewrite a parent's facts.
- Every network call has a caller identity, bounded timeout, and auditable run/correlation ID.
- Secrets never enter Evidence Bundles, metrics, browser logs, or model prompts.
- Safety and access decisions are made server-side or at the local action boundary, never by UI affordances.
- A failure to parse, verify, authorize, resolve a parent, or meet a deadline is explicit and fail-closed.

## Release gates

Before the bridge is exposed outside the trusted local Compose profile: require secret injection (not a committed fallback), TLS, rate limits, secret rotation, replay/idempotency persistence, invalid-parent and concurrent-retry tests, and audit logging. Before hardware actuation: separately qualify the local interlock, stale-state behavior, coordinate transforms, watchdog, and physical SAFE_HOLD under network loss. A successful mock chain does not certify either deployment boundary.

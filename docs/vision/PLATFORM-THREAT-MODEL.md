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
4. **Review boundary:** models, pipeline gates, and C2PA metadata do not confer human meaning approval. Until Meaning Review, status remains `draft_awaiting_meaning_review` and `claims_allowed` stays false. Approval is a separate authenticated receipt and never rewrites the source bundle.
5. **Action boundary:** the on-device Reflex interlock owns final motion authority. A remote PASS, timeout, missing telemetry, invalid transform, or stale state cannot bypass its local SAFE_HOLD behavior.
6. **Presentation boundary:** browser components display evidence but never decide its cryptographic validity or gate outcome. UI state is not a source of authorization.

## Threats and controls

| Threat | Required control | Current state |
|---|---|---|
| Prompt injection hidden in pixels, text, metadata, or scene files | Treat all content as data; isolate parsers; Shield scans; no model-generated instruction can grant authority | Shield pipeline exists; Spatial rejects image dimensions above 40 megapixels before pixel decode; API asset upload caps file bytes at 128 MiB and bounds declared or streaming request bodies at 130 MiB before multipart parsing. The Compose gateway has a matching request-body cap. Broad multimodal corpus, parser sandboxing, and format-fuzzing tests remain open |
| Evidence mutation or a substituted parent | Recompute canonical SHA-256 on receive and retrieval; bind every child to the exact parent digest; reject missing, mismatched, cyclic, or overlong lineage | Local Spatial→Lumen→Reflex→Shield→Verify path checks digest and parent chain. `GET /v1/runs/{run_id}` now recomputes each stored bundle digest and follows up to 32 exact parent links, failing closed on corruption, missing ancestors, or cycles. S3-compatible CAS writes use conditional create and verify a concurrent winner; provider support, object-lock retention, lineage-fork/replay tests, and live recovery remain open |
| Unauthorized service caller | Per-service identity and scoped authorization on every externally exposed route, constant-time credential validation, overlapping-key rotation, TLS/mTLS in deployed environments, least privilege | Lumen chain execution, evidence reads, and asset-byte reads can use distinct active and previous credentials, with opt-in strict startup validation. Sightline's `SIGHTLINE_ENFORCE_ROUTE_AUTH=true` supports server-configured principals with tenant bindings and route capabilities, and resolves the identity before private HTTP/WS handlers; a coarse single-token compatibility mode remains. Existing endpoint-specific credentials still apply. Meaning Review receipts record the identity bound to their credential. Route-scoped principal enforcement is opt-in in development/test; the production runtime profile enables it by default and requires tenant-bound service principals. This is not human federation. Tenant scope covers Sightline asset, run, review, evidence-bundle, and flywheel-link metadata; product input routes verify owned assets and bytes. CAS object keys include tenant-derived namespaces, but shared credentials can still address all namespaces and deployed object-store authorization remains open. Managed secret rotation/audit, deployed TLS/mTLS, and browser session integration remain open |
| Coordinate, axis, scale, or time-base confusion | Require declared frame IDs, axis/up convention, unit, calibration transform, and timestamp clock; block action when missing or stale | Source bbox is normalized; a fleet-wide typed transform/time contract and API enforcement remain open |
| Unsafe geometry/physics hidden by a good average score | Independent non-compensatory gates; aggregate to the most restrictive status; preserve per-gate evidence | Product gates exist; full chained threshold/fault-injection tests remain open |
| Replay, duplicate dispatch, or concurrent retry | Deterministic idempotency key tied to the canonical source digest and request parameters; durable request/result record; uniqueness constraint | Lumen stores the idempotent response and five Evidence Bundles transactionally in Postgres; retention limits and broader replay/fault tests remain open |
| Poisoned feedback or unreviewed labels | Keep draft status and claims disabled; bind each decision to an authenticated reviewer, exact source digest, rationale, and timestamp | Draft defaults exist; Meaning Review appends an idempotent, hash-pinned receipt and checks the complete parent lineage before approval. Strict mode binds each reviewer token (including staged overlap tokens) to a configured reviewer ID. Federated identity-provider login, signed/non-repudiable receipts, and external audit-log retention remain open |
| Tenant data leakage or CAS enumeration | Authenticate first; bind SQL metadata, lineage, idempotency, CAS access, and audit records to the verified tenant; use scoped object policies, encryption, retention/deletion policy, and uniform cross-tenant not-found behavior | Asset metadata is keyed by tenant plus digest; run, review, evidence-bundle, and flywheel-link metadata carry verified tenant scope. Scoped principals must upload bytes instead of using metadata-only registration, and every asset-digest product input checks tenant ownership and reads digest-verified CAS bytes before execution. Local and S3-compatible CAS object keys use tenant-derived namespaces; default-only fallback preserves legacy local objects. SQLite/API and disposable Postgres 16 tests cover legacy migration, tenant isolation, and not-found behavior. Global run/bundle/idempotency uniqueness can still cause cross-tenant denial of service on collisions; namespace policies, per-tenant credentials, and deployed object-store authorization are unproven. Digest verification protects integrity but not confidentiality |
| GPU cost exhaustion or worker abuse | Admission control, tenant budgets, concurrency caps, cancellation, queue quotas, and immutable job manifests | Cost-governor architecture is documented; runtime enforcement remains open |
| Remote outage or latency threatens robot safety | Keep the 50 Hz Reflex interlock local; remote work is advisory and bounded by deadlines | Reflex now has a dedicated Local CPU worker/orchestrator separate from the configured service worker, including GPU mode; its world-simulation fixture remains deterministic mock logic, and device deployment plus disconnect/failsafe qualification remain open |

## Target security invariants

These are required platform properties, not a statement that every one is already enforced. Sightline now has opt-in development/test route-scoped service principals and a production startup profile that defaults route auth on and requires tenant-bound mappings. The server carries the resolved tenant binding in ASGI request state; asset registration and calibration asset reads consume that binding. The default local Compose profile leaves the perimeter disabled for compatibility and maps local data to `sightline-local-default`. Tenant-scoped metadata is implemented for assets, runs, reviews, bundles, and flywheel links; asset-consuming routes verify ownership and CAS presence. CAS key namespaces and scoped reads are implemented in source, while namespace policy and deployed object-store authorization remain incomplete. The local Compose APIs are not a production multi-tenant security boundary.

- A cryptographic digest proves byte integrity, not truth, origin, safety, or human approval.
- A bundle cannot elevate `claims_allowed`, lower a gate status, or rewrite a parent's facts.
- Meaning Review never mutates the source Evidence Bundle; an approval receipt is bound to one claim and one parent digest, and a later decision appends another receipt.
- Every network call must have a verified caller identity, bounded timeout, and auditable run/correlation ID. Route-wide verification is default-on only when Sightline runs with `SIGHTLINE_RUNTIME_ENVIRONMENT=production`; Lumen and human browser sessions remain incomplete.
- Secrets never enter Evidence Bundles, metrics, browser logs, or model prompts.
- Safety and access decisions are made server-side or at the local action boundary, never by UI affordances.
- A failure to parse, verify, authorize, resolve a parent, or meet a deadline is explicit and fail-closed.
- Until route-wide identity and tenant-scoped authorization exist, the demo APIs are not a production multi-tenant boundary; a valid content digest is never authorization to retrieve an object.

## Release gates

Before either API is exposed outside the trusted local Compose profile: require secret injection (not a committed fallback), route-wide authentication and authorization, tenant context bound from verified identities, TLS, rate limits, secret rotation, replay/idempotency persistence, invalid-parent and concurrent-retry tests, and audit logging. Prove tenant isolation for metadata, CAS, lineage, caches/idempotency, logs, and backups; global-digest existence checks must not reveal another tenant's records. Before multi-user production Meaning Review: replace the single configured reviewer identity with per-user federation and durable, tamper-evident audit retention. Before hardware actuation: separately qualify the local interlock, stale-state behavior, coordinate transforms, watchdog, and physical SAFE_HOLD under network loss. A successful mock chain does not certify either deployment boundary.

## Target identity and authorization map

This map turns the route inventory into an implementation contract. It is a proposed target, not current behavior.

| Boundary | Principal and authority | Enforcement rule |
|---|---|---|
| Health and public research metadata | Anonymous | Keep responses limited to liveness/version or non-customer research metadata. Do not include tenant, asset, run, queue, or provider state. |
| Sightline capture, assets, runs, product APIs, and Flywheel | Authenticated operator with verified tenant and route scopes | Resolve tenant from the verified identity only; scope database, CAS, lineage, cache, idempotency, and audit queries by that tenant. Ignore or reject caller-supplied tenant IDs. |
| Meaning Review | Authenticated reviewer principal plus reviewer capability | Derive reviewer ID and roles from the verified identity, bind decision to the exact claim and parent digest, and append an immutable receipt. An operator or model principal cannot approve meaning by setting fields. |
| Sightline↔Lumen handoff | Distinct service principals; signed tenant delegation where tenant-owned data is involved | Authenticate both service identity and delegated tenant/scope. Enforce schema, digest, parent lineage, deadline, and bounded payload at each hop. Network location and a shared fleet token are insufficient. |
| GPU queue and worker execution | Separate submitter, worker, and job-scoped credentials | Resolve tenant budgets from authenticated server state; workers claim only eligible jobs and receive immutable, bounded inputs. Worker credentials never grant product-user or Reflex authority. |
| WebSocket streams | Authenticated session/service identity before protected payload processing | Authenticate at the handshake or through an explicit first-message challenge before accepting application data. Never put bearer credentials in URL query strings or logs. |

Return `401` for missing/invalid identity, `403` for an authenticated principal lacking a capability, and a uniform `404` for cross-tenant object/run identifiers to avoid an existence oracle. Health and research routes are the only anonymous API classes; all other access must be declared in a route capability registry so new routes fail closed by default. The local demo profile may opt into mock identities for development, but production strict mode must require verified issuer/audience or equivalent service credentials, TLS/mTLS, explicit principal mapping, and non-demo secrets at startup.

The release evidence for this map must include route-by-route coverage, forged-tenant rejection, cross-tenant metadata/CAS/lineage checks, wrong-scope denial, rotation overlap and revocation, WebSocket rejection before payload handling, and audit attribution. Contract tests must prove both API behavior and storage scoping; a successful bearer-token check on one interop route does not establish tenant isolation.

### Sightline API perimeter rollout

Sightline now has an opt-in development/test `SIGHTLINE_ENFORCE_ROUTE_AUTH=true` perimeter and a production profile (`SIGHTLINE_RUNTIME_ENVIRONMENT=production`) that enables it by default and requires tenant-bound `SIGHTLINE_API_SERVICE_PRINCIPALS`. It returns 401 for every other `/v1/` HTTP request without a valid bearer credential; the Reflex WebSocket handshake is closed before application payload handling. Only `GET /v1/health` and `GET /v1/research/trace/{product}` remain public. Existing endpoint-specific credentials continue to apply after the perimeter check. Keep the demo runtime in development mode for local compatibility; production startup fails until the principal map is provisioned.

For route-scoped service identities, configure `SIGHTLINE_API_SERVICE_PRINCIPALS` as a JSON array of objects with `principal_id`, `tenant_principal_id`, `capabilities`, and `tokens`. Every token must be unique, printable ASCII, and at least 32 characters; every principal must have a server-assigned tenant. The server resolves the bearer token, derives its route capability, and places the resulting verified principal in ASGI request state. Unknown routes and method/path combinations map to `api:unclassified`, which must be explicitly granted to pass. A single `SIGHTLINE_API_ACCESS_TOKEN` remains as a development/test compatibility option and is a coarse perimeter credential without per-capability enforcement; production requires the principal registry. Never take principal or tenant IDs from caller-supplied headers.

Route-scoped service identity and tenant-scoped asset metadata/CAS namespaces advance the trust boundary, but they do not close Gate 2 or authorize a multi-tenant deployment. Browser-session identity, deployed TLS/mTLS, managed rotation, per-tenant object-store policies, tenant-wide cross-service denial tests, and operational migration planning remain release requirements.

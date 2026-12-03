# Unified Visual & Graphics OS North Star

**Status:** Architecture direction and implementation plan  
**Scope:** `sightline-vision-os`, `lumen-graphics-os`, `signal-desk-ui`  
**Research pins:** CVPR upstream `8e5fe24f332993eb451b8d67eb8306c3c7e8bbe3`; SIGGRAPH upstream `da4445c86c0ed38207c59758b89bd2410ed05119`

## The thesis

Sightline and Lumen should operate as one reality engine with two complementary views of the world. Sightline observes and reasons about captured reality. Lumen turns a capture into editable, physically testable, relightable scene state. They share a stable evidence envelope, content addressing, hard safety gates, and the Signal Desk visual language. Each repository remains independently runnable in deterministic, zero-GPU mode; their composition adds a verified path from capture to simulation to action.

The product promise is not that a scene looks plausible. It is that every geometry, material, simulation, claim, and action can be traced to pinned inputs, measured against explicit limits, and rejected when a hard gate fails.

## One closed-loop reality engine

```mermaid
flowchart LR
  Capture[Physical capture] --> Spatial[Sightline Spatial\nreconstruction + calibration]
  Spatial -->|EvidenceBundle + scene refs| Surface[Lumen Surface\nwatertight OpenUSD/OpenPBR]
  Surface --> Contact[Lumen Contact\ncontact + energy gates]
  Surface --> Shader[Lumen Shader\nrelighting + flux/frame gates]
  Contact --> Twin[Lumen Twin\nsim-to-real comparison]
  Shader --> Twin
  Twin -->|verified scene + lineage| Reflex[Sightline Reflex\n50 Hz local safety loop]
  Reflex --> Verify[Sightline Verify\ncoordinate + swap evidence]
  Verify --> Shield[Sightline Shield\ninjection + tamper gate]
  Shield -->|approved evidence only| Capture
```

1. **Capture and calibrate.** Sightline Spatial ingests source bytes, hashes them before inference, reconstructs geometry, and records camera, scale, and reprojection evidence. Missing calibration remains an explicit blocked or calibration-required result.
2. **Build a simulation-ready scene.** Lumen Surface receives a content-addressed scene and provenance envelope. It produces or validates watertight geometry, material assignments, OpenUSD/OpenPBR references, and topology evidence. A coordinate or unit conversion is itself versioned and hashed.
3. **Stress the scene.** Lumen Contact tests collision, penetration, and energy bounds; Lumen Shader tests relighting, frame budget, and flux; Lumen Motion tests joint constraints and foot skate; Lumen Twin compares target display or sim-to-real evidence. Independent gates remain independent: a passing render cannot offset invalid contact.
4. **Check policies before action.** Sightline Reflex consumes the verified scene and task state. The 50 Hz local loop remains the final safety authority: System-1 over 20 ms, System-2 over 200 ms, low confidence, or a kinematic breach leads to `SAFE_HOLD`. Cloud GPU inference cannot sit in that critical path.
5. **Audit and close the loop.** Sightline Verify binds every claim to normalized coordinates and a passing image-swap counterfactual. Shield checks prompt-injection and tamper signals. Only an eligible result may return as a reviewed training/calibration example; raw or rejected data never silently becomes a trusted label.

### Evidence handoff contract

The cross-repo API is an envelope plus typed domain extensions, not a shared database schema. Preserve the current canonical JSON rule: sorted keys, compact separators, UTF-8, and `bundle_sha256` omitted from its own digest. At minimum each handoff carries schema version, producing product, run ID, 64-hex input and parameter hashes, model/worker identity, gate status, C2PA status, review status, claims permission, and parent bundle IDs. Domain payloads carry scene asset hashes, units, coordinate-frame identifiers, measured metrics, and source trace.

Each receiving service must validate the envelope, recompute its digest, verify referenced parent digests, reject unknown unsafe states, and independently run its own gates. `parent_bundle_sha256` is a causal edge in a Merkle-style lineage graph; a peer-supplied `claims_allowed` value never overrides local policy. Until Meaning Review, generated traces remain `draft_awaiting_meaning_review` with `claims_allowed: false`.

The first interop adapter should be an explicit HTTP client/server contract with a deterministic fixture. Do not couple the services through their internal Python packages or a shared mutable database. Persist immutable bundles and scene blobs through content-addressed storage; use Postgres for indexed metadata and lineage edges.

The trust boundaries, current controls, and concrete security gaps are listed in [PLATFORM-THREAT-MODEL.md](PLATFORM-THREAT-MODEL.md). The `fleet-spatial-v1` coordinate, unit, transform, calibration, and clock contract is enforced at Sightline Spatial and independently checked by Lumen interop; its exact schema digest and limits are in [COORDINATE-AND-UNIT-CONTRACT.md](COORDINATE-AND-UNIT-CONTRACT.md). Camera-calibration provenance and pixel-grid transform lineage remain open before action-grade certification.

### Current implementation slice

`POST /v1/flywheel/graphics-chain` in Sightline calls the bearer-authenticated `POST /v1/interop/sightline-graphics-chain` in Lumen. Lumen verifies the Spatial envelope and the shared `fleet-spatial-v1` schema before running Surface, Contact, Shader, Motion, and Twin; Sightline verifies returned digests and keeps Reflex local, then runs Shield before Verify. Sightline stores the chain in its Postgres-backed run store; Lumen atomically stores five bundles and replayable responses in prefixed Postgres tables and serves authenticated digest-addressed retrieval. Missing or expired spatial calibration blocks the graphics handoff; the legacy Spatial→Reflex chain propagates it to `SAFE_HOLD` and keeps Verify claims draft. Remaining follow-up includes camera-calibration provenance and pixel-grid transforms, production secret rotation/TLS, retention, and fault injection for every graphics gate.

## Product boundaries and responsibilities

| Concern | Owner | Contract with the fleet |
|---|---|---|
| Capture, calibration, grounded visual claims, prompt defense, local action safety | Sightline: Spatial, Studio, Verify, Reflex, Edge, Shield, Atlas | Canonical Evidence Bundle; strict coordinates, calibration, latency, drift, trust gates |
| Surface preparation, contact, relighting, motion, digital twin | Lumen: Surface, Contact, Shader, Motion, Twin | Same evidence envelope; OpenUSD/OpenPBR scene references; topology, physics, frame, and perceptual gates |
| Components, tokens, accessibility, theme and responsive behavior | Signal Desk UI | Published `./vision` and future `./graphics` entries; CSS layers and `--sd-*` tokens |
| Durable blobs and lineage lookup | Storage adapters in each service, backed by shared deployment services | SHA-256 CAS objects; Postgres 16 + pgvector metadata; no database as the evidence authority |

Do not merge the two product APIs or force a single deployment cadence. They share contracts and the demo composition, while each service keeps its own worker seam, health check, release, and scaling policy.

## Fleet UI direction

The production consumers are `apps/web` in Sightline and Lumen. Both should import public components and CSS from the upstream `@mehtama1234/signal-desk-ui/vision` package and delete duplicated local implementations only after route-level parity is demonstrated. App-specific data adapters, navigation, and inspectors may remain local. They must use shared token variables and declared cascade layers; no consumer should style kit internals or add hard-coded colors.

Map the current Sightline primitives to the upstream `SplatViewport`, `CoordEvidenceCanvas`, `ControlGraphStage`, `ReflexTelemetryHUD`, `SensorSpectrumViewer`, and `ProvenanceDrawer`. For Lumen, first reuse `ProvenanceDrawer`, `ControlGraphStage`, and `SplatViewport` where semantics match. Add these candidates to a separate `./graphics` package entry only after design-canvas agreement and evidence from both consumers:

- `ContactOscilloscope`: contact force, penetration, and energy traces with explicit safe/blocked states.
- `RelightScrubber`: progressive relighting passes, fixed input identity, and frame/flux gate readouts.
- `OpenUSDInspector`: hierarchy, units, coordinate frame, material binding, and provenance.
- `GeometryGatePanel`: manifoldness and scale/calibration evidence.

Each candidate needs its own design brief, board, example data, accessible interaction, entry-specific size budget, and consumer test. Avoid putting specialist 3D/physics code in the kit core entry.

## Production topology

### Local and CI

The one-command demo is a composition of `postgres:16` with pgvector, Sightline API in `mock` mode, Lumen API in `mock` mode, and a unified web studio. Add health checks, deterministic seed fixtures, named volumes, and explicit service URLs. A local S3-compatible service can be an optional profile for CAS parity; the default demo can use a mounted local CAS volume. Do not require model downloads, GPU drivers, cloud credentials, or paid API keys for the default profile.

### Cloud and GPU serving

Use a small Kubernetes/Helm or equivalent deployment for the durable control plane: separate Sightline and Lumen API deployments, Postgres 16 + pgvector, S3/R2-compatible immutable CAS, ingress, secrets, and OpenTelemetry collector/export. Keep CPU mock/local workers available as a degraded deterministic path.

Route heavyweight jobs to separate GPU worker pools, never the reflex loop:

- `SIGHTLINE_WORKER_MODE=gpu` selects Sightline capture/reconstruction, VLM, or batch adaptation workers.
- `LUMEN_WORKER_MODE=gpu` selects geometry, simulation, or relighting workers.
- Modal is a low-operations option for bursty isolated jobs; Ray is the option for sustained multi-stage GPU graphs, placement, and shared model residency. Keep a common job envelope and adapter interface so this is a deployment choice, not a product fork.
- Workers consume immutable job inputs, write outputs to CAS, and return bundle digests. API services remain stateless apart from indexed metadata and queues.

OpenTelemetry spans carry run ID, input digest, parent digest, worker mode, model ID, queue wait, GPU seconds, and gate outcome. Avoid raw images, credentials, prompts, or personally identifying data in default telemetry. The cost governor must cap tenant/project GPU seconds and concurrency, route supported workloads to quantized/local execution, estimate cost before dispatch, and stop/reject work at budget exhaustion. Safety gates are not relaxed to meet a cost target.

## Build, adopt, and moat

The evidence argues for buying or adapting mature base models while owning the verification boundary and operational data loop. CVPR's pinned traceability matrix reports 4,073 papers and 2,371 with resolved affiliations (58.2%); it reports lab concentration of 30.1% for 3D (1,126 papers), 29.7% for VLMs (628), 27.8% for embodied work (65), 17.2% for frontier sensing (438), and 16.4% for learning/edge (117). These are corpus-specific research signals, not market-share estimates. The matrix also reports 40.2% for generation (588) and 35.2% for video (731), supporting adoption of the base models and differentiated control, lineage, and evaluation.

SIGGRAPH's pinned research describes mature production signals around light transport and display, while geometry/material capture, contact/physical simulation, motion, and digital twins carry meaningful integration constraints. We should therefore adopt interoperable render/simulation foundations and spend our scarce proprietary effort on repeatable scene preparation, calibration, metrics, and verifiable exchange. Counts and industrial signals are evidence about research attention, not proof of customer demand; customer discovery and usage telemetry still decide the commercial priority.

| Strategy | Own / adopt boundary | Why |
|---|---|---|
| **Adopt** | Foundation VLMs, base image/video generation, reconstruction backbones, standard renderers/solvers, OpenUSD, C2PA-compatible tooling, Postgres, object storage, OpenTelemetry, Kubernetes; compare Modal/Ray for GPU jobs | High lab concentration and fast-moving model/tool ecosystems make reimplementation expensive; standards preserve portability |
| **Build** | Evidence contracts and verifier, calibration and geometry gates, grounded claims and counterfactual evaluation, safe local reflex, contact/relight/frame test harness, scene/asset adapter layer, offline worker parity, cost governor, unified workflow | These pieces bind outputs to each customer's actual capture, geometry, constraints, policies, and budgets |
| **Moat** | Longitudinal, permissioned, customer-specific capture→scene→simulation→action evidence graph; measured failure/recovery examples; calibrated asset transformations; trusted review and deployment history | Value compounds only if lineage remains valid, labels are reviewed, and evidence is portable across model and renderer changes |

Never frame a research-count ratio as a benchmark or market-size result. Keep source hashes and inspection scope in the traceability records.

## Implementation plan: the next engineering wave

Work in small merges with acceptance gates at every boundary. Preserve all golden fixtures and acceptance tests. Do not start a wave on top of a failing baseline without first distinguishing an environment issue from a product defect.

### Wave 0 — Pin interfaces and repository baselines

- Record the verified commits, baseline commands, outcomes, local UI package build order, and container/browser prerequisites.
- Freeze the cross-repo bundle fields, canonical serialization test vectors, scene unit/frame representation, and rejection rules in a shared contract/ADR.
- Confirm package distribution strategy for Signal Desk UI and lock exact package source/version. A sibling checkout dependency is a developer convenience, not a release strategy.

**Exit:** both services pass invariant/backend/UI/build/E2E baselines in isolated ports; shared contract has byte-identical digest test vectors in both repos.

### Wave 1 — Live Evidence Bundle bridge (bridge implemented; assurance gaps open)

- Implemented: authenticated Sightline→Lumen exchange; both APIs verify bundle digests; Lumen stores five child bundles and idempotent responses in Postgres; Sightline persists the full nine-product chain; authenticated retrieval rechecks hashes; automated claims remain drafts.
- Implemented: deterministic Compose coverage for nominal lineage, stored evidence retrieval, replay, Reflex `SAFE_HOLD`, Shield-blocked Verify, and gateway recovery after API container replacement.
- Remaining: camera-calibration provenance and pixel-grid transform adoption, missing-parent and review-escalation adversarial cases, per-graphics-gate fault coverage, and production credential rotation/TLS/retention controls.

**Exit:** cross-service parity vectors and all adversarial/failure cases pass; the lineage graph verifies from root through final Verify; production-ready trust and retention controls are documented and enforced.

### Wave 2 — Direct shared UI package use

- Establish a published, immutable package source/version from Signal Desk. In each consumer, map route data to upstream components, verify accessibility/keyboard behavior, and remove only proven duplicate UI primitives.
- Add any graphics primitives through the Signal Desk design-canvas workflow and `./graphics` entry after both consumers demonstrate a real gap.
- Verify 1280×800 and 390×844, light/dark, typecheck, production build, size budgets, 0 console/page errors, and keyboard/a11y coverage.

**Exit:** both apps consume `@mehtama1234/signal-desk-ui/vision` directly; app-local copies are retired; all matrix checks pass.

### Wave 3 — One-command offline demo (working local stack; operability gaps open)

- Implemented: Compose runs Postgres 16/pgvector, both APIs, local Sightline CAS, two product web apps, and the unified Studio with health checks and mock workers. Gateway service discovery tolerates API container replacement.
- Remaining: clean-clone/one-command smoke path, predictable reset and seed workflows, and operational runbooks for empty, stale, and corrupted stores.
- Keep optional S3-compatible storage and observability profiles. Document one-command startup, smoke test, reset, and troubleshooting.
- Exercise full bundle flow and UI E2E inside the composed stack with no GPU/network inference.

**Exit:** clean clone can start the stack with one command; a smoke workflow reaches both APIs and verifies its lineage; teardown preserves or removes volumes as documented.

### Wave 4 — Production deployment and GPU seam

- Add Helm charts or an equivalent deployment package for APIs, Postgres, CAS, telemetry, and worker pools. Add Modal and Ray adapters behind the same job contract only after workload measurements establish the need.
- Add per-tenant budgets, GPU-second accounting, concurrency limits, cancellation, retries, model cache policy, and immutable result writes. Keep Reflex local and fail-safe.
- Load-test queueing, cost enforcement, storage recovery, multi-tenant isolation, and CPU-only degraded operation.

**Exit:** reproducible staging deployment, observable cost and gate metrics, tested recovery, documented SLOs and runbooks, and explicit GPU rollback to deterministic modes.

## Decision record

1. **One envelope, separate services.** The Evidence Bundle and content-addressed references are the interoperability seam. Product APIs, workers, and storage adapters stay independently deployable.
2. **Safety is local and non-compensatory.** Reflex owns the final real-time hold decision. Remote simulation and model confidence inform it but cannot waive thresholds.
3. **UI kit is a real dependency.** Consumers use versioned public subpaths; no copying implementation files between repos. Specialist graphics components are designed and budgeted in Signal Desk.
4. **Offline mode is a product contract.** The default demo and CI use deterministic workers and local fixtures; GPU providers are optional adapters.
5. **Research data is directional evidence.** Exact sources/hashes are pinned; market and customer claims require separate evidence.

## Research provenance

Inspection scope: selected architecture, traceability, deep-survey, and MML sources; no claim here implies a complete reread of either research corpus.

| Upstream source (exact commit) | Relative path | `source_sha256` |
|---|---|---|
| `cv-conference-analysis` @ `8e5fe24f332993eb451b8d67eb8306c3c7e8bbe3` | `platform/03-RESEARCH-TO-PLATFORM-TRACEABILITY.md` | `d1f573a741ba51708adad0042579e6d7a629ab210196dccb3d226493082b514d` |
| `cv-conference-analysis` @ same | `research/deep-surveys/02-threed-geometry-splatting.md` | `4a1112db5a56a38aa8876aad9efd44c862fda67468da40d9655fc675ea49d393` |
| `cv-conference-analysis` @ same | `research/deep-surveys/04-vlm-grounded-reasoning.md` | `46b7ff21d4733028e42e3c4e944dcc8f8e8f305661f9adced87a3e3754658ce1` |
| `cv-conference-analysis` @ same | `research/deep-surveys/06-embodied-vision-action.md` | `c6faf39434fd4667bc443a3c36a247067463b0e74f7e41b0d272d9e8f86bb1e1` |
| `siggraph-2026-analysis` @ `da4445c86c0ed38207c59758b89bd2410ed05119` | `research/deep-surveys/geometry-and-surface-truth.md` | `4a38390d6a920b02700f78953b7f43d9f17c75edb2199dea6119af0baed82dbb` |
| `siggraph-2026-analysis` @ same | `research/deep-surveys/physical-simulation-and-contact.md` | `3cbff6e102f0df396fd6b9b62c19b29e0aeed2a5e879bfd9e4acd70a5144a9fd` |
| `siggraph-2026-analysis` @ same | `research/deep-surveys/light-transport-and-gpu-shading.md` | `fcb1d3ddf2e85f4c0f2390014373a190bac35d3d6cc39e8bf1b6e8bb83aa34c2` |
| `siggraph-2026-analysis` @ same | `research/deep-surveys/digital-twins-and-sim-to-real.md` | `c54a30ada3a5639e7b5d42a5d96efbd481ce1edb33ae54f71787fbf5db04c8dd` |

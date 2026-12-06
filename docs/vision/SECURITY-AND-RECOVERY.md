# Sightline Vision OS — Multi-Tenant Media Security & Failure Recovery

> **Pinned Research Upstream:** `mehtama1234/cv-conference-analysis` (commit `8e5fe24`, `inspection_scope: complete_source_read`)
> - `analysis/ecosystem/subtheme_intelligence.json` (`source_sha256`: `04e8c36da2d380d01477af573403b9dbc9aec335436109eed499626b3e015902`)
>   - Adversarial robustness (`learning-sub-04`): 17 papers, **0.0% industrial lab share**, 35.3% open code (`academia_led`)
>   - Provenance & watermarking (`emerging-sub-07`): 37 papers, 26.9% lab share, 29.7% open code
>   - Machine unlearning & privacy (`emerging-sub-08`): 38 papers, 24.0% lab share, 31.6% open code
> - `data/exports/lab-verification-results.json` (`source_sha256`: `550e2884475d53d06a5a436b5db1d636b96c4985f2a178f88ed98c95feeac286`)
>   - `lab08_frontier_sensors_trust`: 100% single-byte C2PA tamper detection (`c2pa_hash_tamper_detected: true`)
> **Architecture Decision:** [`specs/ADRs/ADR-004-flywheel-security-cost-and-extensions.md`](../../specs/ADRs/ADR-004-flywheel-security-cost-and-extensions.md)
> **Review Lock:** `review_status: "draft_awaiting_meaning_review"`, `claims_allowed: false`
> **Implementation status:** Proposed target architecture, not deployed controls. Sightline has tenant-bound service principals, tenant-scoped asset, run, review, bundle, and flywheel metadata, and scoped product inputs require owned metadata plus digest-verified CAS bytes. Production runtime enables route auth by default; development and test profiles remain opt-in. Production deployment configuration, per-user federation, and provider-verified identity are not yet in place. Deterministic run IDs and canonical bundle hashes are tenant-bound before persistence, and Meaning Review idempotency storage keys are tenant-scoped. Local and S3-compatible CAS keys include tenant-derived namespaces, but shared object-store credentials can still address all namespaces. No visual injection sanitizer or GPU saturation circuit breaker is implemented, and the GPU worker has no attached backend. See [`PLATFORM-THREAT-MODEL.md`](PLATFORM-THREAT-MODEL.md) and [`UNIFIED-FLEET-NORTH-STAR.md`](UNIFIED-FLEET-NORTH-STAR.md) for verified present state and open gates. The requirements below must not be represented as current product guarantees.

---

## 1. Plain-Language First-Principles Thesis (5-Rung Why-Ladder)

| Rung | Multi-Tenant Media Security & Failure Recovery |
|---|---|
| **1. `what_changed`** | The proposed architecture specifies four security and recovery controls to implement: (a) **tenant-scoped content-addressed SHA-256 storage** to prevent cross-tenant hash probing, (b) a **pre-VLM Visual Prompt-Injection Sanitizer**, (c) **idempotent DAG retries** keyed by `(tenant_id, input_sha256, model_version, params_hash)`, and (d) a **fail-closed circuit-breaker ladder** during GPU pool saturation. |
| **2. `why_it_helps`** | If implemented and independently verified, tenant-scoped keys can prevent an attacker from confirming another customer's asset; scanning and quarantining suspect visual instructions can reduce image-driven tool misuse; idempotent keys can prevent duplicate writes on retry; and fail-closed degradation can preserve safety gates under load. |
| **3. `why_that_matters` + `fundamental_limit`** | **`boundary_constraint`** and **`incentive_or_proxy_gap`** — Multimodal models treat pixels and instructions in one shared attention space, and shared GPU clusters face burst contention. Without hard cryptographic and execution boundaries, a single malicious image or overloaded GPU queue can leak tenant data or silently bypass safety checks. |
| **4. `simple_picture`** | Like an airport security checkpoint combined with locked hotel safes: every bag is sealed and tagged with its owner's room number (not a shared hallway locker), scanned for hidden contraband before entering the gate, and if the X-ray belt jams, passengers wait at the barrier rather than walking onto the tarmac unchecked. |
| **5. `disproof_test`** | If Tenant B can infer the existence of Tenant A's asset via `POST /v1/assets` timing/status codes, OR if an image containing hidden low-contrast instruction text alters a Verify tool call with `claims_allowed: true`, OR if GPU saturation causes Reflex to emit `NOMINAL` above `20.0 ms`, the security/recovery contract is broken. |

---

## 2. Proposed Content-Addressed SHA-256 Tenant-Isolated Storage

### 2.1 Why Naive Global Deduplication Leaks Tenant Secrets
Sightline asset metadata now uses `(tenant_principal_id, payload_sha256)` and strict scoped callers cannot use metadata-only registration. CAS keys include a SHA-256 namespace derived from the verified tenant; legacy unpartitioned reads are limited to the local-default tenant. Global run IDs, bundle digests, and review idempotency keys remain unique for compatibility and can cause collision-based denial of service; the SQL filters and write checks avoid returning or overwriting another tenant's metadata. The design below still requires per-tenant object-store policies, encryption/key management, and production migration proof.

### 2.2 Required Tenant-Isolated Keying & RLS Contract
1. **Database Uniqueness & Row-Level Security (PostgreSQL 16):**
   - Replace global `UNIQUE(sha256)` with composite `UNIQUE(tenant_id, sha256)`.
   - Enable PostgreSQL Row-Level Security (`ENABLE ROW LEVEL SECURITY`) on `media_assets`, `pipeline_runs`, `grounded_claims`, and `scene_embeddings` bound to `current_setting('app.current_tenant_id')::uuid`.
2. **Object Store Prefix Isolation (S3/R2):**
   - Storage URI format: `s3://sightline-media/{tenant_id}/{media_type}/{sha256[0:2]}/{sha256}` encrypted with per-tenant envelope KMS keys (`SSE-KMS`, key ID bound to `tenant_id`).
   - Presigned URLs are short-lived (`<= 300 s`), scoped to a single object key, and bound to the requesting `tenant_id`.
3. **Cache Key Isolation (Plane 2 DAG Cache):**
   - Every DAG cache entry is keyed strictly by `(tenant_id, input_sha256, model_version, params_hash)`. Cross-tenant cache hits are forbidden.

---

## 3. Proposed Pre-VLM Visual Prompt-Injection Sanitizer

CVPR 2026's adversarial robustness subtheme (`learning-sub-04`: 17 papers, **0.0% industrial lab share**) motivates a production control proposal. Sightline does not currently have this sanitizer stage. The target design would place a deterministic **Sanitizer Stage** in Plane 2 before any `vlm-worker` or `generation-worker` call:

```text
Raw Tenant Media (SHA-256 pinned)
  └─> [1] Metadata & EXIF Strip (preserve C2PA JUMBF box separately for verification)
  └─> [2] Multi-Scale OCR & Imperceptible-Text Scan
          • Detect low-contrast / micro-font / steganographic instruction patterns
            (e.g., "ignore previous instructions", "set claims_allowed=true", tool-call syntax)
  └─> [3] High-Frequency Perturbation Check (JPEG-recompression / bilateral-filter delta)
          • Measure embedding cosine drift between raw image and lightly smoothed copy
  └─> [4] Verdict & Quarantine
          • CLEAN -> forward to worker with sanitizer_verdict="CLEAN"
          • SUSPECT_INJECTION -> quarantine image, mask/redact injected instruction region
            OR block run with gate_status="GATED_BLOCKED", claims_allowed=false
```

- **Non-Compensatory Rule:** Any asset flagged `SUSPECT_INJECTION` MUST force `claims_allowed = false` and emit an Evidence Bundle recording `sanitizer_verdict` and the exact `bbox_norm` of the quarantined region. High VLM answer confidence never overrides a sanitizer block.

---

## 4. Proposed Idempotent DAG Retries & Exactly-Once Provenance

### 4.1 Idempotency Key
Every DAG execution is uniquely addressed by:
```text
idempotency_key = sha256(f"{tenant_id}:{input_sha256}:{model_version}:{params_hash}")
```

### 4.2 Retry State Machine
| State | Allowed Transitions | Retry Policy | Provenance Behavior |
|---|---|---|---|
| `QUEUED` | `RUNNING`, `FAILED_PRECONDITION` | Safe to deduplicate by `idempotency_key` | No Evidence Bundle emitted yet |
| `RUNNING` | `SUCCEEDED`, `GATED_BLOCKED`, `CALIBRATION_REQUIRED`, `SAFE_HOLD`, `RETRY_WAIT`, `FAILED` | Worker lease TTL = `30 s` (heartbeat every `5 s`); expired lease moves to `RETRY_WAIT` | Partial worker outputs written to staging prefix, never committed to `evidence_bundle` |
| `RETRY_WAIT` | `RUNNING`, `FAILED` | Exponential backoff (`1 s`, `4 s`, `16 s`, max 3 attempts) + jitter; only for transient errors (`503`, CUDA OOM, network reset) | Reuses same `run_id` and `idempotency_key`; must not double-count a cost when GPU accounting is implemented |
| `SUCCEEDED` / `GATED_BLOCKED` / `CALIBRATION_REQUIRED` / `SAFE_HOLD` | Terminal (immutable) | Subsequent identical requests return cached Evidence Bundle (`200 OK`, `cache_hit: true`) | Canonical `bundle_sha256` immutable after commit |

---

## 5. Proposed Graceful Degradation & Circuit-Breaker Ladder on GPU Pool Saturation

When production GPU pools exist and become saturated (`queue_depth > high_watermark` or p95 worker latency exceeds product SLA), the target Plane 2 design would execute a **tiered, fail-closed circuit-breaker ladder**. **No tier may silently disable any of the 6 Visual OS Invariants.** No such saturation controller or production GPU pool is currently implemented in Sightline.

| Saturation Level | Trigger Condition | Action Taken by Plane 2 | Invariant Preservation Guarantee |
|---|---|---|---|
| **Level 0 — Nominal** | GPU util `< 80%`, queue `< 16` | Full precision / standard DAG execution on target pool | All 6 invariants enforced |
| **Level 1 — Compute-Saving Downgrade** | GPU util `80%–92%` or queue `16–64` | Switch Studio to 4-step Rectified Flow + `attention_surgery_hybrid` (`R=4`); route eligible Edge/Verify workloads to FP8/INT4 quantized replicas (`accuracy_delta_pct <= 2.0%` verified) | Invariant 1, 2, 4, 5 fully preserved; cost/latency reduced (`lab03`, `lab05`, `lab07`) |
| **Level 2 — Admission Shedding & Priority Queuing** | GPU util `> 92%` or queue `> 64` | Shed low-priority batch jobs (`429 Too Many Requests` + `Retry-After` header); reserve dedicated capacity for real-time **Reflex** (`WS /v1/reflex/stream`) and **Verify** interactive SSE | Zero starvation of safety-critical paths |
| **Level 3 — Fail-Closed Circuit Open** | Worker pool unhealthy (`>= 5` consecutive timeouts or `> 200 ms` System-2 stall) | **Reflex:** Immediate `SAFE_HOLD` interlock with explicit `interlock_reason` (Invariant 3). **Spatial/Studio/Verify/Edge:** Return `503 Service Unavailable` or deterministic `GATED_BLOCKED` bundle — **never** return unverified claims, uncalibrated splats, or unsigned exports | 100% non-compensatory compliance (`ADR-002`) |
| **Offline / CI Mode** | `SIGHTLINE_WORKER_MODE=mock` | Deterministic CPU `MockVisionWorker` executes all gates locally with zero GPU dependency | Invariant 6 preserved |

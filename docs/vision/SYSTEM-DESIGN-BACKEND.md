# Sightline Vision OS — Backend, Edge & Data System Design

This document specifies the 4-Plane backend, orchestration, serving, edge, and data architecture powering all five North-Star products (`Spatial`, `Studio`, `Verify`, `Reflex`, `Edge`).

---

## 1. High-Level Topology

```mermaid
flowchart TB
  subgraph FE["Plane 0: Frontend Studio (@mehtama1234/signal-desk-ui + ./vision)"]
    UI["Spatial | Studio | Verify | Reflex | Edge"]
  end

  subgraph GW["Plane 1: API & Realtime Gateway (apps/api — FastAPI)"]
    REST["REST / OpenAPI 3.1"]
    SSE["SSE Grounded Claim Stream"]
    WS["WebSocket 50 Hz Reflex Bus"]
  end

  subgraph ORCH["Plane 2: DAG Orchestrator & Non-Compensatory Gates (packages/orchestrator)"]
    DAG["Deterministic DAG Runner (input_sha256 + model + params cache)"]
    GATES["6 Invariant Gates (SHA-256, Coord+Swap, 50Hz SAFE_HOLD, Metric, TTA, Offline)"]
  end

  subgraph SERVE["Plane 3: Shared Composable Vision Workers (packages/workers — 6 Pools)"]
    W1["perception-worker (DINOv2/SigLIP2, SAM 2)"]
    W2["geometry-worker (VGGT, Depth Pro, gsplat)"]
    W3["generation-worker (4-step Rectified Flow, Attention Surgery DiT)"]
    W4["vlm-worker (vLLM Multimodal + Swap-Test Verifier)"]
    W5["world-sim-worker (NuRec/Cosmos Rollouts + 50 Hz Local Reflex Safety)"]
    W6["edge-tta-worker (Sensor-Native Decode + Online TTA + INT4/FP4 NPU)"]
  end

  subgraph DATA["Plane 4: Provenance, Vector & Media Store"]
    PG["PostgreSQL 16 + pgvector (assets, runs, grounded_claims, embeddings)"]
    OBJ["Object Store S3/R2 (tenant-isolated media, .splat/.ply, C2PA Evidence Bundles)"]
    BUS["Redis / NATS JetStream (queues, 50 Hz telemetry, drift streams)"]
  end

  FE --> GW
  GW --> ORCH
  ORCH --> SERVE
  ORCH --> DATA
  SERVE --> DATA
```

---

## 2. Plane-by-Plane Engineering Contract

### 2.1 API & Realtime Gateway (`apps/api`)
- **Stack:** Python 3.12 + FastAPI + Pydantic v2 + OpenTelemetry.
- **Ingest Lock (Invariant 1):** `POST /v1/assets` computes `sha256` over raw bytes before persisting or dispatching to any worker.
- **Exact Endpoints:** Specified in [`specs/contracts/openapi.yaml`](../../specs/contracts/openapi.yaml) and [`specs/contracts/ws-telemetry.schema.json`](../../specs/contracts/ws-telemetry.schema.json).

### 2.2 DAG Orchestrator & Non-Compensatory Gates (`packages/orchestrator`)
Every product request compiles into a deterministic DAG cached by `(tenant_id, input_sha256, model_version, params_hash)` (with `tenant_id` defaulting to single-tenant local scope in offline mock mode):
- **Spatial DAG:** `Ingest -> VGGT Pose -> gsplat Fit -> SAM 2 Segment -> Metric Scale Gate -> Evidence Bundle`
- **Studio DAG:** `Ingest -> Control Parse -> 4-Step Flow / Attention Surgery Video -> C2PA Sign -> Evidence Bundle`
- **Verify DAG:** `Ingest -> Visual Prompt-Injection Sanitizer -> Dynamic-Res VLM -> Coordinate Extraction -> Counterfactual Swap-Test Gate -> Evidence Bundle`
- **Reflex Loop:** `System-2 Slow Planner (1-2 Hz) -> System-1 Fast Reflex (50 Hz / <= 20 ms) -> SAFE_HOLD Interlock`
- **Edge Pipeline:** `Sensor Decode -> Online TTA Drift Check -> INT4 NPU Infer -> Quantization & C2PA Gate -> Evidence Bundle`

### 2.3 Uniform Worker Interface (`packages/workers`)
All **6** composable worker pools (`perception`, `geometry`, `generation`, `vlm`, `world_sim`, `edge_tta`) implement one uniform `VisionWorker.infer(request) -> WorkerResult` contract with:
- **`MockVisionWorker` (default in CI/dev):** Deterministic, zero-GPU, zero-API-key implementation backed by `specs/fixtures/*.json` + mathematical gate checks.
- **Production GPU Adapters:** Swappable via `SIGHTLINE_WORKER_MODE=gpu` (`DINOv2`/`SAM 2`, `VGGT`/`gsplat`, `FLUX`/`Attention Surgery`, `vLLM`/`Qwen2.5-VL`, `NuRec`/`Cosmos`, `TensorRT`/`ONNX Runtime`).

### 2.4 Data & Provenance Schema (PostgreSQL 16 + `pgvector`)
*(Multi-tenant production deployments enforce composite `UNIQUE (tenant_id, sha256)` + PostgreSQL Row-Level Security per [`SECURITY-AND-RECOVERY.md`](SECURITY-AND-RECOVERY.md).)*

```sql
CREATE TABLE media_assets (
  asset_id        UUID PRIMARY KEY,
  tenant_id       UUID NOT NULL,
  sha256          CHAR(64) NOT NULL,
  media_type      TEXT NOT NULL, -- image | video | multi_view | event_stream | medical_wsi | sar
  storage_uri     TEXT NOT NULL,
  sensor_meta     JSONB NOT NULL DEFAULT '{}',
  c2pa_verified   BOOLEAN NOT NULL DEFAULT FALSE,
  c2pa_manifest   JSONB,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE (tenant_id, sha256)
);

CREATE TABLE pipeline_runs (
  run_id            UUID PRIMARY KEY,
  tenant_id         UUID NOT NULL,
  product           TEXT NOT NULL, -- spatial | studio | verify | reflex | edge
  asset_id          UUID REFERENCES media_assets(asset_id),
  dag_spec          JSONB NOT NULL,
  status            TEXT NOT NULL, -- queued | running | gated_blocked | succeeded | failed
  fundamental_limit TEXT NOT NULL,
  latency_ms        DOUBLE PRECISION,
  gpu_cost_usd      NUMERIC(10,5),
  gate_results      JSONB NOT NULL DEFAULT '[]',
  evidence_bundle   JSONB NOT NULL,
  created_at        TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE grounded_claims (
  claim_id        UUID PRIMARY KEY,
  run_id          UUID REFERENCES pipeline_runs(run_id),
  claim_text      TEXT NOT NULL,
  bbox_norm       REAL[4] NOT NULL, -- [x1, y1, x2, y2] in 0..1
  frame_index     INTEGER,
  confidence      REAL NOT NULL,
  swap_test_pass  BOOLEAN NOT NULL,
  review_status   TEXT NOT NULL DEFAULT 'draft_awaiting_meaning_review',
  claims_allowed  BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE scene_embeddings (
  embedding_id    UUID PRIMARY KEY,
  asset_id        UUID REFERENCES media_assets(asset_id),
  encoder         TEXT NOT NULL, -- dinov2 | siglip2 | medgemma | prithvi
  vec             VECTOR(1024) NOT NULL
);
```

---

## 3. Operational Architecture Deepenings (Stage A)

- **Cross-Product Data & Calibration Flywheel:** [`DATA-CALIBRATION-FLYWHEEL.md`](DATA-CALIBRATION-FLYWHEEL.md) — Tenant-redacted Spatial 3DGS → Reflex sim rollouts and Verify swap-test hard negatives → Edge drift detectors.
- **Multi-Tenant Media Security & Failure Recovery:** [`SECURITY-AND-RECOVERY.md`](SECURITY-AND-RECOVERY.md) — Tenant-isolated SHA-256 storage, pre-VLM visual prompt-injection sanitizer, idempotent DAG retries, and fail-closed GPU saturation degradation.
- **Unit Economics & GPU-Second Cost Governor:** [`UNIT-ECONOMICS-COST-GOVERNOR.md`](UNIT-ECONOMICS-COST-GOVERNOR.md) — 4-step rectified flow, `R=4` Attention Surgery FLOP/VRAM cuts, INT4/FP4 quantization, and Cloud GPU vs. Local NPU routing thresholds.
- **Architectural Decision Record:** [`specs/ADRs/ADR-004-flywheel-security-cost-and-extensions.md`](../../specs/ADRs/ADR-004-flywheel-security-cost-and-extensions.md).

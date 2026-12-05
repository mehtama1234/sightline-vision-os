# Unified Fleet Operations Runbook

**Status:** Draft procedures; production execution has not been verified
**Scope:** Sightline, Lumen, Evidence Bundle/CAS storage, and local Reflex

Production infrastructure is not yet provisioned or exercised. Lumen supports capability-scoped bearer credentials for chain execution, Evidence Bundle reads, and asset-byte reads, including overlap sets; product execution routes, including procedural CSG, use verified OIDC principals and the `lumen:products:run` scope in strict mode. `LUMEN_RUNTIME_ENVIRONMENT=production` enables strict scoped credentials by default and rejects an explicit disable. Sightline's production runtime profile enables route-wide bearer authorization by default and requires server-configured, tenant-bound API principals. Sightline asset, run, review, Evidence Bundle, and flywheel metadata are tenant scoped; product inputs verify tenant ownership and digest-checked CAS bytes, and CAS keys include tenant-derived namespaces. These are implemented and locally tested controls, not a deployed identity boundary: the principals are static service credentials or deployment-configured OIDC claims, not federated human identities, and shared object-store credentials can still address every namespace. Lumen product-route auth, per-tenant object-store IAM, managed identity/secret rotation, TLS/mTLS, deployment health checks, and provider recovery have not been exercised in production. Treat this as a local/staging runbook until the controls and rehearsals are verified. Before production approval, replace generic values with approved environment bindings and rehearse every procedure against the deployment stack.

The Compose profile exposes `SIGHTLINE_ENFORCE_SCOPED_CREDENTIALS` and `LUMEN_ENFORCE_SCOPED_CREDENTIALS`; both default to `false` for the local demo. In a protected deployment, set `SIGHTLINE_RUNTIME_ENVIRONMENT=production` and `LUMEN_RUNTIME_ENVIRONMENT=production` so each API enables its production authorization profile at startup. Sightline also requires `SIGHTLINE_API_SERVICE_PRINCIPALS`, `SIGHTLINE_MEANING_REVIEW_CREDENTIALS`, and an HTTPS `LUMEN_GRAPHICS_API_URL` without embedded credentials. The review setting is a JSON object mapping each reviewer ID to an ordered token list (active token first, overlap tokens after). Sightline captures the URL and interservice token at app startup; changing the process environment does not alter the active route, and a restart is required to rotate either value. The HTTPS check prevents sending the interservice bearer token over plaintext, but does not prove a deployed certificate handshake or mTLS. Only health and public research trace reads are exempt from Sightline route-wide auth. Lumen production startup requires scoped credential mode and a configured OIDC verifier; its product routes enforce the verified `lumen:products:run` scope. These are service identity controls, not federated browser login. Image-adapter, reviewer, and service credentials accept staged overlap, but no managed rotation workflow has been rehearsed. Do not expose the APIs until each deployed service has verified route authorization, tenant data policies, TLS/mTLS, and managed rotation/audit.

## Opt-in GPU job control plane

The GPU job API is disabled unless all three server-owned settings are present: `SIGHTLINE_GPU_SERVICE_CREDENTIALS`, `SIGHTLINE_GPU_TENANT_BUDGETS`, and `SIGHTLINE_GPU_RATE_CARD`. The routes currently create and operate durable job records; they do not execute inference or dispatch a provider.

```json
SIGHTLINE_GPU_SERVICE_CREDENTIALS=[
  {"principal_id":"tenant-a-submit","capabilities":["gpu:jobs:submit","gpu:jobs:read","gpu:jobs:cancel"],"tenant_principal_id":"tenant-a","tokens":["<at-least-32-character-secret>"]},
  {"principal_id":"geometry-worker","capabilities":["gpu:jobs:work"],"tenant_principal_id":null,"worker_pools":["geometry"],"tokens":["<different-at-least-32-character-secret>"]}
]
SIGHTLINE_GPU_TENANT_BUDGETS=[
  {"tenant_principal_id":"tenant-a","policy_revision":"budget-v1","per_job_limit_usd":"1.00","daily_limit_usd":"10.00","max_active_jobs":2}
]
SIGHTLINE_GPU_RATE_CARD={"version":"rates-v1","sha256":"<sha256-of-canonical-version-and-models>","models":{"geometry-v3":{"pool":"geometry","estimated_gpu_seconds":"12.5","estimated_cost_usd":"0.24"}}}
```

The credentials must map to stable service identities; tenant submit/read/cancel identities need a configured tenant budget, and worker identities use only the `gpu:jobs:work` capability plus explicit `worker_pools` scopes. A worker claim and lease completion are restricted to those pools, and every rate-card pool must be covered by at least one configured worker identity. Submit credentials resolve the tenant on the server. The request body cannot set tenant identity, price, budget, or rate-card revision. The rate-card digest is SHA-256 over compact, sorted-key JSON containing only `version` and `models`; pricing is an estimate, not a provider invoice. Active/overlap tokens in one binding resolve to the same principal; remove retiring credentials after cutover. Credentials must be unique across GPU and other Sightline capabilities.

Routes are `POST /v1/internal/gpu/jobs`, tenant-scoped `GET /v1/internal/gpu/jobs` (newest-first pages of 1–100 jobs with tenant-bound opaque cursors), `GET`/`DELETE /v1/internal/gpu/jobs/{job_id}`, tenant-scoped `GET /v1/internal/gpu/jobs/{job_id}/events`, `POST /v1/internal/gpu/jobs/claim`, worker-scoped `POST /v1/internal/gpu/jobs/{job_id}/lease/check`, and `POST /v1/internal/gpu/jobs/{job_id}/finish`, and `POST /v1/internal/gpu/settlements` for signed provider receipts after an attempt has finished. Queue listing, per-job reads, and event history require a verified tenant-bound `gpu:jobs:read` capability. The payload-free event history records sequence, transition, resulting status, attempt number, actor principal, and time; database triggers reject event updates/deletes. This is application-level append-only evidence, not an independent tamper-evident audit log. Submit and worker operations use separate bearer capabilities. The ledger shares the configured SQLite file or Postgres database, so the regular platform backup must include its tables. SQLite `:memory:` is rejected when the control plane is enabled. Budget admission is atomic, jobs are idempotent, claims use bounded leases/retries, and stale lease tokens fail closed. The tenant telemetry endpoint reports both estimated reserved cost and a separately named provider-reported actual-cost sum from signed, immutable receipts for its bounded job sample; it does not reconcile invoices or adjust budgets.

### Separate worker process

The Sightline package exposes `sightline-gpu-worker` as a separate console process; it is not loaded by the API or Reflex runtime. A provider package must install exactly one factory under the `sightline.gpu_provider_adapters` entry-point group and implement `execute(job, timeout_seconds=..., cancellation_event=...)`. Before execution and every second during execution, the worker checks the lease using a request timeout of three seconds, and sets the event when the tenant cancels, the lease expires, or lease status cannot be reached. Adapters must cooperatively stop when that event is set. No Modal, Ray, or other production adapter is included, so the worker fails closed if no selected adapter is installed.

The wheel ships the `specs/contracts/*.json` schemas at the package prefix because current runtime validation loads the canonical evidence schema from that path. A scratch wheel build and target-prefix install on 2026-12-05 verified the `sightline-gpu-worker` console entry point and its sanitized fail-closed startup (`GPU worker startup failed (ValueError).`) when configuration is absent. The wheel SHA-256 was `257915e34710f275484ed2a11f28d46aa2d3705fc77a1a29496d98af818baa57`. This is packaging smoke evidence only, not a deployment or provider execution rehearsal.

Set `SIGHTLINE_GPU_QUEUE_URL` to the internal API's HTTPS origin, `SIGHTLINE_GPU_WORKER_TOKEN` to a distinct service credential with only `gpu:jobs:work` and explicit worker-pool scopes, and `SIGHTLINE_GPU_PROVIDER_ADAPTER` to the installed entry-point name. Optional `SIGHTLINE_GPU_WORKER_LEASE_SECONDS` defaults to 60 and must be 6–3600; `SIGHTLINE_GPU_WORKER_IDLE_POLL_SECONDS` defaults to 0.5 and must be 0.05–60. Supply the token through the deployment secret manager, never command-line arguments or logs. HTTP is accepted only for loopback development. Install the pinned Sightline package and trusted adapter package in a dedicated worker image, then run `sightline-gpu-worker` under a process supervisor.

SIGINT/SIGTERM stops new claims and lets the current attempt return before the worker exits. The runner passes a timeout shorter than the lease, but the adapter must enforce that timeout with its provider client; the runner cannot hard-kill a stuck provider call. Tenant cancellation records `cancellation_requested` on the active lease and keeps its concurrency and cost reservations held. The worker signals its adapter, then acknowledges stop with a failed finish; the ledger marks the job cancelled and releases the active slot. If no acknowledgement arrives, lease recovery marks a cancelled lease terminal only after its timeout. This is cooperative: a provider may continue until its adapter observes and honors the event, and this code has no provider-side proof of termination. Do not use this shell to run billable providers until an adapter enforces idempotency, timeout, stop acknowledgement, and recovery behavior and these controls have been rehearsed.

These endpoints still use bearer credentials without mTLS, have no external rate limiting or human operator UI, and do not stop an external process on cancellation. The finish endpoint accepts a worker report; it is not proof of successful inference. Provider-reported cost settlement is now accepted only as an Ed25519-signed receipt from a key in `SIGHTLINE_GPU_PROVIDER_PUBLIC_KEYS`, bound to a completed tenant-owned job attempt and appended immutably. Configure it as a JSON array of `{ "provider_id": "...", "key_id": "...", "public_key_base64": "..." }` entries using raw 32-byte Ed25519 public keys. A missing key disables the settlement endpoint. This proves the configured provider key signed the usage statement; it is not independent invoice reconciliation, provider queue integration, or proof the provider actually stopped work. Budget admission replaces an estimate with provider-reported actual cost only after all terminal attempts have signed receipts; while attempts remain active or unsettled, admission holds the greater of the estimate and known actuals. A completed actual overage blocks future admission without rewriting the receipt. Key rotation and provider-side execution evidence must be rehearsed before production use. Audited administrative budget changes, service mesh identity, and production TLS policy also remain open. Keep this surface on a protected internal network; do not treat its `/internal/` path or bearer checks as a substitute for TLS/mTLS and ingress authorization.

## Reproduce the current-source HTTP chain locally

This source-level check runs the checked-out Python APIs directly in deterministic mock mode. It exercises Sightline → Lumen over HTTP, verifies the nine-bundle chain and reads the five persisted Lumen child bundles back by digest. It is distinct from the Compose gateway/browser E2E and does not prove a clean container build.

Run from a checkout where both repositories' `.venv` environments are installed. Use two terminals for each case. The paths below assume `/workspace`; change `ROOT` if needed. The only credential below is a disposable local mock token; never reuse it outside this isolated smoke. SQLite and CAS files live in `/dev/shm`; remove only the temporary directories created for this run after stopping the APIs.

If the existing Sightline virtualenv is incomplete and startup reports `ModuleNotFoundError: idna`, create a fresh environment from the checked-in lock before treating the run as reproducible. In a storage-constrained shared workspace, use `CLEAN_ENV=$(mktemp -d /dev/shm/sightline-clean.XXXXXX)` and `CACHE_DIR=$(mktemp -d /dev/shm/sightline-uv-cache.XXXXXX)`, then run `TMPDIR=/dev/shm UV_PROJECT_ENVIRONMENT="$CLEAN_ENV" UV_CACHE_DIR="$CACHE_DIR" uv sync --project /workspace/sightline-vision-os --locked`; use `"$CLEAN_ENV/bin/python"` for the Sightline API and smoke command. Keep both paths available to the other terminals and remove only those created directories after all processes stop. This repository’s existing `.venv` was missing `idna`; a fresh locked environment passed the nominal and Contact fault HTTP checks. A temporary `PYTHONPATH` pointing at Lumen’s installed packages was also used during diagnosis, but it does not replace this clean dependency setup.

In Terminal 1, start Lumen. For the nominal run, leave `LUMEN_TEST_GATE_FAULT` unset:

```bash
ROOT=/workspace
RUN_DIR=$(mktemp -d /dev/shm/fleet-chain-lumen.XXXXXX)
cd "$ROOT/lumen-graphics-os"
LUMEN_WORKER_MODE=mock \
LUMEN_DATABASE_URL="sqlite:///$RUN_DIR/lumen.db" \
LUMEN_CAS_DIR="$RUN_DIR/cas" \
LUMEN_INTEROP_TOKEN=local-source-smoke-token \
LUMEN_INTEROP_PRINCIPAL_ID=sightline-graphics-service \
.venv/bin/python -m uvicorn apps.api.main:app --host 127.0.0.1 --port 18101
```

In Terminal 2, start Sightline against it:

```bash
ROOT=/workspace
RUN_DIR=$(mktemp -d /dev/shm/fleet-chain-sightline.XXXXXX)
cd "$ROOT/sightline-vision-os"
SIGHTLINE_WORKER_MODE=mock \
SIGHTLINE_DATABASE_URL="sqlite:///$RUN_DIR/sightline.db" \
SIGHTLINE_CAS_DIR="$RUN_DIR/cas" \
LUMEN_GRAPHICS_API_URL=http://127.0.0.1:18101 \
SIGHTLINE_TO_LUMEN_INTEROP_TOKEN=local-source-smoke-token \
.venv/bin/python -m uvicorn apps.api.main:app --host 127.0.0.1 --port 18102
```

In Terminal 3, run the chain assertion and persisted-bundle reads:

```bash
cd /workspace/sightline-vision-os
LUMEN_INTEROP_TOKEN=local-source-smoke-token .venv/bin/python scripts/live_graphics_chain_smoke.py \
  --base-url http://127.0.0.1:18102 \
  --lumen-base-url http://127.0.0.1:18101 \
  --expected-gate PASS
```

Expect `chain_gate=PASS`, verified nine-product lineage, five persisted Lumen bundles, Reflex `PASS`, and Verify claims disallowed. Stop both APIs with Ctrl-C before the fault case. Remove only the two `RUN_DIR` paths created above after stopping the processes.

For the full source-level fault matrix, repeat with fresh `RUN_DIR` values and restart both APIs once for each fault. Set `LUMEN_TEST_GATE_FAULT` in Terminal 1 to each of `surface`, `contact`, `shader`, `motion`, and `twin`. In Terminal 3 set `--expected-gate SAFE_HOLD --expected-failed-product contact` for the Contact case; use the matching stage name for the other four cases. The smoke fails unless exactly the selected Lumen stage fails, Reflex reaches `SAFE_HOLD`, nine-product lineage verifies, all five persisted Lumen bundles are retrievable, and Verify claims remain disallowed. Fault injection is restricted to the deterministic mock worker and must not be enabled in a deployed service.

The smoke writes a calibration asset and chain run to the isolated stores. API readiness, auth, and product checks are performed by the script; a failure or timeout is a failed run and should be investigated before treating the output as release evidence.

## Reproduce the Lumen locked backend suite

This checks the checked-out Lumen source against its lockfile without using the repository virtualenv or writing application data to the shared overlay. It is backend source evidence, not a clean image build or Compose gateway run.

```bash
ROOT=/workspace
CLEAN_ENV=$(mktemp -d /dev/shm/lumen-clean-env.XXXXXX)
CACHE_DIR=$(mktemp -d /dev/shm/lumen-uv-cache.XXXXXX)
RUN_DATA=$(mktemp -d /dev/shm/lumen-run-data.XXXXXX)
PYTEST_TMP=$(mktemp -d /dev/shm/lumen-pytest.XXXXXX)
cleanup() { rm -rf "$CLEAN_ENV" "$CACHE_DIR" "$RUN_DATA" "$PYTEST_TMP"; }
trap cleanup EXIT
TMPDIR=/dev/shm UV_PROJECT_ENVIRONMENT="$CLEAN_ENV" UV_CACHE_DIR="$CACHE_DIR" \
  uv sync --project "$ROOT/lumen-graphics-os" --locked --extra dev --extra observability
export TMPDIR=/dev/shm
export LUMEN_WORKER_MODE=mock
export LUMEN_DATABASE_URL="sqlite:////${RUN_DATA#/}/lumen.db"
export LUMEN_CAS_DIR="$RUN_DATA/cas"
"$CLEAN_ENV/bin/python" -m pytest -p no:cacheprovider --basetemp="$PYTEST_TMP" \
  "$ROOT/lumen-graphics-os/tests/" -q
RUFF_CACHE_DIR="$RUN_DATA/ruff-cache" "$CLEAN_ENV/bin/ruff" check \
  "$ROOT/lumen-graphics-os/apps" "$ROOT/lumen-graphics-os/packages" \
  "$ROOT/lumen-graphics-os/tests"
```

Use the same temporary paths for one run and remove only those paths after the commands finish. The optional Postgres adapter is not exercised by this SQLite run; record its integration result separately when a host-reachable test database is available.

## Reproduce the Sightline locked backend suite

This checks current Sightline source against the checked-in lockfile with every optional Python extra. Database, CAS, pytest, build, and lint artifacts stay under `/dev/shm`; the repository virtualenv and shared overlay are untouched.

```bash
ROOT=/workspace
CLEAN_ENV=$(mktemp -d /dev/shm/sightline-clean-env.XXXXXX)
CACHE_DIR=$(mktemp -d /dev/shm/sightline-uv-cache.XXXXXX)
RUN_DATA=$(mktemp -d /dev/shm/sightline-run-data.XXXXXX)
PYTEST_TMP=$(mktemp -d /dev/shm/sightline-pytest.XXXXXX)
cleanup() { rm -rf "$CLEAN_ENV" "$CACHE_DIR" "$RUN_DATA" "$PYTEST_TMP"; }
trap cleanup EXIT
TMPDIR=/dev/shm UV_PROJECT_ENVIRONMENT="$CLEAN_ENV" UV_CACHE_DIR="$CACHE_DIR" \
  uv sync --project "$ROOT/sightline-vision-os" --locked --all-extras
export TMPDIR=/dev/shm
export SIGHTLINE_WORKER_MODE=mock
export SIGHTLINE_DATABASE_URL="sqlite:////${RUN_DATA#/}/sightline.db"
export SIGHTLINE_CAS_DIR="$RUN_DATA/cas"
"$CLEAN_ENV/bin/python" -m pytest -p no:cacheprovider --basetemp="$PYTEST_TMP" \
  "$ROOT/sightline-vision-os/tests/" "$ROOT/sightline-vision-os/specs/acceptance/" -q
RUFF_CACHE_DIR="$RUN_DATA/ruff-cache" "$CLEAN_ENV/bin/ruff" check \
  "$ROOT/sightline-vision-os/apps" "$ROOT/sightline-vision-os/packages" \
  "$ROOT/sightline-vision-os/tests"
"$CLEAN_ENV/bin/mypy" "$ROOT/sightline-vision-os/apps" "$ROOT/sightline-vision-os/packages"
```

The host-bound Postgres integration test skips unless `SIGHTLINE_TEST_POSTGRES_URL` is configured. Record that adapter evidence separately; the local SQLite run does not prove Postgres integration or a clean Docker/Compose build.

## Operating invariants

- Automated claims remain `draft_awaiting_meaning_review` with `claims_allowed=false` until an authenticated reviewer receipt is accepted.
- Worker `grounded_candidates` report only valid normalized coordinates plus a passing counterfactual swap test. This is grounding evidence, not review authorization; worker results and outward Verify claims keep `claims_allowed=false` until authenticated human review.
- Reflex stays on its dedicated Local CPU worker. GPU queueing and remote calls never enter its 50 Hz loop. Treat `SAFE_HOLD` as terminal until the device-local reset procedure is qualified.
- Evidence Bundles and CAS objects are immutable and addressed by digest. Retrieval recomputes digests and verifies parent lineage.
- Do not run broad Docker prune commands to recover shared storage. Remove only artifacts proven to belong to the affected task or request supported capacity.
- Do not expose a service outside protected ingress until TLS/mTLS, service identity, rate limits, and staged rotation are enabled and verified.

For the targeted grounding-versus-authorization contract check, run the worker, Verify product, and Meaning Review tests from the locked environment described above:

```bash
"$CLEAN_ENV/bin/python" -m pytest -p no:cacheprovider --basetemp="$PYTEST_TMP" \
  "$ROOT/sightline-vision-os/tests/unit/test_v2_storage_and_invariants.py" \
  "$ROOT/sightline-vision-os/tests/unit/test_products_and_research_trace.py" \
  "$ROOT/sightline-vision-os/tests/unit/test_invariants_evaluators.py" \
  "$ROOT/sightline-vision-os/tests/integration/test_meaning_review.py" -q
```

## Deploy a pinned release

1. Record exact repository revisions, schema revision, and container image digests. Do not deploy moving tags.
2. In staging, apply additive migrations and verify both APIs' health, storage backend, and worker mode.
3. Place both services behind authenticated TLS ingress. Provision distinct service principals and least-privilege credentials before exposure; scoped Lumen bearer secrets alone are not service-principal identity. Bind the Sightline outbound token only to Sightline, keep Lumen receiver secrets inside Lumen, and keep reviewer credentials separate.
4. Run the deterministic mock smoke workflow. Verify Spatial parent → five Lumen children → Reflex → Shield → Verify lineage. Inject one Lumen gate failure and confirm Reflex `SAFE_HOLD` and draft-only Verify output.
5. Run API and browser suites. Exercise one authenticated review and one denied review; check reviewer identity, receipt digest, and immutable source bundle.
6. Promote the same pinned images and configuration. Record release, configuration revision, approver, and smoke evidence in the controlled deployment log.

**Rollback:** route traffic to the previous pinned images and compatible schema. Keep Evidence Bundles and CAS objects. Never roll back by deleting evidence or weakening a gate. If schema compatibility is uncertain, stop writes and restore the matching snapshot.

## Back up and restore

### Backup

1. Pause evidence writes or use a provider snapshot that gives a consistent point in time across Postgres and object storage.
2. Export Postgres, for example: `pg_dump --format=custom --no-owner --file="$BACKUP_DIR/fleet.dump" "$DATABASE_URL"`. Bind both values through the approved secret manager; keep credentials out of shell history and logs.
3. Snapshot/replicate the full CAS prefix, object versions, retention/legal-hold settings, and encryption-key identifiers. Record the object-store snapshot identity and timestamp beside the database dump.
4. Sign and retain a backup manifest containing dump digest, snapshot identity, repository/image digests, schema revision, and timestamp in an independently controlled audit location.
5. Verify the manifest and sampled object hashes. A successful backup command is not a restore test.

Local restore tests cover both Lumen's asset-level SQLite/CAS recovery ([Lumen integration suite](../../../lumen-graphics-os/tests/integration/test_api.py)) and Sightline's full evidence path ([Sightline integration test](../../tests/integration/test_api_endpoints.py)): upload an asset, create and review a Verify run, take a SQLite online backup and matching local-CAS copy after writes stop, then restore into a new app process and retrieve the verified asset, bundle, claims, and append-only review receipt. A separately corrupted CAS copy fails closed while the clean coordinated copy succeeds. These are isolated local recovery tests; they do not prove a common point-in-time snapshot across production Postgres and remote CAS, object-version recovery, or tenant IAM restoration.

The isolated adapter-level drill in [scripts/fleet-postgres-s3-recovery-drill.py](../../scripts/fleet-postgres-s3-recovery-drill.py) exercises a real PostgreSQL 16 dump/restore and an S3-compatible CAS object copy together. It starts a disposable Postgres container on tmpfs and a local Moto S3 endpoint, stops writes before capture, restores the database into a second database and CAS objects into a second bucket, then retrieves the asset, Verify bundle, claims, and review receipt through a new API instance. A canonical manifest, validated against the versioned [backup manifest schema](../../specs/contracts/backup-manifest.schema.json), binds the database dump digest, object keys and digests, source revision/dirty state, pinned database image, PostgreSQL engine version/schema DDL digest, and Evidence Bundle anchor; an ephemeral Ed25519 test key signs it, and the drill verifies the signature and artifact hashes before restore while rejecting a modified manifest and dump. A corrupted copied object must fail digest verification. This test key is not independently held or trusted and the manifest is not retained outside the drill. Run from the Sightline repository root after the locked project environment is installed:

```bash
DEPS_DIR="$(mktemp -d /dev/shm/fleet-recovery-deps.XXXXXX)"
trap 'rm -rf "$DEPS_DIR"' EXIT
uv pip install --target "$DEPS_DIR" \
  'boto3==1.44.19' 'moto[server]==5.2.6' 'psycopg[binary]==3.3.9' 'cryptography==51.0.1'
PYTHONPATH="$PWD:$DEPS_DIR${PYTHONPATH:+:$PYTHONPATH}" \
  .venv/bin/python scripts/fleet-postgres-s3-recovery-drill.py
```

The script pins the pgvector/PostgreSQL image by digest, uses ephemeral loopback ports and local-only test credentials, and cleans up the temporary database container and dump. Moto is an S3 API emulator: this drill proves application restore behavior against PostgreSQL and an S3-compatible API, not AWS/R2 object versioning, IAM, legal hold, or provider snapshot consistency.

### Restore

1. Restore into an isolated environment with ingress and writes disabled. Restore the database and CAS snapshot from the same point in time.
2. Recompute all Evidence Bundle hashes and parent chains; rehash all CAS objects and compare addresses with indexed metadata.
3. Check review receipts remain append-only and tenant authorization policies are intact.
4. Run offline mock API/browser smoke suites; retrieve representative bundles and assets through the APIs.
5. Record missing objects, hash mismatches, restore duration, and verification results. Keep the environment isolated on any failure. Never regenerate missing bytes under an old digest. S3-compatible writes use `IfNoneMatch: *`; on a conflict the adapter re-reads the object and retries once only if none is present. Verify existing bytes or restore to an isolated recovery prefix. Do not force overwrite a key whose bytes disagree with its digest.
6. Reopen ingress and writes only after incident-lead approval and revalidation of service identities and TLS policy.

## Rotate credentials with overlap

Use distinct secret-manager identities for Sightline→Lumen, Meaning Review, and future worker/object-store access. Never reuse an interop token as a reviewer token. Lumen has three capability scopes:

| Scope | Lumen active / overlap variables | Caller in the current Compose flow |
|---|---|---|
| Chain execution | `LUMEN_INTEROP_TOKEN` / `LUMEN_INTEROP_PREVIOUS_TOKENS` | Sightline uses `SIGHTLINE_TO_LUMEN_INTEROP_TOKEN`; Lumen maps both accepted keys to the server-side `LUMEN_INTEROP_PRINCIPAL_ID` |
| Evidence read | `LUMEN_EVIDENCE_READ_TOKEN` / `LUMEN_EVIDENCE_READ_PREVIOUS_TOKENS` | No Sightline caller is currently wired; configure the actual service caller separately |
| Asset-byte read | `LUMEN_ASSET_READ_TOKEN` / `LUMEN_ASSET_READ_PREVIOUS_TOKENS` | No Sightline caller is currently wired; configure the actual service caller separately |

An unset read-scope token falls back to the interop credential for local-demo compatibility. Do not rely on this fallback in production. Configure dedicated values for every capability that is exposed. With `LUMEN_ENFORCE_SCOPED_CREDENTIALS=true`, Lumen requires each active capability token, enforces a 32-character minimum, rejects duplicates across scopes and rotation entries, and rejects the local-demo token. With `SIGHTLINE_ENFORCE_SCOPED_CREDENTIALS=true`, Sightline requires unique explicit caller, image-adapter, and per-reviewer credentials; each reviewer token list is included in length and cross-scope uniqueness checks. Rotate receiver-first: add the new reviewer token before the existing token in that reviewer's list, deploy, verify the receipt records the same reviewer ID, then remove the old token and restart. Lumen capabilities have their own independent overlap sets; do not reuse keys across services or capabilities. Keep `LUMEN_INTEROP_PRINCIPAL_ID` stable across receiver-key rotation; all overlapping keys resolve to that server-side identity, and chain idempotency records retain it. Reusing an idempotency key under a different principal is rejected.

The development/test profile supports the opt-in perimeter `SIGHTLINE_ENFORCE_ROUTE_AUTH=true`; the single-token compatibility mode requires a unique 32+ character `SIGHTLINE_API_ACCESS_TOKEN`. For deployed production, set `SIGHTLINE_RUNTIME_ENVIRONMENT=production` and provision `SIGHTLINE_API_SERVICE_PRINCIPALS` as tenant-bound service identities. Production enables the perimeter by default and startup fails if the principal map is missing, invalid, or auth is explicitly disabled. The perimeter covers all `/v1/` and `/v2/` routes except health and public research traces; route-specific credentials still apply, and the Reflex WebSocket requires the bearer header at handshake. Application storage paths enforce tenant ownership for the records and asset inputs described below. This does not provide federated human login, mTLS, per-tenant object-store IAM, or proof that every downstream service enforces the same identity policy. The shared demo Compose profile stays in development mode unless explicitly configured.

For least-privilege API callers, set `SIGHTLINE_API_SERVICE_PRINCIPALS` to a JSON array of server-side principal bindings with stable principal ID, tenant ID, route capabilities, and one or more active/overlap tokens. Use this instead of `SIGHTLINE_API_ACCESS_TOKEN`; startup rejects configuring both. Available route capabilities include `assets:write`, `runs:read`, `meaning_review:decide`, product-specific `product:<name>:execute`, `spatial:derive`, `reflex:stream`, and the GPU job capabilities. Unknown routes or methods require the explicit `api:unclassified` capability. Keep tokens distinct across tenants and endpoint-specific services, and rotate active/overlap tokens under the same principal ID. Sightline enforces the verified tenant binding on asset, run, review, Evidence Bundle, and flywheel metadata operations; asset-based product inputs also verify owned metadata and CAS bytes. This application-level boundary is covered by SQLite and PostgreSQL tests, but it is not federated user identity and does not replace per-tenant object-store IAM or production ingress controls.

Sightline stores `tenant_principal_id` on asset, run, review, Evidence Bundle, and flywheel lineage records and filters reads/writes through the verified principal. Asset registration, calibration evidence checks, and pixel-grid derivation use that tenant; asset-based product inputs require owned metadata and digest-verified CAS bytes. Local and S3-compatible CAS keys include a namespace derived from the tenant, while legacy unpartitioned reads are limited to `sightline-local-default`. Legacy SQLite/Postgres rows are preserved under that default tenant; before enabling named tenant principals on an existing production database, perform an explicit owner-mapping migration and verify each tenant's CAS access. Global run, bundle, and receipt identifiers can still create cross-tenant denial-of-service collisions, and shared object-store credentials can address every tenant namespace. Per-tenant object-store IAM, retention, key custody, and a production migration remain unproven.

1. Create the replacement credential and record only its ID and expiry in the secret inventory.
2. For the selected capability, configure Lumen with the new active token and the old token in that capability's previous-token set; deploy and confirm the configuration revision without printing values.
3. Update that capability's caller binding. For chain execution, this is `SIGHTLINE_TO_LUMEN_INTEROP_TOKEN`. Verify the new token succeeds, the old token still works only within its overlap window and capability, and wrong/cross-capability tokens receive 401.
4. Observe that new traffic uses the replacement. Remove the previous token only after all callers have moved; revoke it in the secret manager.
5. Record principal, credential ID, overlap window, deployments, operator, and verification in the tamper-evident audit system. Never record the secret itself.

If rotation fails, restore the last known accepted-key configuration, preserve overlap while callers recover, and open an incident. Do not disable authentication.

## Incident procedures

### Evidence/CAS integrity failure

1. Stop affected retrieval and downstream action; retain fail-closed behavior.
2. Record bundle/parent digests, object key, image/config revisions, timestamp, and error code. Exclude media, prompts, secrets, and customer data from general logs.
3. Compare against immutable object versions and independent backup manifests. Do not overwrite the suspect object or rewrite its lineage.
4. Restore verified bytes to a recovery location, rehash them, validate the entire parent chain, and retain a recovery receipt. Resume only after incident-lead approval.

### Credential compromise or suspected tenant leak

1. Revoke the affected identity and block the route at ingress. Preserve restricted audit/access logs.
2. Scope affected tenants, object digests, reviews, and job manifests without exposing content. Honor legal holds.
3. Restore least privilege, run denied cross-tenant probes, and require a second operator's approval before reopening.

### Worker saturation or Reflex `SAFE_HOLD`

1. Reject/cancel non-safety GPU work at the control plane. Do not move Reflex to remote execution.
2. Keep actuation inhibited. Follow the qualified device-local inspection/reset procedure; never clear a hardware hold from a cloud console.
3. Preserve immutable job manifests, queue events, cost records, and gate bundles. Retry only transient errors under bounded retry policy and the same idempotency key.
4. Resume after capacity, tenant budgets, gate outcomes, and cost telemetry pass; require operator acknowledgement for hardware reset.

## Required rehearsal evidence

Before production approval, attach dated staging evidence for pinned deployment/rollback, credential overlap and revocation, immutable retention/legal hold, complete backup restore, corrupted-object recovery, cross-tenant denial, GPU cancellation/retry, and local Reflex `SAFE_HOLD`. Until these drills pass, this runbook remains an unverified draft.

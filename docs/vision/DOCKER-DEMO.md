# Local Fleet Demo

The Compose file composes two independently versioned services and their web apps. The only public port is the gateway at `http://localhost:3000`; `/vision/` opens Sightline and `/graphics/` opens Lumen. API routes and WebSockets are proxied through the same origin. PostgreSQL 16 with pgvector stores metadata and bundle/idempotency records. By default, Sightline and Lumen asset blobs live in separate `sightline-cas` and `lumen-cas` volumes; both workers use deterministic mock mode.

## First checkout

Place the three repositories beside one another under the same parent directory:

```sh
git clone https://github.com/mehtama1234/sightline-vision-os.git
git clone https://github.com/mehtama1234/lumen-graphics-os.git
git clone https://github.com/mehtama1234/signal-desk-ui.git
cd sightline-vision-os
./scripts/fleet-demo.sh up
./scripts/fleet-demo.sh smoke
```

The web builds fetch Signal Desk UI from the immutable commit pinned in each app's package manifest and lockfile. No GPU, model download, paid API key, or external inference service is used. The local PostgreSQL password and default interop token in Compose are for development only. For zero-downtime Lumen token rotation, configure the new receiver key in `LUMEN_INTEROP_TOKEN`, keep the current caller key in `SIGHTLINE_TO_LUMEN_INTEROP_TOKEN`, and list retiring receiver keys in `LUMEN_INTEROP_PREVIOUS_TOKENS` (comma-separated); then switch the caller key and remove the retiring keys after verification. Inject managed, rotated secrets plus TLS in deployed environments. Sightline asset uploads have a 128 MiB file limit; the Compose gateway allows 130 MiB total request bodies for multipart overhead. The spatial image-adapter route also stays disabled by default; set `SIGHTLINE_IMAGE_ADAPTER_TOKEN` in the shell before Compose startup to enable it, and send it as a bearer credential. Meaning Review stays disabled by default. For the local single-reviewer path, configure `SIGHTLINE_MEANING_REVIEW_TOKEN` (at least 32 characters) and `SIGHTLINE_MEANING_REVIEWER_ID`; the reviewer identity is bound server-side. Protected deployments must set `SIGHTLINE_ENFORCE_SCOPED_CREDENTIALS=true` and provide `SIGHTLINE_MEANING_REVIEW_CREDENTIALS` as a JSON object mapping reviewer IDs to ordered active/overlap token lists. This authenticates a configured reviewer identity, not a federated user session, and does not replace route-wide API auth or tenant isolation.

Optional request tracing uses the OTLP HTTP exporter. Set `OTEL_EXPORTER_OTLP_ENDPOINT` to a reachable collector endpoint (for example, `http://otel-collector:4318`) before Compose startup. Sightline and Lumen emit separate service names and propagate W3C trace context over the graphics handoff. Spans include only HTTP method, matched route template, and response status; request bodies, query values, headers, and prompt text are not captured. Without an endpoint, tracing remains off.

## Operations

- Open `http://localhost:3000/` for the fleet landing page.
- Check `http://localhost:3000/healthz` for the gateway; each API exposes `/v1/health` through its proxied prefix.
- `./scripts/fleet-demo.sh up` builds the service images one at a time to limit peak temporary storage, waits for health checks, and uploads `specs/fixtures/local-demo-capture.svg` to Sightline CAS. The API verifies its digest; repeat starts resolve to the same content-addressed asset.
- For a fast restart against already-built images, set `FLEET_SKIP_BUILD=1`; Compose still waits for health checks and the same seed runs. This is intended for local iteration and validation where the expected project-tagged images already exist.
- `./scripts/fleet-demo.sh seed` repeats that deterministic seed explicitly when needed.
- `./scripts/fleet-demo.sh smoke` checks gateway health, both API health endpoints, and both studio routes. `./scripts/fleet-demo.sh e2e` runs the full gateway and cross-repo chain suite while the stack is up. It checks the Spatial → Surface → Contact → Shader → Motion → Twin → Reflex → Shield → Verify chain, persisted lineage and Lumen bundle/CAS recovery after API restart, blocked behavior, meaning-review idempotency, and desktop/mobile light/dark routes.
- Meaning Review is posted to `/sightline-api/v1/runs/{run_id}/meaning-review` with a bearer token, an exact `bundle_sha256`, claim ID, decision, rationale, and `Idempotency-Key`. Successful approval appends a digest-addressed receipt; it never edits the original Evidence Bundle. The run detail route exposes the review history. A passing decision is rejected if the claim's grounding, C2PA provenance, or any ancestor gate fails.
- Stop with `./scripts/fleet-demo.sh down`; this preserves the `postgres-data`, `sightline-cas`, and `lumen-cas` named volumes.
- To delete those volumes and return to a clean seeded state, run `./scripts/fleet-demo.sh reset --yes`. The confirmation flag is required because this erases local database and both CAS contents. Lumen's five golden scene metadata records are seeded into PostgreSQL; registered asset bytes and interop bundles/idempotency records are durable there and in its CAS.
- For isolated reset validation or a second local fleet, set both `FLEET_COMPOSE_PROJECT` and `FLEET_STUDIO_PORT` (for example, `FLEET_COMPOSE_PROJECT=fleet-sandbox FLEET_STUDIO_PORT=13000 ./scripts/fleet-demo.sh up`). The `reset --yes` command then removes only that project's volumes, and the script targets the matching port automatically. `FLEET_SKIP_BUILD=1` can reuse its existing project-tagged images during reset.
- Sightline and Lumen default to local CAS. For S3 or R2, set the corresponding `SIGHTLINE_CAS_BACKEND=s3` / `LUMEN_CAS_BACKEND=s3`, bucket variables, and optionally each service's prefix, endpoint, and region. Configure AWS SDK credentials in the runtime environment; default Compose deliberately does not forward host credentials. Both API images include optional boto3 adapters, and reads recompute content SHA-256. Use short-lived IAM/workload identity or scoped credentials plus bucket policies that deny unauthorized writes/deletes; adapters alone do not provide bucket-level retention or tenant isolation.
- Run `FLEET_COMPOSE_PROJECT=fleet-gate-check FLEET_STUDIO_PORT=14000 FLEET_COMPOSE_BASE_URL=http://127.0.0.1:14000 ./scripts/fleet-gate-matrix.sh` to inject each Lumen mock-worker gate fault (Surface, Contact, Shader, Motion, Twin) in turn and verify the real HTTP handoff, blocked child, Reflex `SAFE_HOLD`, and draft-only Verify claims. The script recreates only the selected project's Lumen API between cases and restores nominal operation on exit. The one-shot fault seam is not exposed as an API operation and must remain unset outside integration testing.
- `docker compose down -v` has the same destructive effect as reset's first step. Use it only when you intend to erase local database and CAS state.

The gateway provides a single entry point, while the two product apps retain separate bundles, routes, APIs, and deployment boundaries. The UI is a portal with side-by-side studios. The deterministic local flow uses a bearer service token between the APIs, PostgreSQL-backed Lumen interop storage, and local Sightline CAS. Its Compose token and database password are demo-only; this network is not a production deployment. See [UNIFIED-FLEET-NORTH-STAR.md](UNIFIED-FLEET-NORTH-STAR.md) and [ADR-005](../ADRs/ADR-005-unified-fleet-contracts.md).

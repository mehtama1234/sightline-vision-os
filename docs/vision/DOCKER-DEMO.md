# Local Fleet Demo

The Compose file composes two independently versioned services and their web apps. The only public port is the gateway at `http://localhost:3000`; `/vision/` opens Sightline and `/graphics/` opens Lumen. API routes and WebSockets are proxied through the same origin. PostgreSQL 16 with pgvector stores Sightline metadata and the Lumen interop bundle/idempotency tables, while source blobs live in the `sightline-cas` volume. Both workers use deterministic mock mode.

## First checkout

Place the three repositories beside one another under the same parent directory:

```sh
git clone https://github.com/mehtama1234/sightline-vision-os.git
git clone https://github.com/mehtama1234/lumen-graphics-os.git
git clone https://github.com/mehtama1234/signal-desk-ui.git
cd sightline-vision-os
docker compose up --build
```

The web builds fetch Signal Desk UI from the immutable commit pinned in each app's package manifest and lockfile. No GPU, model download, paid API key, or external inference service is used. The local PostgreSQL password and default `LUMEN_INTEROP_TOKEN` in Compose are for development only; set a private value in the shell for local use and inject managed, rotated secrets plus TLS in any deployed environment.

## Operations

- Open `http://localhost:3000/` for the fleet landing page.
- Check `http://localhost:3000/healthz` for the gateway; each API exposes `/v1/health` through its proxied prefix.
- Stop with `docker compose down`. Use `docker compose down -v` only when you intend to erase the local database and CAS volume.
- Run the full gateway and cross-repo chain check with `npx playwright test --config playwright.compose.config.ts` while the stack is up. It posts a deterministic Spatial bundle through Surface, Contact, Shader, Motion, Twin, Reflex, Shield, and Verify; checks persisted lineage and blocked-fault behavior; then checks both studios at desktop/mobile sizes in light/dark themes.

The gateway provides a single entry point, while the two product apps retain separate bundles, routes, APIs, and deployment boundaries. The UI is a portal with side-by-side studios. The local Evidence Bundle route demonstrates nominal deterministic lineage; it is intended for the trusted Compose network pending interop authentication and durable Lumen-side storage. See [UNIFIED-FLEET-NORTH-STAR.md](UNIFIED-FLEET-NORTH-STAR.md) and [ADR-005](../ADRs/ADR-005-unified-fleet-contracts.md).

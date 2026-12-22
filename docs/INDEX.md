# Documentation Index — Sightline Vision OS (`sightline-vision-os`)

Single entry point for engineers, operators, and AI agents building or deploying **Sightline Vision OS** (7 verification tools, 361 automated tests).

## Enterprise & Architecture Documents (`docs/`)
| File | Audience | Scope |
| :--- | :--- | :--- |
| [`ENTERPRISE_PRODUCTION_BLUEPRINT.md`](ENTERPRISE_PRODUCTION_BLUEPRINT.md) | Platform engineers & security reviewers | Hosted FastAPI gateway, 5 ms cached fast path vs async worker queue, PostgreSQL state, OIDC/SAML SSO, RBAC, and chained tamper-proof receipts |

## Web Application & Verification Commands (`apps/web/`)
- **Conference Suite Route:** `/conference` ([`apps/web/src/pages/ConferencePage.tsx`](../apps/web/src/pages/ConferencePage.tsx)) — 12-Slide Keynote, 6-Chapter Plain-Language Whitepaper, 10-Unit Course, and Themes & Trends Atlas (`8 · 65 · 236`).
- **Verify Types & Production Build:** `cd apps/web && npx tsc --noEmit && npm run build` (initial JS budget `< 150 kB`).

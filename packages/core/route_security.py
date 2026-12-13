"""Fail-closed capability classification for externally reachable Sightline routes."""

from __future__ import annotations

import re


def required_route_capability(method: str, path: str, *, scope_type: str = "http") -> str | None:
    """Return the server-side capability for a route, or None for public/CORS traffic.

    Unknown API routes are deliberately assigned an unclassified capability so a
    normal service principal cannot access a newly added endpoint by accident.
    """
    normalized_method = method.upper()
    if normalized_method == "OPTIONS":
        return None
    if scope_type == "http" and normalized_method == "GET" and (
        path == "/v1/health" or re.fullmatch(r"/v1/research/trace/[^/]+", path)
    ):
        return None
    if not path.startswith(("/v1/", "/v2/")):
        return None

    if path == "/v1/internal/gpu/jobs":
        if normalized_method == "POST":
            return "gpu:jobs:submit"
        if normalized_method == "GET":
            return "gpu:jobs:read"
        return "gpu:jobs:unclassified"
    if path == "/v1/internal/gpu/jobs/claim":
        return "gpu:jobs:claim" if normalized_method == "POST" else "gpu:jobs:unclassified"
    if re.fullmatch(r"/v1/internal/gpu/jobs/[^/]+", path):
        if normalized_method == "DELETE":
            return "gpu:jobs:cancel"
        if normalized_method == "GET":
            return "gpu:jobs:read"
        return "gpu:jobs:unclassified"
    if re.fullmatch(r"/v1/internal/gpu/jobs/[^/]+/events", path):
        return "gpu:jobs:read" if normalized_method == "GET" else "gpu:jobs:unclassified"
    if re.fullmatch(r"/v1/internal/gpu/jobs/[^/]+/(finish|lease/check)", path):
        return "gpu:jobs:execute" if normalized_method == "POST" else "gpu:jobs:unclassified"

    if path in {"/v1/assets", "/v1/assets/upload"}:
        return "assets:write" if normalized_method == "POST" else "api:unclassified"
    if path == "/v1/runs" or re.fullmatch(r"/v1/runs/[^/]+", path):
        return "runs:read" if normalized_method == "GET" else "api:unclassified"
    if re.fullmatch(r"/v1/runs/[^/]+/meaning-review", path):
        return "meaning_review:decide" if normalized_method == "POST" else "api:unclassified"
    if path in {"/v1/learning/consents", "/v2/learning/consents"}:
        return "learning:consent" if normalized_method == "POST" else "api:unclassified"
    if re.fullmatch(r"/v[12]/learning/consents/[^/]+", path):
        return "learning:consent" if normalized_method == "GET" else "api:unclassified"
    if re.fullmatch(r"/v[12]/learning/consents/[^/]+/revoke", path):
        return "learning:consent" if normalized_method == "POST" else "api:unclassified"
    if re.fullmatch(r"/v[12]/learning/datasets/[^/]+/revisions", path):
        if normalized_method == "POST":
            return (
                "learning:dataset:admit"
                if path.startswith("/v2/")
                else "api:unclassified"
            )
        if normalized_method == "GET":
            return "learning:dataset:read"
        return "api:unclassified"
    if path in {"/v1/learning/evaluations", "/v2/learning/evaluations"}:
        return "learning:evaluation:record" if normalized_method == "POST" else "api:unclassified"
    if re.fullmatch(r"/v[12]/learning/evaluations/[^/]+", path):
        return "learning:evaluation:read" if normalized_method == "GET" else "api:unclassified"
    if path == "/v1/spatial/derive-pixel-grid":
        return "spatial:derive" if normalized_method == "POST" else "api:unclassified"
    if path == "/v1/spatial/skill-bank":
        return "product:spatial:execute" if normalized_method == "GET" else "api:unclassified"
    product_capabilities = {
        "/v1/spatial/reconstruct": "product:spatial:execute",
        "/v1/spatial/agentic-search": "product:spatial:execute",
        "/v1/spatial/stream-chunk": "product:spatial:execute",
        "/v1/spatial/adaptive-route": "product:spatial:execute",
        "/v1/reflex/distill-safehold": "product:reflex:execute",
        "/v1/studio/generate": "product:studio:execute",
        "/v1/verify/query": "product:verify:execute",
        "/v1/edge/tta-heartbeat": "product:edge:execute",
        "/v1/shield/inspect": "product:shield:execute",
        "/v1/atlas/analyze": "product:atlas:execute",
        "/v1/atlas/analyze-change": "product:atlas:execute",
        "/v1/flywheel/chain": "product:flywheel:execute",
        "/v1/flywheel/graphics-chain": "product:flywheel:execute",
    }
    if path in product_capabilities:
        return product_capabilities[path] if normalized_method == "POST" else "api:unclassified"
    if scope_type == "websocket" and normalized_method == "" and path == "/v1/reflex/stream":
        return "reflex:stream"
    if scope_type == "websocket" and normalized_method == "" and path == "/v1/spatial/stream":
        return "spatial:stream"
    return "api:unclassified"

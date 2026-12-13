"""Route capability classification defaults new API paths to closed access."""

from packages.core.route_security import required_route_capability


def test_public_routes_and_preflight_are_explicit_exceptions() -> None:
    assert required_route_capability("GET", "/v1/health") is None
    assert required_route_capability("GET", "/v1/research/trace/spatial") is None
    assert required_route_capability("OPTIONS", "/v1/runs") is None
    assert required_route_capability("POST", "/v1/health") == "api:unclassified"


def test_sensitive_routes_map_to_narrow_capabilities() -> None:
    assert required_route_capability("POST", "/v1/assets/upload") == "assets:write"
    assert required_route_capability("GET", "/v1/runs/run-123") == "runs:read"
    assert (
        required_route_capability("POST", "/v1/spatial/agentic-search")
        == "product:spatial:execute"
    )
    assert (
        required_route_capability("POST", "/v1/reflex/distill-safehold")
        == "product:reflex:execute"
    )
    assert required_route_capability("POST", "/v1/learning/consents") == "learning:consent"
    assert required_route_capability("POST", "/v2/learning/consents") == "learning:consent"
    assert required_route_capability(
        "POST", "/v1/learning/datasets/set-1/revisions"
    ) == "api:unclassified"
    assert required_route_capability(
        "POST", "/v2/learning/datasets/set-1/revisions"
    ) == "learning:dataset:admit"
    assert required_route_capability("POST", "/v2/unregistered/private") == "api:unclassified"
    assert required_route_capability(
        "GET", "/v1/learning/datasets/set-1/revisions"
    ) == "learning:dataset:read"
    assert required_route_capability("POST", "/v1/learning/evaluations") == "learning:evaluation:record"
    assert required_route_capability("POST", "/v2/learning/evaluations") == "learning:evaluation:record"
    assert required_route_capability(
        "GET", "/v1/learning/evaluations/eval-1"
    ) == "learning:evaluation:read"
    assert required_route_capability(
        "GET", "/v2/learning/evaluations/eval-1"
    ) == "learning:evaluation:read"
    assert required_route_capability("GET", "/v1/learning/consents/consent-1") == "learning:consent"
    assert required_route_capability("GET", "/v2/learning/consents/consent-1") == "learning:consent"
    assert (
        required_route_capability("POST", "/v1/learning/consents/consent-1/revoke")
        == "learning:consent"
    )
    assert (
        required_route_capability("POST", "/v2/learning/consents/consent-1/revoke")
        == "learning:consent"
    )
    assert (
        required_route_capability("DELETE", "/v1/learning/consents/consent-1/revoke")
        == "api:unclassified"
    )
    assert (
        required_route_capability("POST", "/v1/runs/run-123/meaning-review")
        == "meaning_review:decide"
    )
    assert (
        required_route_capability("POST", "/v1/internal/gpu/jobs/claim")
        == "gpu:jobs:claim"
    )
    assert (
        required_route_capability("GET", "/v1/internal/gpu/jobs/claim")
        == "gpu:jobs:unclassified"
    )
    assert (
        required_route_capability("POST", "/v1/spatial/stream-chunk")
        == "product:spatial:execute"
    )
    assert required_route_capability("GET", "/v1/spatial/stream-chunk") == "api:unclassified"
    assert (
        required_route_capability("POST", "/v1/spatial/adaptive-route")
        == "product:spatial:execute"
    )
    assert required_route_capability("GET", "/v1/spatial/adaptive-route") == "api:unclassified"
    assert (
        required_route_capability("GET", "/v1/spatial/skill-bank")
        == "product:spatial:execute"
    )
    assert required_route_capability("POST", "/v1/spatial/skill-bank") == "api:unclassified"
    assert (
        required_route_capability("", "/v1/reflex/stream", scope_type="websocket")
        == "reflex:stream"
    )
    assert (
        required_route_capability("", "/v1/spatial/stream", scope_type="websocket")
        == "spatial:stream"
    )


def test_unknown_api_route_fails_closed() -> None:
    assert required_route_capability("POST", "/v1/new-product/execute") == "api:unclassified"

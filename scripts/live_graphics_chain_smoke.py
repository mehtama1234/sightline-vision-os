"""Exercise the checked-out Sightline API through its live Lumen HTTP boundary.

Start both APIs in deterministic mock mode first. This writes one calibration
asset and one graphics-chain run to their configured local stores.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import secrets
import struct
from typing import Any

import httpx

PRODUCTS = [
    "spatial",
    "surface",
    "contact",
    "shader",
    "motion",
    "twin",
    "reflex",
    "shield",
    "verify",
]
LUMEN_PRODUCTS = {"surface", "contact", "shader", "motion", "twin"}


def sha256_f64(values: list[float]) -> str:
    return hashlib.sha256(struct.pack(f"<{len(values)}d", *values)).hexdigest()


def make_contract(source_sha256: str, calibration_sha256: str) -> dict[str, Any]:
    transform = [1.0 if index in (0, 5, 10, 15) else 0.0 for index in range(16)]
    pixel_transform = [1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0]
    return {
        "contract_version": "fleet-spatial-v2",
        "source_asset_sha256": source_sha256,
        "pixel_dimensions": [1920, 1080],
        "frame_id": "capture/camera-01",
        "task_frame_id": "robot/base",
        "up_axis": "Z",
        "handedness": "right",
        "meters_per_unit": 1.0,
        "transform_to_task_frame": {
            "encoding": "4x4-row-major-f64-le",
            "matrix": transform,
            "sha256": sha256_f64(transform),
            "direction": "source_to_task",
        },
        "calibration_id": f"cal-live-{secrets.token_hex(6)}",
        "calibration_uncertainty_m": 0.001,
        "calibration_valid_until_utc": "2099-01-01T00:00:00Z",
        "capture_timestamp_value": 0,
        "capture_timestamp_unit": "ms",
        "clock_domain": "device_monotonic",
        "clock_id": "camera-01-monotonic",
        "synchronization_uncertainty_ms": 0.25,
        "calibration_evidence_sha256": calibration_sha256,
        "pixel_grid_provenance": {
            "grid_asset_sha256": source_sha256,
            "grid_pixel_dimensions": [1920, 1080],
            "grid_to_capture_pixel": {
                "encoding": "3x3-row-major-f64-le",
                "matrix": pixel_transform,
                "sha256": sha256_f64(pixel_transform),
                "direction": "grid_to_capture_pixel",
            },
        },
    }


def run(
    base_url: str,
    expected_gate: str,
    lumen_base_url: str | None = None,
    expected_failed_product: str | None = None,
) -> dict[str, Any]:
    if expected_failed_product is not None:
        if expected_gate != "SAFE_HOLD":
            raise ValueError("An expected failed product requires expected_gate=SAFE_HOLD.")
        if expected_failed_product not in LUMEN_PRODUCTS:
            raise ValueError("Expected failed product must name one of the five Lumen stages.")
    base_url = base_url.rstrip("/")
    source_sha256 = hashlib.sha256(secrets.token_bytes(32)).hexdigest()
    with httpx.Client(timeout=60.0, trust_env=False) as client:
        health = client.get(f"{base_url}/v1/health")
        health.raise_for_status()
        calibration = client.post(
            f"{base_url}/v1/assets/upload",
            files={
                "file": (
                    "camera-calibration.json",
                    json.dumps({"camera": "camera-01", "run": secrets.token_hex(8)}),
                    "application/json",
                )
            },
            data={"media_type": "calibration"},
        )
        calibration.raise_for_status()
        response = client.post(
            f"{base_url}/v1/flywheel/graphics-chain",
            json={
                "asset_sha256": source_sha256,
                "view_count": 24,
                "spatial_contract": make_contract(
                    source_sha256,
                    calibration.json()["payload_sha256"],
                ),
            },
        )
        response.raise_for_status()

    chain = response.json()
    steps = chain["steps"]
    if chain["lineage_verified"] is not True or len(chain["bundle_sha256_chain"]) != 9:
        raise AssertionError("The graphics chain did not return verified nine-bundle lineage.")
    if [step["product"] for step in steps] != PRODUCTS:
        raise AssertionError("The graphics chain returned an unexpected product sequence.")
    if chain["gate_status"] != expected_gate:
        raise AssertionError(
            f"Expected chain gate {expected_gate}, received {chain['gate_status']}."
        )

    by_product = {step["product"]: step for step in steps}
    verify_bundle = by_product["verify"]["evidence_bundle"]
    if verify_bundle["review_status"] != "draft_awaiting_meaning_review":
        raise AssertionError("Automated Verify output escaped the human review lock.")
    if verify_bundle["claims_allowed"] or any(
        claim["claims_allowed"] for claim in verify_bundle["grounded_claims"]
    ):
        raise AssertionError("Automated Verify claims were allowed without human review.")

    failed_lumen_products = sorted(
        name for name in LUMEN_PRODUCTS if by_product[name]["gate_status"] != "PASS"
    )
    if expected_gate == "PASS":
        if any(step["gate_status"] != "PASS" for step in steps):
            raise AssertionError("A nominal graphics chain contains a non-passing stage.")
    else:
        if not failed_lumen_products:
            raise AssertionError("Expected an injected Lumen gate breach, but all Lumen gates passed.")
        if expected_failed_product is not None and failed_lumen_products != [expected_failed_product]:
            raise AssertionError(
                f"Expected only {expected_failed_product} to fail; observed {failed_lumen_products}."
            )
        if by_product["reflex"]["gate_status"] != "SAFE_HOLD":
            raise AssertionError("A Lumen gate breach did not propagate to Reflex SAFE_HOLD.")

    persisted_lumen_bundles: int | None = None
    if lumen_base_url is not None:
        token = os.environ.get("LUMEN_INTEROP_TOKEN", "").strip()
        if not token:
            raise RuntimeError("Set LUMEN_INTEROP_TOKEN to verify persisted Lumen bundles.")
        lumen_base_url = lumen_base_url.rstrip("/")
        persisted_lumen_bundles = 0
        with httpx.Client(timeout=30.0, trust_env=False) as lumen_client:
            for step in steps:
                if step["product"] not in LUMEN_PRODUCTS:
                    continue
                retrieved = lumen_client.get(
                    f"{lumen_base_url}/v1/interop/evidence-bundles/{step['bundle_sha256']}",
                    headers={"Authorization": f"Bearer {token}"},
                )
                retrieved.raise_for_status()
                if retrieved.json() != step["evidence_bundle"]:
                    raise AssertionError(
                        f"Persisted Lumen bundle for {step['product']} differs from the chain response."
                    )
                persisted_lumen_bundles += 1
        if persisted_lumen_bundles != len(LUMEN_PRODUCTS):
            raise AssertionError("The live Lumen API did not return every persisted gate bundle.")

    return {
        "chain_gate": chain["gate_status"],
        "lineage_verified": chain["lineage_verified"],
        "products": [step["product"] for step in steps],
        "bundle_count": len(chain["bundle_sha256_chain"]),
        "failed_lumen_products": failed_lumen_products,
        "reflex_gate": by_product["reflex"]["gate_status"],
        "verify_claims_allowed": verify_bundle["claims_allowed"],
        "verify_claim_count": len(verify_bundle["grounded_claims"]),
        "persisted_lumen_bundle_count": persisted_lumen_bundles,
    }


def run_lumen_outage(base_url: str) -> dict[str, Any]:
    """Prove Sightline remains healthy and fails closed when Lumen is unavailable."""
    base_url = base_url.rstrip("/")
    source_sha256 = hashlib.sha256(secrets.token_bytes(32)).hexdigest()
    with httpx.Client(timeout=30.0, trust_env=False) as client:
        before = client.get(f"{base_url}/v1/health")
        before.raise_for_status()
        calibration = client.post(
            f"{base_url}/v1/assets/upload",
            files={
                "file": (
                    "camera-calibration.json",
                    json.dumps({"camera": "camera-01", "run": secrets.token_hex(8)}),
                    "application/json",
                )
            },
            data={"media_type": "calibration"},
        )
        calibration.raise_for_status()
        response = client.post(
            f"{base_url}/v1/flywheel/graphics-chain",
            json={
                "asset_sha256": source_sha256,
                "view_count": 24,
                "spatial_contract": make_contract(
                    source_sha256,
                    calibration.json()["payload_sha256"],
                ),
            },
        )
        if response.status_code != 502:
            raise AssertionError(
                f"Expected a fail-closed 502 when Lumen is unavailable, got {response.status_code}."
            )
        try:
            detail = response.json().get("detail")
        except ValueError as exc:
            raise AssertionError("Unavailable Lumen produced a non-JSON error response.") from exc
        if detail != "Lumen graphics handoff failed.":
            raise AssertionError("Unavailable Lumen error response was not sanitized and generic.")
        after = client.get(f"{base_url}/v1/health")
        after.raise_for_status()

    if before.json().get("status") != "ok" or after.json().get("status") != "ok":
        raise AssertionError("Sightline health did not remain OK across the Lumen outage.")
    return {
        "sightline_health_before": before.json()["status"],
        "lumen_handoff_status": response.status_code,
        "error_sanitized": True,
        "sightline_health_after": after.json()["status"],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", required=True, help="Sightline API base URL.")
    parser.add_argument("--expected-gate", choices=("PASS", "SAFE_HOLD"), default="PASS")
    parser.add_argument(
        "--expect-lumen-outage",
        action="store_true",
        help="Verify generic 502 handling and Sightline health while Lumen is stopped.",
    )
    parser.add_argument(
        "--expected-failed-product",
        choices=sorted(LUMEN_PRODUCTS),
        help="Require exactly this Lumen stage to fail; valid only with --expected-gate SAFE_HOLD.",
    )
    parser.add_argument(
        "--lumen-base-url",
        help="Optional direct Lumen API base URL for authenticated evidence retrieval checks.",
    )
    args = parser.parse_args()
    if args.expect_lumen_outage:
        print(json.dumps(run_lumen_outage(args.base_url), sort_keys=True))
        return
    print(
        json.dumps(
            run(
                args.base_url,
                args.expected_gate,
                args.lumen_base_url,
                args.expected_failed_product,
            ),
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()

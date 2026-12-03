"""Shared deterministic fixtures for spatial-contract API and pipeline tests."""

from __future__ import annotations

import hashlib
import struct
from datetime import UTC, datetime, timedelta
from typing import Any


def valid_spatial_contract(
    asset_sha256: str, *, valid_for_seconds: int | None = None
) -> dict[str, Any]:
    matrix = [
        1.0,
        0.0,
        0.0,
        0.0,
        0.0,
        1.0,
        0.0,
        0.0,
        0.0,
        0.0,
        1.0,
        0.0,
        0.0,
        0.0,
        0.0,
        1.0,
    ]
    return {
        "contract_version": "fleet-spatial-v1",
        "source_asset_sha256": asset_sha256,
        "pixel_dimensions": [1920, 1080],
        "frame_id": "capture/camera-01",
        "task_frame_id": "robot/base",
        "up_axis": "Z",
        "handedness": "right",
        "meters_per_unit": 1.0,
        "transform_to_task_frame": {
            "encoding": "4x4-row-major-f64-le",
            "matrix": matrix,
            "sha256": hashlib.sha256(struct.pack("<16d", *matrix)).hexdigest(),
            "direction": "source_to_task",
        },
        "calibration_id": "cal-test-01",
        "calibration_uncertainty_m": 0.001,
        "calibration_valid_until_utc": (
            "2099-01-01T00:00:00Z"
            if valid_for_seconds is None
            else (datetime.now(UTC) + timedelta(seconds=valid_for_seconds)).isoformat()
        ),
        "capture_timestamp_value": 0.0,
        "capture_timestamp_unit": "ms",
        "clock_domain": "device_monotonic",
        "clock_id": "camera-01-monotonic",
        "synchronization_uncertainty_ms": 0.25,
    }


def spatial_transform_digest(matrix: list[float]) -> str:
    return hashlib.sha256(struct.pack("<16d", *matrix)).hexdigest()

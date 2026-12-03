# Fleet Coordinate and Unit Contract

**Status:** `fleet-spatial-v1` is enforced by Sightline Spatial and independently validated by Lumen interop. Adoption tests cover missing/expired calibration and tampered transforms; production calibration provenance and image-grid transforms remain open.
**Version:** `fleet-spatial-v1`
**Schema SHA-256:** `73ffa4743e2bbbf6e534d56600ae3a1811357bc7828e8b7212796e3ac041c2ba` (same bytes in both service repos)

## Rule

No coordinate or physical measurement crosses a service boundary as an unlabeled number. Each spatial payload identifies its reference frame, units, axis convention, transform, and source calibration. Unknown or inconsistent metadata blocks grounded claims and robot action; consumers must not infer a frame from a renderer default.

## Image evidence

- `bbox_norm` is `[x_min, y_min, x_max, y_max]`, each coordinate in `[0,1]`.
- Origin is the top-left of the exact hashed image; x increases right and y increases down.
- The evidence must carry the source image digest and pixel dimensions. Cropping, resizing, rotation, or undistortion creates a new derived asset digest and an explicit transform back to the source image grid.
- Pixel-valued errors identify their image/grid reference and the source dimensions used to measure them.

## World and scene geometry

- Every scene declares a stable `frame_id`, `up_axis`, `handedness`, `meters_per_unit`, and a transform from its source frame to the fleet task frame.
- OpenUSD layer metadata (`upAxis`, `metersPerUnit`) is read and preserved. Never assume an absent value is equivalent to an explicit fleet convention.
- Frame transforms are versioned, ordered, and hashed with the scene evidence. Consumers record whether the transform is source→fleet or fleet→source; composition order is not implicit.
- Contact and motion gates report their native units in field names and metadata. For example, penetration is mm, foot skate is mm/s, and time is ms. Conversion to scene units uses the declared meters-per-unit and records the conversion version.
- Calibration uncertainty and validity intervals travel with the transform. Out-of-date calibration or a transform that cannot be composed blocks the chain.

## Time and synchronization

- Every capture timestamp states its clock domain, unit, and clock ID; device monotonic time is distinct from wall-clock UTC.
- Multi-camera or sensor fusion records a synchronization uncertainty bound and calibration version. A missing bound cannot silently become zero.
- Reflex cadence is 50 Hz (20 ms tick). Gate measurements state their measurement window and clock source.

## Required bundle extension (proposed)

```json
{
  "spatial_contract": {
    "contract_version": "fleet-spatial-v1",
    "source_asset_sha256": "<sha256>",
    "pixel_dimensions": [1920, 1080],
    "frame_id": "capture/camera-01",
    "task_frame_id": "robot/base",
    "up_axis": "Z",
    "handedness": "right",
    "meters_per_unit": 1.0,
    "transform_to_task_frame": {"encoding": "4x4-row-major-f64-le", "matrix": ["16 float64 values"], "sha256": "<sha256>", "direction": "source_to_task"},
    "calibration_id": "cal-<immutable-id>",
    "calibration_uncertainty_m": 0.001,
    "calibration_valid_until_utc": "<RFC3339 timestamp>",
    "capture_timestamp_value": 1234.5,
    "capture_timestamp_unit": "ms",
    "clock_domain": "device_monotonic",
    "clock_id": "camera-01-monotonic",
    "synchronization_uncertainty_ms": 0.25
  }
}
```

The typed schema is `specs/contracts/fleet-spatial-v1.schema.json` in both services; each copy must stay byte-identical. Transform digest is SHA-256 over 16 little-endian float64 values in row-major order. Sightline validates schema, asset binding, invertibility, transform digest, and calibration expiry before signing; missing/expired calibration cannot receive metric `PASS`. Lumen independently checks schema, asset binding, transform digest, invertibility, and expiry before graphics work. Review this contract against OpenUSD and robotics adapters before declaring it stable.

## Adoption tests

1. Round-trip pixel boxes through crop/resize/rotation transforms and recover source coordinates within a declared tolerance.
2. Convert a known scene length through OpenUSD units to meters, mm contact metrics, and robot frame without scale drift.
3. Reject absent frame IDs, unknown axis values, singular transforms, expired calibration, and timestamp clock-domain mismatch.
4. Verify transform digests and assert that any metadata or matrix change invalidates the Evidence Bundle digest.

# Fleet Coordinate and Unit Contract

**Status:** Draft; payload producers and consumers must adopt this before action-grade interop.  
**Version:** `fleet-spatial-v1`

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

- Every timestamp states its clock domain and unit; device monotonic time is distinct from wall-clock UTC.
- Multi-camera or sensor fusion records synchronization offset, uncertainty, and calibration version. A missing or expired synchronization bound cannot silently become zero.
- Reflex cadence is 50 Hz (20 ms tick). Gate measurements state their measurement window and clock source.

## Required bundle extension (proposed)

```json
{
  "spatial_contract": {
    "contract_version": "fleet-spatial-v1",
    "source_asset_sha256": "<sha256>",
    "pixel_dimensions": [1920, 1080],
    "frame_id": "capture/camera-01",
    "up_axis": "Z",
    "handedness": "right",
    "meters_per_unit": 1.0,
    "transform_to_task_frame": {"encoding": "4x4-row-major-f64", "sha256": "<sha256>"},
    "calibration_id": "cal-<immutable-id>",
    "calibration_valid_until_utc": "<RFC3339 timestamp>"
  }
}
```

The concrete schema must replace illustrative placeholders with typed JSON Schema fields, numeric constraints, and a transform byte encoding. The matrix bytes themselves are content-addressed; the digest and canonical serialization are included in the Evidence Bundle. Review this contract against OpenUSD and robotics adapters before declaring it stable.

## Adoption tests

1. Round-trip pixel boxes through crop/resize/rotation transforms and recover source coordinates within a declared tolerance.
2. Convert a known scene length through OpenUSD units to meters, mm contact metrics, and robot frame without scale drift.
3. Reject absent frame IDs, unknown axis values, singular transforms, expired calibration, and timestamp clock-domain mismatch.
4. Verify transform digests and assert that any metadata or matrix change invalidates the Evidence Bundle digest.

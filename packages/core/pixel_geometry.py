"""Map normalized evidence regions through the pinned fleet pixel-grid transform."""

from __future__ import annotations

import math
from collections.abc import Sequence


def derive_grid_to_capture_affine(
    *,
    capture_pixel_dimensions: Sequence[int],
    crop_xyxy: Sequence[int],
    resized_pixel_dimensions: Sequence[int],
    clockwise_quarter_turns: int = 0,
) -> tuple[tuple[int, int], list[float]]:
    """Derive output-grid dimensions and its pixel-edge map to the source capture.

    This models the adapter's explicit sequence: integer crop, resize, then zero to
    three clockwise quarter turns. The result is suitable for a v2 contract; it is
    not a substitute for recording a different or more complex image operation.
    """
    capture_width, capture_height = _dimensions(capture_pixel_dimensions, "capture_pixel_dimensions")
    resized_width, resized_height = _dimensions(resized_pixel_dimensions, "resized_pixel_dimensions")
    if len(crop_xyxy) != 4 or any(type(value) is not int for value in crop_xyxy):
        raise ValueError("crop_xyxy must contain four integer pixel-edge coordinates")
    left, top, right, bottom = crop_xyxy
    if not (0 <= left < right <= capture_width and 0 <= top < bottom <= capture_height):
        raise ValueError("crop_xyxy must be a non-empty region inside the capture")
    if type(clockwise_quarter_turns) is not int or clockwise_quarter_turns not in (0, 1, 2, 3):
        raise ValueError("clockwise_quarter_turns must be an integer from 0 through 3")

    scale_x = (right - left) / resized_width
    scale_y = (bottom - top) / resized_height
    if clockwise_quarter_turns == 0:
        dimensions = (resized_width, resized_height)
        matrix = [scale_x, 0.0, float(left), 0.0, scale_y, float(top), 0.0, 0.0, 1.0]
    elif clockwise_quarter_turns == 1:
        dimensions = (resized_height, resized_width)
        matrix = [0.0, scale_x, float(left), -scale_y, 0.0, float(bottom), 0.0, 0.0, 1.0]
    elif clockwise_quarter_turns == 2:
        dimensions = (resized_width, resized_height)
        matrix = [-scale_x, 0.0, float(right), 0.0, -scale_y, float(bottom), 0.0, 0.0, 1.0]
    else:
        dimensions = (resized_height, resized_width)
        matrix = [0.0, -scale_x, float(right), scale_y, 0.0, float(top), 0.0, 0.0, 1.0]
    return dimensions, matrix


def map_normalized_bbox_to_capture(
    bbox_norm: Sequence[float],
    *,
    grid_pixel_dimensions: Sequence[int],
    capture_pixel_dimensions: Sequence[int],
    grid_to_capture_matrix: Sequence[float],
) -> list[float]:
    """Map a normalized grid bbox to a normalized capture bbox using pixel-edge coordinates.

    The affine matrix is row-major and maps continuous pixel-edge positions from the
    processed grid to the original capture grid. Rotations and reflections are handled
    by mapping all four corners and taking their axis-aligned envelope.
    """
    if len(bbox_norm) != 4 or any(
        not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value)
        for value in bbox_norm
    ):
        raise ValueError("bbox_norm must contain four finite numbers")
    x0, y0, x1, y1 = bbox_norm
    if not (0.0 <= x0 < x1 <= 1.0 and 0.0 <= y0 < y1 <= 1.0):
        raise ValueError("bbox_norm must be ordered and bounded in [0, 1]")
    grid_width, grid_height = _dimensions(grid_pixel_dimensions, "grid_pixel_dimensions")
    capture_width, capture_height = _dimensions(capture_pixel_dimensions, "capture_pixel_dimensions")
    if len(grid_to_capture_matrix) != 9 or any(
        not isinstance(value, (int, float))
        or isinstance(value, bool)
        or not math.isfinite(value)
        for value in grid_to_capture_matrix
    ):
        raise ValueError("grid_to_capture_matrix must contain nine finite numbers")
    a, b, c, d, e, f, g, h, i = grid_to_capture_matrix
    if any(abs(actual - expected) > 1e-9 for actual, expected in ((g, 0.0), (h, 0.0), (i, 1.0))):
        raise ValueError("grid_to_capture_matrix must be affine with final row [0, 0, 1]")
    if abs(a * e - b * d) < 1e-12:
        raise ValueError("grid_to_capture_matrix must be invertible")

    grid_corners = (
        (x0 * grid_width, y0 * grid_height),
        (x1 * grid_width, y0 * grid_height),
        (x1 * grid_width, y1 * grid_height),
        (x0 * grid_width, y1 * grid_height),
    )
    capture_corners = [(a * x + b * y + c, d * x + e * y + f) for x, y in grid_corners]
    min_x = min(point[0] for point in capture_corners)
    max_x = max(point[0] for point in capture_corners)
    min_y = min(point[1] for point in capture_corners)
    max_y = max(point[1] for point in capture_corners)
    tolerance = 1e-7
    if (
        min_x < -tolerance
        or min_y < -tolerance
        or max_x > capture_width + tolerance
        or max_y > capture_height + tolerance
    ):
        raise ValueError("mapped bbox falls outside the source capture grid")
    return [
        max(0.0, min_x) / capture_width,
        max(0.0, min_y) / capture_height,
        min(float(capture_width), max_x) / capture_width,
        min(float(capture_height), max_y) / capture_height,
    ]


def _dimensions(dimensions: Sequence[int], name: str) -> tuple[int, int]:
    if (
        len(dimensions) != 2
        or any(type(value) is not int or value <= 0 for value in dimensions)
    ):
        raise ValueError(f"{name} must contain two positive integers")
    return dimensions[0], dimensions[1]

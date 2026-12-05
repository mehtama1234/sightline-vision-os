"""Deterministic, auditable pixel-grid derivation for spatial reconstruction inputs."""

from __future__ import annotations

import io
from dataclasses import dataclass

from PIL import Image, UnidentifiedImageError

from packages.core.pixel_geometry import derive_grid_to_capture_affine

MAX_SOURCE_PIXELS = 40_000_000
MAX_GRID_PIXELS = 16_000_000


@dataclass(frozen=True)
class DerivedPixelGrid:
    """Processed image bytes and coordinate lineage from the exact operations applied."""

    image_bytes: bytes
    capture_pixel_dimensions: tuple[int, int]
    grid_pixel_dimensions: tuple[int, int]
    grid_to_capture_matrix: list[float]


def derive_pixel_grid(
    source_bytes: bytes,
    *,
    crop_xyxy: list[int],
    resized_pixel_dimensions: list[int],
    clockwise_quarter_turns: int,
) -> DerivedPixelGrid:
    """Apply crop→resize→rotation and return a lossless PNG plus its derived affine map."""
    try:
        with Image.open(io.BytesIO(source_bytes)) as source:
            capture_dimensions = source.size
            if source.width * source.height > MAX_SOURCE_PIXELS:
                raise ValueError("source image exceeds the 40 megapixel adapter limit")
            source.load()
            image = source.convert("RGB")
    except (UnidentifiedImageError, OSError) as exc:
        raise ValueError("source asset is not a decodable image") from exc

    if len(resized_pixel_dimensions) != 2 or resized_pixel_dimensions[0] * resized_pixel_dimensions[1] > MAX_GRID_PIXELS:
        raise ValueError("derived grid exceeds the 16 megapixel adapter limit")
    output_dimensions, matrix = derive_grid_to_capture_affine(
        capture_pixel_dimensions=capture_dimensions,
        crop_xyxy=crop_xyxy,
        resized_pixel_dimensions=resized_pixel_dimensions,
        clockwise_quarter_turns=clockwise_quarter_turns,
    )
    crop_box = (crop_xyxy[0], crop_xyxy[1], crop_xyxy[2], crop_xyxy[3])
    resize_dimensions = (resized_pixel_dimensions[0], resized_pixel_dimensions[1])
    image = image.crop(crop_box).resize(resize_dimensions, Image.Resampling.LANCZOS)
    transpose = {
        1: Image.Transpose.ROTATE_270,
        2: Image.Transpose.ROTATE_180,
        3: Image.Transpose.ROTATE_90,
    }.get(clockwise_quarter_turns)
    if transpose is not None:
        image = image.transpose(transpose)
    if image.size != output_dimensions:
        raise RuntimeError("derived image dimensions do not match the operation lineage")
    output = io.BytesIO()
    image.save(output, format="PNG", optimize=False, compress_level=9)
    return DerivedPixelGrid(
        image_bytes=output.getvalue(),
        capture_pixel_dimensions=capture_dimensions,
        grid_pixel_dimensions=output_dimensions,
        grid_to_capture_matrix=matrix,
    )

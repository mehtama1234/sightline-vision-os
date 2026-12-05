from __future__ import annotations

import pytest
from PIL import Image

from packages.core.pixel_geometry import (
    derive_grid_to_capture_affine,
    map_normalized_bbox_to_capture,
)
from packages.products.spatial import image_adapter


@pytest.mark.parametrize("quarter_turns", [0, 1, 2, 3])
def test_derives_grid_transform_from_crop_resize_and_rotation(quarter_turns: int) -> None:
    output_dimensions, matrix = derive_grid_to_capture_affine(
        capture_pixel_dimensions=(1920, 1080),
        crop_xyxy=(320, 180, 1600, 900),
        resized_pixel_dimensions=(640, 360),
        clockwise_quarter_turns=quarter_turns,
    )
    expected_dimensions = (360, 640) if quarter_turns in (1, 3) else (640, 360)
    assert output_dimensions == expected_dimensions

    capture = Image.new("RGB", (1920, 1080))
    processed = capture.crop((320, 180, 1600, 900)).resize((640, 360))
    if quarter_turns:
        rotations = [Image.Transpose.ROTATE_270, Image.Transpose.ROTATE_180,
                     Image.Transpose.ROTATE_90]
        processed = processed.transpose(rotations[quarter_turns - 1])
    assert processed.size == output_dimensions
    mapped = map_normalized_bbox_to_capture(
        [0.1, 0.2, 0.4, 0.6],
        grid_pixel_dimensions=output_dimensions,
        capture_pixel_dimensions=(1920, 1080),
        grid_to_capture_matrix=matrix,
    )
    assert all(0.0 <= value <= 1.0 for value in mapped)


@pytest.mark.parametrize(
    ("crop", "turns", "message"),
    [((0, 0, 0, 12), 0, "non-empty"), ((0, 0, 10, 10), 4, "quarter_turns")],
)
def test_rejects_invalid_preprocessing_operations(
    crop: tuple[int, int, int, int], turns: int, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        derive_grid_to_capture_affine(
            capture_pixel_dimensions=(20, 20),
            crop_xyxy=crop,
            resized_pixel_dimensions=(10, 10),
            clockwise_quarter_turns=turns,
        )


def test_maps_bbox_through_real_crop_resize_and_clockwise_rotation() -> None:
    capture = Image.new("RGB", (1920, 1080), (10, 20, 30))
    cropped = capture.crop((320, 180, 1600, 900))
    resized = cropped.resize((640, 360), Image.Resampling.NEAREST)
    rotated = resized.transpose(Image.Transpose.ROTATE_270)
    assert rotated.size == (360, 640)

    # Rotated grid -> resized crop -> original capture. Pixel coordinates are edges:
    # x_capture = 320 + 2*y_grid; y_capture = 180 + 2*(360-x_grid).
    grid_to_capture = [0.0, 2.0, 320.0, -2.0, 0.0, 900.0, 0.0, 0.0, 1.0]
    actual = map_normalized_bbox_to_capture(
        [0.1, 0.2, 0.4, 0.6],
        grid_pixel_dimensions=rotated.size,
        capture_pixel_dimensions=capture.size,
        grid_to_capture_matrix=grid_to_capture,
    )
    assert actual == pytest.approx([0.3, 612 / 1080, 1088 / 1920, 828 / 1080])


def test_image_adapter_rejects_oversized_header_before_decoding(monkeypatch: pytest.MonkeyPatch) -> None:
    class OversizedImageHeader:
        size = (8_000, 6_000)
        width = 8_000
        height = 6_000

        def __enter__(self) -> OversizedImageHeader:
            return self

        def __exit__(self, *_args: object) -> None:
            return None

        def load(self) -> None:
            pytest.fail("oversized image must be rejected before pixel decode")

    monkeypatch.setattr(image_adapter.Image, "open", lambda *_args, **_kwargs: OversizedImageHeader())
    with pytest.raises(ValueError, match="40 megapixel adapter limit"):
        image_adapter.derive_pixel_grid(
            b"oversized image header",
            crop_xyxy=[0, 0, 100, 100],
            resized_pixel_dimensions=[100, 100],
            clockwise_quarter_turns=0,
        )


@pytest.mark.parametrize(
    ("bbox", "matrix", "message"),
    [
        ([0.8, 0.2, 0.1, 0.9], [1, 0, 0, 0, 1, 0, 0, 0, 1], "ordered"),
        ([0.1, 0.1, 0.9, 0.9], [0, 0, 0, 0, 0, 0, 0, 0, 1], "invertible"),
        ([0.1, 0.1, 0.9, 0.9], [1, 0, 0, 0, 1, 0, 1, 0, 1], "affine"),
    ],
)
def test_rejects_invalid_bbox_or_transform(
    bbox: list[float], matrix: list[float], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        map_normalized_bbox_to_capture(
            bbox,
            grid_pixel_dimensions=(640, 360),
            capture_pixel_dimensions=(1920, 1080),
            grid_to_capture_matrix=matrix,
        )

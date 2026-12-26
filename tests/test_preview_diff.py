from __future__ import annotations

from io import BytesIO
from pathlib import Path

from PIL import Image

from sparklvc.previews.diff import build_diff


def test_changed_pixels_are_highlighted(tmp_path: Path) -> None:
    left_path = tmp_path / "left.png"
    right_path = tmp_path / "right.png"
    Image.new("RGB", (2, 1), (10, 20, 30)).save(left_path)
    right = Image.new("RGB", (2, 1), (10, 20, 30))
    right.putpixel((0, 0), (200, 30, 40))
    right.save(right_path)

    result = build_diff(left_path, right_path)

    assert result.status == "ok"
    assert result.changed_pixels == 1
    assert result.total_pixels == 2
    overlay = Image.open(BytesIO(result.image_bytes))
    assert overlay.size == (2, 1)
    assert overlay.getpixel((0, 0))[3] > 0
    assert overlay.getpixel((1, 0))[3] == 0


def test_size_mismatch_does_not_build_an_overlay(tmp_path: Path) -> None:
    left_path = tmp_path / "left.png"
    right_path = tmp_path / "right.png"
    Image.new("RGB", (2, 1), (10, 20, 30)).save(left_path)
    Image.new("RGB", (3, 1), (10, 20, 30)).save(right_path)

    result = build_diff(left_path, right_path)

    assert result.status == "size_mismatch"
    assert result.image_bytes == b""
    assert result.changed_pixels == 0

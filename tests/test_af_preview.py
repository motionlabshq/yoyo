from __future__ import annotations

from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image

from sparklvc.previews import PreviewResult
from sparklvc.previews.af import (
    LOW_RES_MIN_HEIGHT,
    LOW_RES_MIN_WIDTH,
    MISSING_REASON,
    extract_preview,
)

SAMPLE = Path(__file__).resolve().parents[1] / "samples" / "Instagram.af"


def make_png(width: int, height: int, colour: str) -> bytes:
    buffer = BytesIO()
    Image.new("RGBA", (width, height), colour).save(buffer, format="PNG")
    return buffer.getvalue()


def fake_af(*pngs: bytes) -> bytes:
    return b"Affinity fake container" + b"\x00\x01junk" + b"".join(pngs) + b"tail"


def test_extracts_largest_embedded_png(tmp_path: Path) -> None:
    small = make_png(100, 50, "red")
    large = make_png(LOW_RES_MIN_WIDTH, LOW_RES_MIN_HEIGHT, "blue")
    source = tmp_path / "fake.af"
    source.write_bytes(fake_af(small, large))
    destination = tmp_path / "preview.png"

    result = extract_preview(source, destination)

    assert result.status == "ok"
    assert result.image_path == destination
    assert (result.width, result.height) == (LOW_RES_MIN_WIDTH, LOW_RES_MIN_HEIGHT)
    assert destination.read_bytes() == large
    with Image.open(destination) as image:
        assert image.size == (LOW_RES_MIN_WIDTH, LOW_RES_MIN_HEIGHT)


def test_small_thumbnail_is_low_res(tmp_path: Path) -> None:
    source = tmp_path / "small.af"
    source.write_bytes(fake_af(make_png(64, 64, "green")))

    result = extract_preview(source, tmp_path / "small.png")

    assert result.status == "low_res"
    assert result.reason is not None
    assert "detail" in result.reason


def test_missing_thumbnail_names_the_affinity_setting(tmp_path: Path) -> None:
    source = tmp_path / "empty.af"
    source.write_bytes(b"Affinity file with no thumbnail")

    result = extract_preview(source, tmp_path / "preview.png")

    assert result == PreviewResult(status="missing", reason=MISSING_REASON)
    assert "Save thumbnails with documents" in result.reason


def test_truncated_png_is_ignored(tmp_path: Path) -> None:
    truncated = make_png(400, 400, "yellow")[:-8]
    source = tmp_path / "truncated.af"
    source.write_bytes(fake_af(truncated))

    result = extract_preview(source, tmp_path / "preview.png")

    assert result.status == "missing"


@pytest.mark.skipif(not SAMPLE.exists(), reason="real Affinity sample not present")
def test_real_affinity_sample(tmp_path: Path) -> None:
    result = extract_preview(SAMPLE, tmp_path / "preview.png")

    assert result.status == "low_res"
    assert (result.width, result.height) == (512, 80)
    assert result.image_path is not None
    with Image.open(result.image_path) as image:
        assert image.format == "PNG"
        assert image.size == (512, 80)

"""Changed-pixel highlight between two preview images."""

from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Literal

from PIL import Image, ImageChops

HIGHLIGHT_COLOUR = (255, 64, 64, 180)


@dataclass(frozen=True)
class DiffResult:
    status: Literal["ok", "size_mismatch", "error"]
    image_bytes: bytes = b""
    changed_pixels: int = 0
    total_pixels: int = 0
    reason: str | None = None


def build_diff(
    left_path: Path, right_path: Path, *, tolerance: int = 8
) -> DiffResult:
    """Return a transparent PNG highlighting pixels that changed."""
    try:
        with Image.open(left_path) as left_image, Image.open(right_path) as right_image:
            left = left_image.convert("RGBA")
            right = right_image.convert("RGBA")
    except (OSError, ValueError) as exc:
        return DiffResult(status="error", reason=f"Preview could not be read: {exc}")

    if left.size != right.size:
        return DiffResult(
            status="size_mismatch",
            total_pixels=left.width * left.height,
            reason=f"Sizes differ: {left.size} and {right.size}.",
        )

    rgb_difference = ImageChops.difference(
        left.convert("RGB"), right.convert("RGB")
    ).convert("L")
    alpha_difference = ImageChops.difference(left.getchannel("A"), right.getchannel("A"))
    mask = ImageChops.lighter(rgb_difference, alpha_difference)
    mask = mask.point(lambda value: 255 if value > tolerance else 0)

    changed = sum(mask.histogram()[1:])
    overlay = Image.new("RGBA", left.size, (0, 0, 0, 0))
    overlay.paste(HIGHLIGHT_COLOUR, (0, 0), mask)

    output = BytesIO()
    overlay.save(output, format="PNG")
    return DiffResult(
        status="ok",
        image_bytes=output.getvalue(),
        changed_pixels=changed,
        total_pixels=left.width * left.height,
    )

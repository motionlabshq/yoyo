"""Affinity thumbnail extraction from real ``.af`` files.

Affinity is proprietary. This extractor looks for complete PNG chunks embedded
in the file and picks the largest valid one. It never writes to the source.
"""

from __future__ import annotations

import struct
import zlib
from io import BytesIO
from pathlib import Path

from PIL import Image

from . import PreviewResult

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
LOW_RES_MIN_WIDTH = 1024
LOW_RES_MIN_HEIGHT = 256
MISSING_REASON = (
    "No embedded PNG thumbnail found. Enable 'Save thumbnails with documents' "
    "in Affinity and save the file again."
)


def _parse_png(data: bytes, offset: int) -> tuple[int, int, int] | None:
    """Return ``(width, height, end_offset)`` for a complete embedded PNG."""
    pos = offset + len(PNG_SIGNATURE)
    width = height = 0
    saw_ihdr = False
    saw_iend = False

    while pos + 12 <= len(data):
        length = struct.unpack_from(">I", data, pos)[0]
        chunk_type = data[pos + 4 : pos + 8]
        payload_end = pos + 8 + length
        chunk_end = payload_end + 4
        if chunk_end > len(data):
            return None

        payload = data[pos + 8 : payload_end]
        expected_crc = struct.unpack_from(">I", data, payload_end)[0]
        if zlib.crc32(chunk_type + payload) & 0xFFFFFFFF != expected_crc:
            return None

        if chunk_type == b"IHDR":
            if length != 13:
                return None
            width, height = struct.unpack(">II", payload[:8])
            saw_ihdr = True
        elif chunk_type == b"IEND":
            saw_iend = True
            pos = chunk_end
            break

        pos = chunk_end

    if not saw_ihdr or not saw_iend or width == 0 or height == 0:
        return None
    return width, height, pos


def _candidates(data: bytes) -> list[tuple[int, int, int, int]]:
    """Find valid PNGs as ``(offset, width, height, end_offset)``."""
    found: list[tuple[int, int, int, int]] = []
    search_from = 0
    while True:
        offset = data.find(PNG_SIGNATURE, search_from)
        if offset < 0:
            break
        search_from = offset + 1
        parsed = _parse_png(data, offset)
        if parsed is not None:
            width, height, end = parsed
            found.append((offset, width, height, end))
    return found


def extract_preview(source: Path, destination: Path) -> PreviewResult:
    """Extract the largest embedded PNG from ``source`` into ``destination``."""
    data = source.read_bytes()
    candidates = _candidates(data)
    if not candidates:
        return PreviewResult(status="missing", reason=MISSING_REASON)

    offset, width, height, end = max(
        candidates, key=lambda item: (item[1] * item[2], item[3] - item[0])
    )
    png_bytes = data[offset:end]

    try:
        with Image.open(BytesIO(png_bytes)) as image:
            image.verify()
    except (OSError, ValueError) as exc:
        return PreviewResult(
            status="missing",
            reason=f"Embedded PNG could not be read: {exc}",
        )

    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(png_bytes)

    low_res = width < LOW_RES_MIN_WIDTH or height < LOW_RES_MIN_HEIGHT
    if low_res:
        reason = (
            f"Thumbnail is {width}x{height}; detail may be hard to judge. "
            "Use timeline thumbnails, not full-size comparison."
        )
    else:
        reason = None

    return PreviewResult(
        status="low_res" if low_res else "ok",
        image_path=destination,
        width=width,
        height=height,
        reason=reason,
    )

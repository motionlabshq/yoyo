"""Format-specific preview extractors."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

PreviewStatus = Literal["ok", "low_res", "missing"]


@dataclass(frozen=True)
class PreviewResult:
    """Result returned by a preview extractor."""

    status: PreviewStatus
    image_path: Path | None = None
    width: int = 0
    height: int = 0
    reason: str | None = None


from .service import PreviewOutcome, PreviewService  # noqa: E402

__all__ = ["PreviewOutcome", "PreviewResult", "PreviewService", "PreviewStatus"]

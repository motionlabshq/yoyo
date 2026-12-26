"""Startup rescan for saves made while the agent was not running."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable, Iterable
from pathlib import Path

from ..platform.config import resolve_watched_folder
from ..platform.paths import app_data_dir
from .capture import CaptureResult, CaptureService
from .watcher import is_design_file, is_inside

logger = logging.getLogger(__name__)


def rescan_folder(
    folder: Path | None,
    service: CaptureService,
    *,
    excluded_folders: Iterable[Path] | None = None,
    excluded_files: Iterable[Path] = (),
    is_tracked: Callable[[Path], bool] | None = None,
    config_path: Path | None = None,
    retries: int = 2,
    retry_delay: float = 0.5,
) -> list[CaptureResult]:
    """Capture every tracked design file under ``folder`` or the saved choice."""
    root = resolve_watched_folder(folder, config_path)
    excluded = [
        Path(item).resolve()
        for item in (
            app_data_dir() if excluded_folders is None else excluded_folders
        )
    ]
    excluded_file_paths = {Path(item).resolve() for item in excluded_files}

    results: list[CaptureResult] = []
    retry_count = max(0, retries)
    for candidate in sorted(root.rglob("*")):
        if not candidate.is_file() or not is_design_file(candidate):
            continue
        if any(is_inside(candidate, item) for item in excluded):
            continue
        if candidate.resolve() in excluded_file_paths:
            continue
        if is_tracked is not None and not is_tracked(candidate):
            continue
        for attempt in range(retry_count + 1):
            try:
                results.append(service.capture(candidate))
                break
            except Exception as exc:
                if attempt < retry_count:
                    delay = max(0.0, retry_delay) * (2**attempt)
                    logger.warning(
                        "rescan capture failed for %s (attempt %d/%d); retrying in %.1fs: %s",
                        candidate,
                        attempt + 1,
                        retry_count + 1,
                        delay,
                        exc,
                    )
                    if delay:
                        time.sleep(delay)
                else:
                    logger.exception(
                        "rescan capture failed for %s after %d attempts; "
                        "it will be retried during the next startup rescan",
                        candidate,
                        retry_count + 1,
                    )
    return results

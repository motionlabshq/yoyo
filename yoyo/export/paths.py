"""Validation for the chosen local export folder."""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

from ..backup.paths import is_inside, is_local_folder


def validate_export_folder(
    folder: Path,
    *,
    watched_folder: Path | None = None,
    excluded_folders: Iterable[Path] | None = None,
) -> Path:
    """Accept an existing local folder outside watched files and app data."""
    candidate = Path(folder).expanduser()
    if not is_local_folder(candidate):
        raise ValueError("export folder must be local and not cloud-synced")
    if not candidate.is_dir():
        raise ValueError(f"export folder does not exist: {candidate}")

    resolved = candidate.resolve()
    if watched_folder is not None:
        watched = Path(watched_folder).resolve()
        if is_inside(resolved, watched) or is_inside(watched, resolved):
            raise ValueError("export folder must be outside the watched folder")

    for excluded in excluded_folders or ():
        excluded_path = Path(excluded).resolve()
        if is_inside(resolved, excluded_path) or is_inside(excluded_path, resolved):
            raise ValueError("export folder must be outside app data")
    return resolved

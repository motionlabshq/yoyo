"""Validation for the local second-drive backup folder."""

from __future__ import annotations

import os
import sys
from collections.abc import Iterable
from pathlib import Path

CLOUD_FOLDER_NAMES = frozenset(
    {"onedrive", "google drive", "dropbox", "iclouddrive", "box", "sync.com"}
)


def is_inside(path: Path, folder: Path) -> bool:
    try:
        path.resolve().relative_to(folder.resolve())
    except (OSError, ValueError):
        return False
    return True


def is_local_folder(path: Path) -> bool:
    """Return True for a plain local path, rejecting UNC and cloud-sync folders."""
    candidate = Path(path).expanduser()
    raw = str(candidate)
    if raw.startswith("\\\\") or raw.startswith("//"):
        return False
    return not any(
        part.casefold() in CLOUD_FOLDER_NAMES for part in candidate.parts
    )


def is_non_system_local_folder(path: Path, *, system_drive: str | None = None) -> bool:
    """Return True for a local path outside the Windows system drive."""
    candidate = Path(path).expanduser()
    if not is_local_folder(candidate):
        return False

    if sys.platform == "win32" or system_drive is not None:
        drive = candidate.drive
        if not drive or drive.startswith("\\"):
            return False
        baseline = system_drive or os.environ.get("SystemDrive", "C:")
        if drive.rstrip("\\/").casefold() == baseline.rstrip("\\/").casefold():
            return False
    return True


def validate_backup_folder(
    folder: Path,
    *,
    watched_folder: Path | None = None,
    excluded_folders: Iterable[Path] | None = None,
    system_drive: str | None = None,
) -> Path:
    """Accept only an existing local folder that is separate from SparklVC data."""
    candidate = Path(folder).expanduser()
    if not is_non_system_local_folder(candidate, system_drive=system_drive):
        raise ValueError(
            "backup folder must be local, outside the system drive and not cloud-synced"
        )
    if not candidate.is_dir():
        raise ValueError(f"backup folder does not exist: {candidate}")

    resolved = candidate.resolve()
    if watched_folder is not None:
        watched = Path(watched_folder).resolve()
        if is_inside(resolved, watched) or is_inside(watched, resolved):
            raise ValueError("backup folder must be outside the watched folder")

    for excluded in excluded_folders or ():
        excluded_path = Path(excluded).resolve()
        if is_inside(resolved, excluded_path) or is_inside(excluded_path, resolved):
            raise ValueError("backup folder must be outside app data")
    return resolved

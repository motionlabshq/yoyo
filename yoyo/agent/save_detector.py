"""Detect a completed save, then copy the file without changing the original."""

from __future__ import annotations

import os
import shutil
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class FileSnapshot:
    path: Path
    size: int
    mtime_ns: int


@dataclass(frozen=True)
class CapturedFile:
    source: Path
    copy_path: Path
    size: int
    mtime_ns: int
    attempts: int


class FileChangedDuringCopy(RuntimeError):
    """Raised when a source changes while it is being copied."""


def snapshot(path: Path) -> FileSnapshot:
    stat = path.stat()
    return FileSnapshot(path=path, size=stat.st_size, mtime_ns=stat.st_mtime_ns)


def is_readable(path: Path) -> bool:
    try:
        with path.open("rb") as handle:
            handle.read(1)
    except OSError:
        return False
    return True


def wait_until_stable(
    path: Path,
    *,
    stable_seconds: float = 3.0,
    poll_interval: float = 0.2,
    timeout: float = 30.0,
    now: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
    snapshotter: Callable[[Path], FileSnapshot] = snapshot,
    readability_check: Callable[[Path], bool] = is_readable,
) -> FileSnapshot:
    """Wait until size and mtime stop changing and the file can be read."""
    started = now()
    current = snapshotter(path)
    stable_since = started

    while True:
        current_time = now()
        if current_time - stable_since >= stable_seconds and readability_check(path):
            return current
        if current_time - started >= timeout:
            raise TimeoutError(f"{path} did not settle within {timeout}s")

        sleep(poll_interval)
        updated = snapshotter(path)
        if updated != current or not readability_check(path):
            current = updated
            stable_since = current_time


def capture_stable_file(
    path: Path,
    destination_dir: Path,
    *,
    stable_seconds: float = 3.0,
    poll_interval: float = 0.2,
    timeout: float = 30.0,
    max_copy_attempts: int = 3,
    now: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
    snapshotter: Callable[[Path], FileSnapshot] = snapshot,
    readability_check: Callable[[Path], bool] = is_readable,
    copy_file: Callable[[Path, Path], None] | None = None,
) -> CapturedFile:
    """Copy a settled file, retrying if the source changes during the copy."""
    if max_copy_attempts < 1:
        raise ValueError("max_copy_attempts must be at least 1")

    destination_dir.mkdir(parents=True, exist_ok=True)
    copier = copy_file if copy_file is not None else shutil.copyfile

    for attempt in range(1, max_copy_attempts + 1):
        before = wait_until_stable(
            path,
            stable_seconds=stable_seconds,
            poll_interval=poll_interval,
            timeout=timeout,
            now=now,
            sleep=sleep,
            snapshotter=snapshotter,
            readability_check=readability_check,
        )

        descriptor, temporary_name = tempfile.mkstemp(
            prefix=f".{before.path.stem}.", suffix=".copy", dir=destination_dir
        )
        keep_copy = False
        try:
            os.close(descriptor)
            temporary = Path(temporary_name)
            copier(before.path, temporary)
            after = snapshotter(before.path)
            if after == before and temporary.stat().st_size == before.size:
                keep_copy = True
                return CapturedFile(
                    source=before.path,
                    copy_path=temporary,
                    size=before.size,
                    mtime_ns=before.mtime_ns,
                    attempts=attempt,
                )
        except OSError:
            pass
        finally:
            temporary_path = Path(temporary_name)
            if not keep_copy and temporary_path.exists():
                temporary_path.unlink()

    raise FileChangedDuringCopy(
        f"{path} changed during {max_copy_attempts} copy attempts"
    )

"""Incremental backups of SparklVC app data and disk-space warnings."""

from __future__ import annotations

import hashlib
import os
import shutil
import tempfile
import threading
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..store import Database, HashMismatchError, utc_now

LOW_DISK_BYTES = 2 * 1024**3
BACKUP_NAME = "SparklVC"
MANAGED_FILES = ("config.json",)
MANAGED_DIRS = ("objects", "previews")
CHUNK_SIZE = 1024 * 1024


@dataclass(frozen=True)
class BackupResult:
    destination: Path
    files_copied: int
    bytes_copied: int
    finished_at: str


@dataclass(frozen=True)
class DiskWarning:
    path: str
    free_bytes: int
    threshold_bytes: int
    message: str


def _as_gb(value: int) -> str:
    return f"{value / (1024**3):.1f} GB"


def check_disk_space(
    paths: Iterable[Path],
    *,
    threshold_bytes: int = LOW_DISK_BYTES,
    usage: Callable[[Path], Any] = shutil.disk_usage,
) -> list[DiskWarning]:
    """Warn when any storage location has less than the threshold free."""
    warnings: list[DiskWarning] = []
    seen: set[str] = set()
    for raw in paths:
        path = Path(raw)
        probe = path if path.exists() else next(
            (parent for parent in path.parents if parent.exists()), Path(path.anchor)
        )
        key = str(probe)
        if key in seen:
            continue
        seen.add(key)
        free = int(usage(probe).free)
        if free < threshold_bytes:
            warnings.append(
                DiskWarning(
                    path=str(path),
                    free_bytes=free,
                    threshold_bytes=threshold_bytes,
                    message=(
                        f"Low disk space on {path}: {_as_gb(free)} free "
                        f"(warning below {_as_gb(threshold_bytes)})."
                    ),
                )
            )
    return warnings


class BackupService:
    """Copy app data to a second drive without touching designer files."""

    def __init__(
        self, data_dir: Path, destination: Path, *, database: Database | None = None
    ) -> None:
        self.data_dir = Path(data_dir)
        self.destination = Path(destination) / BACKUP_NAME
        self.database = database

    def backup_once(self) -> BackupResult:
        self.destination.mkdir(parents=True, exist_ok=True)
        files = 0
        copied_bytes = 0

        if self.database is not None:
            database_copy = self.destination / self.database.path.name
            self._backup_database(database_copy)
            files += 1
            copied_bytes += database_copy.stat().st_size

        for name in MANAGED_FILES:
            source = self.data_dir / name
            if source.is_file():
                shutil.copy2(source, self.destination / name)
                files += 1
                copied_bytes += source.stat().st_size

        for name in MANAGED_DIRS:
            source = self.data_dir / name
            if source.is_dir():
                count, size = self._copy_tree(source, self.destination / name)
                files += count
                copied_bytes += size

        return BackupResult(
            destination=self.destination,
            files_copied=files,
            bytes_copied=copied_bytes,
            finished_at=utc_now(),
        )

    def _backup_database(self, target: Path) -> None:
        descriptor, temporary_name = tempfile.mkstemp(
            prefix=f".{target.name}.", suffix=".tmp", dir=target.parent
        )
        os.close(descriptor)
        temporary = Path(temporary_name)
        temporary.unlink(missing_ok=True)
        try:
            assert self.database is not None
            self.database.backup_to(temporary)
            os.replace(temporary, target)
        finally:
            temporary.unlink(missing_ok=True)

    def _copy_tree(self, source: Path, target: Path) -> tuple[int, int]:
        target.mkdir(parents=True, exist_ok=True)
        files = 0
        copied_bytes = 0
        for item in sorted(source.rglob("*")):
            if not item.is_file() or item.name.startswith("."):
                continue
            destination = target / item.relative_to(source)
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(item, destination)
            if source.name == "objects" and len(item.name) == 64:
                self._verify_object(destination)
            files += 1
            copied_bytes += item.stat().st_size
        return files, copied_bytes

    @staticmethod
    def _verify_object(path: Path) -> None:
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(CHUNK_SIZE), b""):
                digest.update(chunk)
        if digest.hexdigest() != path.name:
            raise HashMismatchError(f"backed-up object {path.name} is corrupt")


class BackupScheduler:
    """Run backups in the background and remember the latest outcome."""

    def __init__(
        self,
        service: BackupService,
        *,
        interval_seconds: float = 900,
        on_error: Callable[[Exception], None] | None = None,
    ) -> None:
        self.service = service
        self.interval_seconds = interval_seconds
        self.on_error = on_error
        self.stop_event = threading.Event()
        self.thread: threading.Thread | None = None
        self.last_result: BackupResult | None = None
        self.last_error: str | None = None

    def tick(self) -> BackupResult | None:
        try:
            result = self.service.backup_once()
        except Exception as exc:
            self.last_error = str(exc)
            if self.on_error is not None:
                self.on_error(exc)
            return None
        self.last_result = result
        self.last_error = None
        return result

    def run(self) -> None:
        while not self.stop_event.is_set():
            self.tick()
            if self.stop_event.wait(self.interval_seconds):
                break

    def start(self) -> threading.Thread:
        if self.thread is None:
            self.thread = threading.Thread(
                target=self.run, name="sparklvc-backup", daemon=True
            )
            self.thread.start()
        return self.thread

    def stop(self) -> None:
        self.stop_event.set()

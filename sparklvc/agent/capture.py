"""Turn completed saves into immutable versions and skip identical content."""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from ..platform.config import resolve_watched_folder
from ..platform.file_id import file_identity
from ..platform.paths import app_data_dir
from ..store import Database, Document, ObjectStore, Version
from .events import WatchEvent
from .save_detector import FileChangedDuringCopy, capture_stable_file
from .watcher import DESIGN_EXTENSIONS, start_watching

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class CaptureResult:
    status: Literal["created", "duplicate"]
    document: Document
    version: Version | None
    sha256: str


def format_for(path: Path) -> str:
    file_format = path.suffix.lower().lstrip(".")
    if f".{file_format}" not in DESIGN_EXTENSIONS:
        raise ValueError(f"unsupported design file: {path}")
    return file_format


def saved_at_from_mtime_ns(mtime_ns: int) -> str:
    return datetime.fromtimestamp(
        mtime_ns / 1_000_000_000, tz=timezone.utc
    ).isoformat(timespec="seconds")


class CaptureService:
    def __init__(
        self,
        database: Database,
        objects: ObjectStore,
        staging_dir: Path,
        *,
        stable_seconds: float = 3.0,
        poll_interval: float = 0.2,
        timeout: float = 30.0,
        after_capture: Callable[[CaptureResult], None] | None = None,
    ) -> None:
        self.database = database
        self.objects = objects
        self.staging_dir = staging_dir
        self.stable_seconds = stable_seconds
        self.poll_interval = poll_interval
        self.timeout = timeout
        self.after_capture = after_capture
        self._lock = threading.Lock()

    def capture(self, path: Path) -> CaptureResult:
        with self._lock:
            captured = capture_stable_file(
                path,
                self.staging_dir,
                stable_seconds=self.stable_seconds,
                poll_interval=self.poll_interval,
                timeout=self.timeout,
            )
            try:
                sha256, size = self.objects.put_file(captured.copy_path)
                try:
                    identity = file_identity(path)
                except OSError:
                    identity = None
                document = self.database.get_or_create_document(
                    str(path), format_for(path), identity
                )
                version = self.database.add_version(
                    document.id,
                    sha256,
                    size,
                    saved_at_from_mtime_ns(captured.mtime_ns),
                )
                if version is None:
                    result = CaptureResult(
                        status="duplicate", document=document, version=None, sha256=sha256
                    )
                else:
                    result = CaptureResult(
                        status="created", document=document, version=version, sha256=sha256
                    )
            finally:
                captured.copy_path.unlink(missing_ok=True)

        if result.status == "created" and self.after_capture is not None:
            try:
                self.after_capture(result)
            except Exception:
                logger.exception("post-capture hook failed for %s", path)
        return result


def start_capture_watching(
    folder: Path | None,
    service: CaptureService,
    *,
    excluded_folders: Iterable[Path] | None = None,
    excluded_files: Iterable[Path] = (),
    is_tracked: Callable[[Path], bool] | None = None,
    config_path: Path | None = None,
):
    """Watch ``folder`` or the saved first-run choice, capturing finished saves."""
    watched_folder = resolve_watched_folder(folder, config_path)

    def handle(event: WatchEvent) -> None:
        if event.kind == "deleted":
            return
        path = event.target if event.target is not None else event.path
        try:
            service.capture(path)
        except (TimeoutError, FileNotFoundError, FileChangedDuringCopy, OSError) as exc:
            logger.warning("capture failed for %s: %s", path, exc)

    if excluded_folders is None:
        excluded_folders = (app_data_dir(),)
    return start_watching(
        watched_folder,
        handle,
        excluded_folders=excluded_folders,
        excluded_files=excluded_files,
        is_tracked=is_tracked,
    )

"""Watch a single folder and emit raw design-file events.

Save detection and version capture are deliberately not part of this module.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from pathlib import Path

from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

from ..platform.paths import app_data_dir
from .events import WatchEvent

DESIGN_EXTENSIONS = {".psd", ".psb", ".ai", ".af", ".afdesign", ".afphoto"}
IGNORED_NAMES = {"thumbs.db", "desktop.ini"}
IGNORED_NAME_PREFIXES = ("~$", ".~lock", "~", ".")
IGNORED_NAME_SUFFIXES = (
    ".tmp",
    ".temp",
    ".crdownload",
    ".part",
    ".asd",
    ".autosave",
    ".recover",
    ".recovery",
    ".bak",
)
IGNORED_STEM_SUFFIXES = (
    ".autosave",
    ".recover",
    ".recovery",
    ".bak",
    ".temp",
    ".tmp",
)


def is_ignored_path(path: Path) -> bool:
    """Return True for temp, lock and recovery files."""
    name = path.name.lower()
    if name in IGNORED_NAMES:
        return True
    if name.startswith(IGNORED_NAME_PREFIXES):
        return True
    if name.endswith(IGNORED_NAME_SUFFIXES):
        return True
    return path.stem.lower().endswith(IGNORED_STEM_SUFFIXES)


def is_design_file(path: Path) -> bool:
    return path.suffix.lower() in DESIGN_EXTENSIONS and not is_ignored_path(path)


def is_inside(path: Path, folder: Path) -> bool:
    try:
        Path(path).resolve().relative_to(Path(folder).resolve())
    except (ValueError, OSError):
        return False
    return True


class DesignFileHandler(FileSystemEventHandler):
    def __init__(
        self,
        folder: Path,
        sink: Callable[[WatchEvent], None],
        excluded_folders: Iterable[Path] = (),
        *,
        excluded_files: Iterable[Path] = (),
        is_tracked: Callable[[Path], bool] | None = None,
    ) -> None:
        self.folder = Path(folder).resolve()
        self.sink = sink
        self.excluded = [Path(item).resolve() for item in excluded_folders]
        self.excluded_files = [Path(item).resolve() for item in excluded_files]
        self.is_tracked = is_tracked

    def _excluded(self, path: Path) -> bool:
        if any(is_inside(path, folder) for folder in self.excluded):
            return True
        if path.resolve() in self.excluded_files:
            return True
        return self.is_tracked is not None and not self.is_tracked(path)

    def _emit_simple(self, kind: str, source: str | Path) -> None:
        path = Path(source)
        if not is_design_file(path):
            return
        if not is_inside(path, self.folder) or self._excluded(path):
            return
        self.sink(WatchEvent(kind=kind, path=path))

    def _emit_move(self, source: str | Path, target: str | Path) -> None:
        source_path = Path(source)
        target_path = Path(target)
        if not is_design_file(target_path):
            return
        if not is_inside(target_path, self.folder) or self._excluded(target_path):
            return
        path = (
            target_path
            if self._excluded(source_path)
            else source_path if is_design_file(source_path) else target_path
        )
        self.sink(WatchEvent(kind="moved", path=path, target=target_path))

    def on_created(self, event: object) -> None:
        if not getattr(event, "is_directory", False):
            self._emit_simple("created", event.src_path)  # type: ignore[attr-defined]

    def on_modified(self, event: object) -> None:
        if not getattr(event, "is_directory", False):
            self._emit_simple("modified", event.src_path)  # type: ignore[attr-defined]

    def on_deleted(self, event: object) -> None:
        if not getattr(event, "is_directory", False):
            self._emit_simple("deleted", event.src_path)  # type: ignore[attr-defined]

    def on_moved(self, event: object) -> None:
        if not getattr(event, "is_directory", False):
            self._emit_move(event.src_path, event.dest_path)  # type: ignore[attr-defined]


class Watcher:
    def __init__(
        self,
        folder: Path,
        sink: Callable[[WatchEvent], None],
        excluded_folders: Iterable[Path] = (),
        *,
        excluded_files: Iterable[Path] = (),
        is_tracked: Callable[[Path], bool] | None = None,
    ) -> None:
        self.handler = DesignFileHandler(
            folder,
            sink,
            excluded_folders,
            excluded_files=excluded_files,
            is_tracked=is_tracked,
        )
        self.observer = Observer()

    def start(self) -> Watcher:
        self.observer.schedule(self.handler, str(self.handler.folder), recursive=True)
        self.observer.start()
        return self

    def stop(self) -> None:
        if self.observer.is_alive():
            self.observer.stop()
        self.observer.join(timeout=5)

    def __enter__(self) -> Watcher:
        return self.start()

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        self.stop()


def start_watching(
    folder: Path,
    sink: Callable[[WatchEvent], None],
    *,
    excluded_folders: Iterable[Path] | None = None,
    excluded_files: Iterable[Path] = (),
    is_tracked: Callable[[Path], bool] | None = None,
) -> Watcher:
    if excluded_folders is None:
        excluded_folders = (app_data_dir(),)
    return Watcher(
        folder,
        sink,
        excluded_folders,
        excluded_files=excluded_files,
        is_tracked=is_tracked,
    ).start()

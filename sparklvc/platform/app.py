"""Desktop entry point: tray icon, watcher, previews, backup and local web view."""

from __future__ import annotations

import logging
import sys
import threading
import webbrowser
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path
from typing import Any

from ..agent import CaptureService, rescan_folder, start_capture_watching
from ..backup import BackupScheduler, BackupService, check_disk_space
from ..export import ExportService
from ..previews import PreviewService
from ..store import Database, ObjectStore
from ..web import create_app
from ..web.server import run_server
from .config import (
    ensure_export_folder,
    ensure_startup_setup,
    is_watched_file,
    load_config,
    set_file_tracked,
)
from .installer import ensure_frozen_install
from .instance import InstanceLock
from .paths import app_data_dir
from .startup import enable_start_with_windows, is_start_with_windows_enabled
from .tray import create_tray_icon

HOST = "127.0.0.1"
PORT = 8765
logger = logging.getLogger(__name__)


def _ensure_frozen_streams(data: Path) -> None:
    """Give a windowed build a log file instead of missing console streams."""
    if sys.stdout is not None and sys.stderr is not None:
        return
    handle = (data / "sparklvc.log").open("a", encoding="utf-8")
    if sys.stdout is None:
        sys.stdout = handle
    if sys.stderr is None:
        sys.stderr = handle
    logging.basicConfig(
        level=logging.INFO,
        stream=handle,
        format="%(asctime)s %(levelname)s %(message)s",
    )


def main(
    *,
    config_path: Path | None = None,
    data_dir: Path | None = None,
    open_url: Callable[[str], object] | None = None,
    icon_factory: Callable[..., Any] | None = None,
    frozen: bool | None = None,
) -> None:
    """Start the local agent and block on the tray icon."""
    is_frozen = getattr(sys, "frozen", False) if frozen is None else frozen
    if is_frozen and ensure_frozen_install(Path(sys.executable)):
        return

    data = Path(data_dir) if data_dir is not None else app_data_dir()
    data.mkdir(parents=True, exist_ok=True)
    _ensure_frozen_streams(data)
    instance_lock = InstanceLock(data / "sparklvc.lock")
    if not instance_lock.acquire():
        logger.info("SparklVC is already running; ignoring duplicate launch")
        return
    try:
        config = ensure_startup_setup(config_path, excluded_folders=(data,))
    except ValueError as exc:
        logger.warning("backup folder was not configured: %s", exc)
        config = load_config(config_path)
    if config is None or config.watched_folder is None:
        instance_lock.release()
        return

    if not is_start_with_windows_enabled():
        enable_start_with_windows()

    database = Database(data / "sparklvc.db")
    objects = ObjectStore(data / "objects")
    previews = data / "previews"
    preview_service = PreviewService(database, objects, previews)

    def schedule_preview(result: object) -> None:
        version = getattr(result, "version", None)
        version_id = getattr(version, "id", None)
        if version_id is None:
            return
        threading.Thread(
            target=preview_service.process_version,
            args=(version_id,),
            name=f"sparklvc-preview-{version_id}",
            daemon=True,
        ).start()

    capture = CaptureService(
        database,
        objects,
        data / "staging",
        after_capture=schedule_preview,
    )
    excluded = (data,)
    watched_root = config.watched_folder

    def is_tracked(path: Path) -> bool:
        untracked = load_config(config_path).untracked_files
        return is_watched_file(path, watched_root, untracked)

    def capture_tracked_file(path: Path) -> None:
        try:
            capture.capture(path)
        except Exception as exc:  # pragma: no cover - guard background tracking
            logger.warning("capture failed for tracked file %s: %s", path, exc)

    def update_tracked(path: Path, tracked: bool) -> None:
        set_file_tracked(path, watched_root, tracked, config_path)
        if tracked:
            threading.Thread(
                target=capture_tracked_file,
                args=(path,),
                name=f"sparklvc-track-{path.name}",
                daemon=True,
            ).start()

    rescan_folder(
        watched_root,
        capture,
        excluded_folders=excluded,
        is_tracked=is_tracked,
        config_path=config_path,
    )
    watcher = start_capture_watching(
        watched_root,
        capture,
        excluded_folders=excluded,
        is_tracked=is_tracked,
        config_path=config_path,
    )
    preview_service.process_all()

    backup_folder = config.backup_folder
    scheduler: BackupScheduler | None = None
    if backup_folder is not None:
        scheduler = BackupScheduler(
            BackupService(data, backup_folder, database=database)
        )
        scheduler.start()

    export_service = ExportService(
        data, database, watched_folder=config.watched_folder, excluded_folders=(data,)
    )

    def export_folder_provider() -> Path | None:
        saved = load_config(config_path).export_folder
        if saved is not None:
            return saved
        selected = ensure_export_folder(
            config_path,
            watched_folder=config.watched_folder,
            excluded_folders=(data,),
        )
        return selected.export_folder

    disk_paths = [data]
    if backup_folder is not None:
        disk_paths.append(backup_folder)
    initial_warnings = check_disk_space(disk_paths)
    warning_text = "; ".join(warning.message for warning in initial_warnings) or None

    def status_provider() -> dict[str, object]:
        warnings = check_disk_space(disk_paths)
        last_backup = scheduler.last_result if scheduler is not None else None
        saved_export = load_config(config_path).export_folder
        return {
            "backup_enabled": backup_folder is not None,
            "backup_folder": str(backup_folder) if backup_folder is not None else None,
            "export_folder": str(saved_export) if saved_export is not None else None,
            "last_backup_at": last_backup.finished_at if last_backup is not None else None,
            "last_error": scheduler.last_error if scheduler is not None else None,
            "warnings": [asdict(warning) for warning in warnings],
        }

    app = create_app(
        database,
        previews,
        objects=objects,
        restored_dir=data / "restored",
        status_provider=status_provider,
        export_service=export_service,
        export_folder_provider=export_folder_provider,
        watched_folder=lambda: watched_root,
        is_tracked=is_tracked,
        set_file_tracked=update_tracked,
    )
    server = threading.Thread(
        target=run_server,
        args=(app,),
        kwargs={"host": HOST, "port": PORT},
        daemon=True,
    )
    server.start()

    open_browser = open_url or (lambda url: webbrowser.open_new_tab(url))
    threading.Timer(0.4, lambda: open_browser(f"http://{HOST}:{PORT}")).start()

    def on_quit() -> None:
        if scheduler is not None:
            scheduler.stop()
        watcher.stop()
        database.close()
        instance_lock.release()

    icon = create_tray_icon(
        open_url=open_browser,
        on_quit=on_quit,
        warning=warning_text,
        icon_factory=icon_factory,
    )
    icon.run()


if __name__ == "__main__":
    main()

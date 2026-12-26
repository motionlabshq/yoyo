from __future__ import annotations

from pathlib import Path

import pytest

from sparklvc.backup import DiskWarning
from sparklvc.platform import app as entry
from sparklvc.platform.config import AppConfig


class FakeDatabase:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.closed = False

    def close(self) -> None:
        self.closed = True


class FakeWatcher:
    def __init__(self) -> None:
        self.stopped = False

    def stop(self) -> None:
        self.stopped = True


class FakePreview:
    def __init__(self) -> None:
        self.processed = False

    def process_all(self) -> list[object]:
        self.processed = True
        return []


class FakeTray:
    def __init__(self, on_quit: object) -> None:
        self.on_quit = on_quit
        self.ran = False

    def run(self) -> None:
        self.ran = True
        if callable(self.on_quit):
            self.on_quit()


class FakeThread:
    def __init__(
        self,
        target: object,
        args: tuple[object, ...] = (),
        kwargs: dict[str, object] | None = None,
        daemon: bool | None = None,
    ) -> None:
        self.target = target
        self.args = args
        self.kwargs = kwargs or {}
        self.daemon = daemon
        self.started = False

    def start(self) -> None:
        self.started = True
        if callable(self.target):
            self.target(*self.args, **self.kwargs)


class FakeScheduler:
    def __init__(self, service: object, **kwargs: object) -> None:
        self.service = service
        self.started = False
        self.stopped = False
        self.last_result = None
        self.last_error = None

    def start(self) -> None:
        self.started = True

    def stop(self) -> None:
        self.stopped = True


def test_main_wires_watcher_previews_backup_server_and_tray(
    tmp_path: Path, monkeypatch: object
) -> None:
    folder = tmp_path / "designs"
    folder.mkdir()
    backup = tmp_path / "backups"
    backup.mkdir()
    export = tmp_path / "exports"
    export.mkdir()
    config_path = tmp_path / "app" / "config.json"
    backup_config = AppConfig(
        folder,
        config_path,
        backup_folder=backup,
        backup_setup_complete=True,
        export_folder=export,
        export_setup_complete=True,
    )
    database = FakeDatabase(tmp_path / "app" / "sparklvc.db")
    watcher = FakeWatcher()
    preview = FakePreview()
    scheduler = FakeScheduler(object())
    autostart: list[bool] = []
    rescans: list[Path] = []
    servers: list[dict[str, object]] = []
    web_kwargs: dict[str, object] = {}
    tray_kwargs: dict[str, object] = {}
    trays: list[FakeTray] = []
    warning = DiskWarning(
        path=str(tmp_path / "app"),
        free_bytes=1024,
        threshold_bytes=2 * 1024**3,
        message="Low disk space on app data",
    )

    monkeypatch.setattr(
        entry, "ensure_startup_setup", lambda path=None, **kwargs: backup_config
    )
    monkeypatch.setattr(
        entry, "ensure_export_folder", lambda path=None, **kwargs: backup_config
    )
    monkeypatch.setattr(entry, "is_start_with_windows_enabled", lambda: False)
    monkeypatch.setattr(entry, "enable_start_with_windows", lambda: autostart.append(True))
    monkeypatch.setattr(entry, "Database", lambda path: database)
    monkeypatch.setattr(entry, "ObjectStore", lambda path: object())
    capture_kwargs: dict[str, object] = {}

    class FakeCapture:
        def __init__(self, *args: object, **kwargs: object) -> None:
            capture_kwargs.update(kwargs)

    monkeypatch.setattr(entry, "CaptureService", FakeCapture)
    monkeypatch.setattr(
        entry,
        "rescan_folder",
        lambda watched, service, **kwargs: rescans.append(watched),
    )
    monkeypatch.setattr(
        entry, "start_capture_watching", lambda watched, service, **kwargs: watcher
    )
    monkeypatch.setattr(entry, "PreviewService", lambda *args, **kwargs: preview)
    monkeypatch.setattr(entry, "BackupService", lambda *args, **kwargs: object())
    monkeypatch.setattr(entry, "BackupScheduler", lambda *args, **kwargs: scheduler)
    monkeypatch.setattr(entry, "ExportService", lambda *args, **kwargs: object())
    monkeypatch.setattr(entry, "check_disk_space", lambda paths, **kwargs: [warning])

    def fake_create_app(*args: object, **kwargs: object) -> object:
        web_kwargs.update(kwargs)
        return object()

    monkeypatch.setattr(entry, "create_app", fake_create_app)
    monkeypatch.setattr(
        entry,
        "run_server",
        lambda app, **kwargs: servers.append(kwargs),
    )
    monkeypatch.setattr(entry.threading, "Thread", FakeThread)
    timers: list[dict[str, object]] = []

    class FakeTimer(FakeThread):
        def __init__(self, interval: float, function: object, args: tuple[object, ...] = (), kwargs: dict[str, object] | None = None) -> None:
            super().__init__(function, args=args, kwargs=kwargs, daemon=True)
            timers.append({"interval": interval, "function": function})

    monkeypatch.setattr(entry.threading, "Timer", FakeTimer)

    def fake_create_tray_icon(**kwargs: object) -> FakeTray:
        tray_kwargs.update(kwargs)
        trays.append(FakeTray(kwargs.get("on_quit")))
        return trays[-1]

    monkeypatch.setattr(entry, "create_tray_icon", fake_create_tray_icon)
    opened: list[str] = []

    entry.main(config_path=config_path, data_dir=tmp_path / "app", open_url=opened.append)

    assert autostart == [True]
    assert rescans == [folder.resolve()]
    assert callable(capture_kwargs.get("after_capture"))
    assert preview.processed is True
    assert scheduler.started is True
    assert scheduler.stopped is True
    assert servers == [{"host": "127.0.0.1", "port": 8765}]
    assert web_kwargs["status_provider"] is not None
    assert web_kwargs["export_service"] is not None
    assert callable(web_kwargs["is_tracked"])
    assert callable(web_kwargs["set_file_tracked"])
    assert web_kwargs["watched_folder"]() == folder.resolve()
    export_provider = web_kwargs["export_folder_provider"]
    assert callable(export_provider)
    assert export_provider() == export
    assert trays[0].ran is True
    assert tray_kwargs["warning"] == warning.message
    assert watcher.stopped is True
    assert database.closed is True
    assert opened == ["http://127.0.0.1:8765"]
    assert timers and timers[0]["interval"] == 0.4

    provider = web_kwargs["status_provider"]
    assert callable(provider)
    status = provider()
    assert status["backup_enabled"] is True
    assert status["backup_folder"] == str(backup)
    assert status["warnings"][0]["message"] == warning.message


def test_windowed_build_gets_a_log_file_instead_of_console_streams(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(entry.sys, "stdout", None)
    monkeypatch.setattr(entry.sys, "stderr", None)

    entry._ensure_frozen_streams(tmp_path)

    assert entry.sys.stdout is not None
    assert entry.sys.stderr is not None
    assert (tmp_path / "sparklvc.log").is_file()


def test_duplicate_launch_exits_before_startup_configuration(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class AlreadyRunning:
        def __init__(self, path: Path) -> None:
            self.path = path

        def acquire(self) -> bool:
            return False

    monkeypatch.setattr(entry, "InstanceLock", AlreadyRunning)

    def must_not_setup(*args: object, **kwargs: object) -> object:
        raise AssertionError("duplicate instance must exit before setup")

    monkeypatch.setattr(entry, "ensure_startup_setup", must_not_setup)

    entry.main(data_dir=tmp_path / "app")


def test_frozen_first_run_relaunches_without_starting_the_agent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[Path] = []
    monkeypatch.setattr(
        entry,
        "ensure_frozen_install",
        lambda source: calls.append(Path(source)) or True,
    )

    def must_not_start(**kwargs: object) -> object:
        raise AssertionError("watcher setup ran before installation finished")

    monkeypatch.setattr(entry, "ensure_startup_setup", must_not_start)

    entry.main(frozen=True)

    assert calls == [Path(entry.sys.executable)]

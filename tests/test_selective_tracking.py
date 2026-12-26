from __future__ import annotations

import asyncio
import json
from pathlib import Path

from sparklvc.agent.capture import CaptureService
from sparklvc.agent.rescan import rescan_folder
from sparklvc.platform.config import (
    ensure_startup_setup,
    load_config,
    save_untracked_files,
    save_watched_folder,
)
from sparklvc.store import Database, ObjectStore
from sparklvc.web import create_app

from web_asgi import request


def make_service(tmp_path: Path) -> CaptureService:
    return CaptureService(
        database=Database(tmp_path / "app" / "sparklvc.db"),
        objects=ObjectStore(tmp_path / "app" / "objects"),
        staging_dir=tmp_path / "staging",
        stable_seconds=0.0,
        poll_interval=0.0,
    )


def test_startup_setup_prompts_prefilled_every_launch(tmp_path: Path) -> None:
    config_path = tmp_path / "app" / "config.json"
    watched = tmp_path / "designs"
    watched.mkdir()
    backup = tmp_path / "backup"
    backup.mkdir()
    prompts: list[tuple[str, Path | None]] = []

    def watched_dialog(title: str, initial: Path | None = None) -> str | None:
        prompts.append((title, initial))
        return str(watched)

    def backup_dialog(title: str, initial: Path | None = None) -> str | None:
        prompts.append((title, initial))
        return str(backup)

    first = ensure_startup_setup(
        config_path,
        watched_dialog=watched_dialog,
        backup_dialog=backup_dialog,
        excluded_folders=(tmp_path / "app",),
        system_drive="Z:",
    )
    second = ensure_startup_setup(
        config_path,
        watched_dialog=watched_dialog,
        backup_dialog=backup_dialog,
        excluded_folders=(tmp_path / "app",),
        system_drive="Z:",
    )

    assert first is not None and second is not None
    assert first.watched_folder == watched.resolve()
    assert first.backup_folder == backup.resolve()
    assert second.watched_folder == watched.resolve()
    assert second.backup_folder == backup.resolve()
    assert len(prompts) == 4
    assert prompts[2][1] == watched.resolve()
    assert prompts[3][1] == backup.resolve()


def test_startup_setup_cancel_keeps_current_choices(tmp_path: Path) -> None:
    config_path = tmp_path / "app" / "config.json"
    watched = tmp_path / "designs"
    watched.mkdir()
    backup = tmp_path / "backup"
    backup.mkdir()
    ensure_startup_setup(
        config_path,
        watched_dialog=lambda title, initial=None: str(watched),
        backup_dialog=lambda title, initial=None: str(backup),
        excluded_folders=(tmp_path / "app",),
        system_drive="Z:",
    )

    result = ensure_startup_setup(
        config_path,
        watched_dialog=lambda title, initial=None: None,
        backup_dialog=lambda title, initial=None: None,
        excluded_folders=(tmp_path / "app",),
        system_drive="Z:",
    )

    assert result is not None
    assert result.watched_folder == watched.resolve()
    assert result.backup_folder == backup.resolve()


def test_startup_setup_cancel_without_existing_watched_folder_exits(
    tmp_path: Path,
) -> None:
    config_path = tmp_path / "app" / "config.json"
    result = ensure_startup_setup(
        config_path,
        watched_dialog=lambda title, initial=None: None,
        backup_dialog=lambda title, initial=None: None,
    )
    assert result is None
    assert not config_path.exists()


def test_untracked_files_persist_and_default_to_empty(tmp_path: Path) -> None:
    config_path = tmp_path / "app" / "config.json"
    assert load_config(config_path).untracked_files == ()

    save_untracked_files(["Design Project 1/CustomStudio.af"], config_path)
    save_untracked_files(["Design Project 1/CustomStudio.af", "other.af"], config_path)

    assert load_config(config_path).untracked_files == (
        "Design Project 1/CustomStudio.af",
        "other.af",
    )


def test_changing_watched_folder_clears_old_folder_exclusions(tmp_path: Path) -> None:
    config_path = tmp_path / "app" / "config.json"
    old_folder = tmp_path / "old"
    new_folder = tmp_path / "new"
    old_folder.mkdir()
    new_folder.mkdir()
    save_watched_folder(old_folder, config_path)
    save_untracked_files(["same-name.af"], config_path)

    config = save_watched_folder(new_folder, config_path)

    assert config.watched_folder == new_folder.resolve()
    assert config.untracked_files == ()


def test_rescan_skips_untracked_files_but_captures_others(tmp_path: Path) -> None:
    folder = tmp_path / "watched"
    (folder / "nested").mkdir(parents=True)
    (folder / "skip.af").write_bytes(b"skip")
    (folder / "nested" / "keep.psd").write_bytes(b"keep")
    service = make_service(tmp_path)

    results = rescan_folder(
        folder,
        service,
        excluded_folders=(tmp_path / "app",),
        excluded_files=(folder / "skip.af",),
    )

    assert len(results) == 1
    assert service.database.list_documents()[0].path == str(
        folder / "nested" / "keep.psd"
    )
    service.database.close()


def test_watcher_handler_ignores_untracked_files(tmp_path: Path) -> None:
    from watchdog.events import FileCreatedEvent
    from sparklvc.agent.watcher import DesignFileHandler

    folder = tmp_path / "watched"
    folder.mkdir()
    events: list[Path] = []
    handler = DesignFileHandler(
        folder,
        lambda event: events.append(event.path),
        excluded_files=(folder / "skip.af",),
    )

    handler.on_created(FileCreatedEvent(str(folder / "skip.af")))
    handler.on_created(FileCreatedEvent(str(folder / "keep.af")))

    assert events == [folder / "keep.af"]


def test_watcher_checks_tracking_state_when_each_event_arrives(tmp_path: Path) -> None:
    from watchdog.events import FileCreatedEvent
    from sparklvc.agent.watcher import DesignFileHandler

    folder = tmp_path / "watched"
    folder.mkdir()
    path = folder / "toggle.af"
    state = {"tracked": False}
    events: list[Path] = []
    handler = DesignFileHandler(
        folder,
        lambda event: events.append(event.path),
        is_tracked=lambda candidate: state["tracked"],
    )

    handler.on_created(FileCreatedEvent(str(path)))
    state["tracked"] = True
    handler.on_created(FileCreatedEvent(str(path)))
    state["tracked"] = False
    handler.on_modified(FileCreatedEvent(str(path)))

    assert events == [path]


def make_tracking_app(
    tmp_path: Path,
) -> tuple[object, Database, Path, list[tuple[Path, bool]]]:
    folder = tmp_path / "watched"
    (folder / "Design Project 1").mkdir(parents=True)
    (folder / "Design Project 1" / "CustomStudio.af").write_bytes(b"one")
    (folder / "cover.psd").write_bytes(b"two")
    (folder / "notes.txt").write_bytes(b"notes")
    database = Database(tmp_path / "app" / "sparklvc.db")
    objects = ObjectStore(tmp_path / "app" / "objects")
    config_path = tmp_path / "app" / "config.json"
    save_untracked_files(["cover.psd"], config_path)
    changes: list[tuple[Path, bool]] = []

    def watched_folder() -> Path:
        return folder

    def is_tracked(path: Path) -> bool:
        try:
            rel = path.resolve().relative_to(folder.resolve()).as_posix()
        except ValueError:
            return True
        return rel not in load_config(config_path).untracked_files

    def set_tracked(path: Path, tracked: bool) -> None:
        changes.append((path, tracked))
        current = list(load_config(config_path).untracked_files)
        rel = path.resolve().relative_to(folder.resolve()).as_posix()
        if tracked:
            current = [item for item in current if item != rel]
        elif rel not in current:
            current.append(rel)
        save_untracked_files(current, config_path)

    # seed one document
    sha = objects.put_bytes(b"one")
    size = len(b"one")
    doc = database.get_or_create_document(
        str(folder / "Design Project 1" / "CustomStudio.af"), "af"
    )
    assert database.add_version(doc.id, sha, size, "2026-12-21T10:00:00+00:00")

    app = create_app(
        database,
        tmp_path / "app" / "previews",
        objects=objects,
        watched_folder=watched_folder,
        is_tracked=is_tracked,
        set_file_tracked=set_tracked,
    )
    return app, database, folder, changes


def test_files_endpoint_returns_tree_with_tracking_state(tmp_path: Path) -> None:
    app, database, folder, _ = make_tracking_app(tmp_path)

    status, body = asyncio.run(request(app, "/api/files"))
    payload = json.loads(body)

    assert status == 200
    assert payload["watched_folder"] == str(folder)
    tree = payload["tree"]
    folders = [item for item in tree if item["type"] == "folder"]
    assert len(folders) == 1
    assert folders[0]["name"] == "Design Project 1"
    child = folders[0]["children"][0]
    assert child["name"] == "CustomStudio.af"
    assert child["tracked"] is True
    assert child["version_count"] == 1
    assert child["latest_saved_at"] == "2026-12-21T10:00:00+00:00"
    cover = next(item for item in tree if item["name"] == "cover.psd")
    assert cover["tracked"] is False
    assert cover["version_count"] == 0
    assert not any(item["name"] == "notes.txt" for item in tree)
    database.close()


def test_track_endpoint_requires_token(tmp_path: Path) -> None:
    app, database, _, _ = make_tracking_app(tmp_path)
    status, _ = asyncio.run(
        request(
            app,
            "/api/files/track",
            method="POST",
            headers={b"content-type": b"application/json", b"host": b"127.0.0.1:8000"},
            body=b'{"path":"cover.psd","tracked":true}',
        )
    )
    assert status == 403
    database.close()


def test_track_endpoint_toggles_tracking_and_filters_documents(tmp_path: Path) -> None:
    app, database, folder, changes = make_tracking_app(tmp_path)
    token = app.state.session_token.encode("utf-8")
    headers = {
        b"host": b"127.0.0.1:8000",
        b"x-sparklvc-token": token,
        b"content-type": b"application/json",
    }

    status, body = asyncio.run(
        request(
            app,
            "/api/files/track",
            method="POST",
            headers=headers,
            body=b'{"path":"cover.psd","tracked":true}',
        )
    )
    assert status == 200
    assert json.loads(body)["tracked"] is True
    assert changes == [(folder / "cover.psd", True)]
    assert "cover.psd" not in load_config(
        tmp_path / "app" / "config.json"
    ).untracked_files

    status, body = asyncio.run(
        request(
            app,
            "/api/files/track",
            method="POST",
            headers=headers,
            body=b'{"path":"Design Project 1/CustomStudio.af","tracked":false}',
        )
    )
    assert status == 200
    assert json.loads(body)["tracked"] is False

    _, body = asyncio.run(request(app, "/api/documents"))
    assert json.loads(body)["documents"] == []
    _, body = asyncio.run(request(app, "/api/files"))
    tree = json.loads(body)["tree"]
    folder_node = next(item for item in tree if item["type"] == "folder")
    historical_file = folder_node["children"][0]
    assert historical_file["tracked"] is False
    assert historical_file["version_count"] == 1
    database.close()


def test_track_endpoint_rejects_paths_outside_watched_folder(tmp_path: Path) -> None:
    app, database, _, _ = make_tracking_app(tmp_path)
    token = app.state.session_token.encode("utf-8")
    status, _ = asyncio.run(
        request(
            app,
            "/api/files/track",
            method="POST",
            headers={
                b"host": b"127.0.0.1:8000",
                b"x-sparklvc-token": token,
                b"content-type": b"application/json",
            },
            body=b'{"path":"../outside.af","tracked":true}',
        )
    )
    assert status == 400
    database.close()


def test_track_endpoint_rejects_missing_file(tmp_path: Path) -> None:
    app, database, _, _ = make_tracking_app(tmp_path)
    status, _ = asyncio.run(
        request(
            app,
            "/api/files/track",
            method="POST",
            headers={
                b"host": b"127.0.0.1:8000",
                b"x-sparklvc-token": app.state.session_token.encode("utf-8"),
                b"content-type": b"application/json",
            },
            body=b'{"path":"missing.af","tracked":true}',
        )
    )
    assert status == 404
    database.close()

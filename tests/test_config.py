from __future__ import annotations

import json
from pathlib import Path

import pytest

from sparklvc.agent import capture as capture_module
from sparklvc.platform.config import (
    ensure_backup_folder,
    ensure_export_folder,
    ensure_watched_folder,
    load_config,
    save_watched_folder,
)


def test_first_run_picks_once_then_reuses_the_saved_folder(tmp_path: Path) -> None:
    config_path = tmp_path / "app" / "config.json"
    folder = tmp_path / "designs"
    folder.mkdir()
    calls: list[bool] = []

    def dialog() -> str | None:
        calls.append(True)
        return str(folder)

    first = ensure_watched_folder(config_path, dialog=dialog)

    def must_not_prompt() -> str | None:
        raise AssertionError("folder picker ran after first run")

    second = ensure_watched_folder(config_path, dialog=must_not_prompt)

    assert first is not None
    assert second is not None
    assert first.watched_folder == folder.resolve()
    assert second.watched_folder == folder.resolve()
    assert calls == [True]
    assert json.loads(config_path.read_text(encoding="utf-8")) == {
        "schema": 1,
        "watched_folder": str(folder.resolve()),
    }


def test_cancelled_folder_picker_does_not_create_config(tmp_path: Path) -> None:
    config_path = tmp_path / "app" / "config.json"

    result = ensure_watched_folder(config_path, dialog=lambda: None)

    assert result is None
    assert not config_path.exists()


def test_missing_folder_is_rejected(tmp_path: Path) -> None:
    config_path = tmp_path / "app" / "config.json"

    with pytest.raises(ValueError):
        save_watched_folder(tmp_path / "does-not-exist", config_path)

    assert not config_path.exists()


def test_capture_watching_uses_the_saved_folder_when_none_is_given(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config_path = tmp_path / "app" / "config.json"
    folder = tmp_path / "designs"
    folder.mkdir()
    save_watched_folder(folder, config_path)
    captured: dict[str, Path | None] = {}

    def fake_start_watching(folder_arg: Path, sink: object, **kwargs: object) -> object:
        captured["folder"] = folder_arg
        return object()

    monkeypatch.setattr(capture_module, "start_watching", fake_start_watching)

    capture_module.start_capture_watching(None, object(), config_path=config_path)

    assert captured["folder"] == folder.resolve()


def test_capture_watching_requires_a_folder_or_a_saved_config(tmp_path: Path) -> None:
    config_path = tmp_path / "app" / "config.json"

    with pytest.raises(ValueError, match="no watched folder configured"):
        capture_module.start_capture_watching(None, object(), config_path=config_path)


def test_load_config_without_a_file_has_no_folder(tmp_path: Path) -> None:
    config_path = tmp_path / "app" / "config.json"

    config = load_config(config_path)

    assert config.watched_folder is None
    assert config.path == config_path


def test_backup_folder_is_prompted_once_and_reused(tmp_path: Path) -> None:
    config_path = tmp_path / "app" / "config.json"
    watched = tmp_path / "designs"
    watched.mkdir()
    backup = tmp_path / "backups"
    backup.mkdir()
    save_watched_folder(watched, config_path)
    titles: list[str | None] = []

    def dialog(**kwargs: object) -> str | None:
        titles.append(kwargs.get("title") if isinstance(kwargs.get("title"), str) else None)
        return str(backup)

    first = ensure_backup_folder(config_path, dialog=dialog, system_drive="Z:")

    def must_not_prompt(**kwargs: object) -> str | None:
        raise AssertionError("backup picker ran after setup")

    second = ensure_backup_folder(
        config_path, dialog=must_not_prompt, system_drive="Z:"
    )

    assert first.backup_folder == backup.resolve()
    assert second.backup_folder == backup.resolve()
    assert first.backup_setup_complete is True
    assert len(titles) == 1
    assert titles[0]
    assert json.loads(config_path.read_text(encoding="utf-8")) == {
        "schema": 2,
        "watched_folder": str(watched.resolve()),
        "backup_folder": str(backup.resolve()),
        "backup_setup_complete": True,
    }


def test_cancelling_backup_prompt_does_not_prompt_again(tmp_path: Path) -> None:
    config_path = tmp_path / "app" / "config.json"
    watched = tmp_path / "designs"
    watched.mkdir()
    save_watched_folder(watched, config_path)

    config = ensure_backup_folder(
        config_path, dialog=lambda **kwargs: None, system_drive="Z:"
    )

    def must_not_prompt(**kwargs: object) -> str | None:
        raise AssertionError("backup picker ran after cancellation")

    second = ensure_backup_folder(
        config_path, dialog=must_not_prompt, system_drive="Z:"
    )

    assert config.backup_folder is None
    assert config.backup_setup_complete is True
    assert second.backup_folder is None
    data = json.loads(config_path.read_text(encoding="utf-8"))
    assert data["backup_folder"] is None
    assert data["watched_folder"] == str(watched.resolve())


def test_invalid_backup_choice_is_not_persisted(tmp_path: Path) -> None:
    config_path = tmp_path / "app" / "config.json"
    watched = tmp_path / "designs"
    watched.mkdir()
    save_watched_folder(watched, config_path)

    with pytest.raises(ValueError, match="system drive"):
        ensure_backup_folder(
            config_path,
            dialog=lambda **kwargs: str(tmp_path),
            system_drive=tmp_path.drive,
        )

    data = json.loads(config_path.read_text(encoding="utf-8"))
    assert "backup_folder" not in data


def test_export_folder_is_prompted_once_and_reused(tmp_path: Path) -> None:
    config_path = tmp_path / "app" / "config.json"
    watched = tmp_path / "designs"
    watched.mkdir()
    export = tmp_path / "exports"
    export.mkdir()
    save_watched_folder(watched, config_path)
    titles: list[str | None] = []

    def dialog(**kwargs: object) -> str | None:
        titles.append(kwargs.get("title") if isinstance(kwargs.get("title"), str) else None)
        return str(export)

    first = ensure_export_folder(
        config_path,
        dialog=dialog,
        watched_folder=watched,
        excluded_folders=(),
    )

    def must_not_prompt(**kwargs: object) -> str | None:
        raise AssertionError("export picker ran after setup")

    second = ensure_export_folder(config_path, dialog=must_not_prompt)

    assert first.export_folder == export.resolve()
    assert second.export_folder == export.resolve()
    assert first.export_setup_complete is True
    assert len(titles) == 1
    assert titles[0]
    data = json.loads(config_path.read_text(encoding="utf-8"))
    assert data["schema"] == 2
    assert data["watched_folder"] == str(watched.resolve())
    assert data["export_folder"] == str(export.resolve())
    assert data["export_setup_complete"] is True


def test_cancelling_export_prompt_does_not_prompt_again(tmp_path: Path) -> None:
    config_path = tmp_path / "app" / "config.json"
    watched = tmp_path / "designs"
    watched.mkdir()
    save_watched_folder(watched, config_path)

    config = ensure_export_folder(
        config_path,
        dialog=lambda **kwargs: None,
        watched_folder=watched,
        excluded_folders=(),
    )

    def must_not_prompt(**kwargs: object) -> str | None:
        raise AssertionError("export picker ran after cancellation")

    second = ensure_export_folder(config_path, dialog=must_not_prompt)

    assert config.export_folder is None
    assert config.export_setup_complete is True
    assert second.export_folder is None
    data = json.loads(config_path.read_text(encoding="utf-8"))
    assert data["export_folder"] is None

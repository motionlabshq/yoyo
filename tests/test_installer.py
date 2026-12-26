from __future__ import annotations

from pathlib import Path

import pytest

from sparklvc.platform import installer


def test_installed_executable_uses_local_app_data(tmp_path: Path) -> None:
    assert installer.installed_executable(tmp_path) == (
        tmp_path / "App" / installer.EXECUTABLE_NAME
    )


def test_start_menu_dir_uses_user_programs_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setattr(installer.sys, "platform", "win32")

    assert installer.start_menu_dir() == (
        tmp_path / "Microsoft" / "Windows" / "Start Menu" / "Programs"
    )

def test_desktop_dir_falls_back_to_onedrive_desktop(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    profile = tmp_path / "profile"
    onedrive = tmp_path / "OneDrive"
    redirected = onedrive / "Desktop"
    redirected.mkdir(parents=True)
    monkeypatch.setenv("USERPROFILE", str(profile))
    monkeypatch.setenv("OneDrive", str(onedrive))
    monkeypatch.setattr(installer.sys, "platform", "win32")

    class _Shell32:
        @staticmethod
        def SHGetFolderPathW(*args, **kwargs):
            return 1

    class _Ctypes:
        wintypes = type("W", (), {"MAX_PATH": 260})
        windll = type("D", (), {"shell32": _Shell32()})()

        @staticmethod
        def create_unicode_buffer(n):
            return type("B", (), {"value": ""})()

    monkeypatch.setitem(__import__("sys").modules, "ctypes", _Ctypes)

    assert installer.desktop_dir() == redirected



def test_ensure_installed_copies_once_and_creates_start_menu_shortcut(
    tmp_path: Path,
) -> None:
    source = tmp_path / "downloads" / "SparklVC.exe"
    source.parent.mkdir()
    source.write_bytes(b"one-file exe")
    local = tmp_path / "local"
    start_menu = tmp_path / "start menu"
    calls: list[tuple[list[str], dict[str, object]]] = []

    def runner(command: list[str], **kwargs: object) -> object:
        calls.append((command, kwargs))
        return object()

    result = installer.ensure_installed(
        source,
        local_app_data=local,
        start_menu=start_menu,
        desktop=tmp_path / "desktop-missing",
        runner=runner,
    )

    target = installer.installed_executable(local)
    assert result.installed is True
    assert result.executable == target
    assert target.read_bytes() == b"one-file exe"
    assert result.shortcut == start_menu / "SparklVC.lnk"
    assert len(calls) == 1
    assert str(target) in calls[0][0][-1]
    assert "IconLocation" in calls[0][0][-1]
    assert "SparklVC" in calls[0][0][-1]
    assert calls[0][1]["check"] is True


def test_ensure_installed_is_idempotent(tmp_path: Path) -> None:
    target = installer.installed_executable(tmp_path / "local")
    target.parent.mkdir(parents=True)
    target.write_bytes(b"installed exe")
    calls: list[str] = []

    def runner(command: list[str], **kwargs: object) -> object:
        calls.append(command[-1])
        return object()

    result = installer.ensure_installed(
        target,
        local_app_data=tmp_path / "local",
        start_menu=tmp_path / "start menu",
        desktop=tmp_path / "desktop",
        runner=runner,  # type: ignore[arg-type]
    )

    assert result.installed is False
    assert result.shortcut == tmp_path / "start menu" / "SparklVC.lnk"
    assert len(calls) == 1
    assert not (tmp_path / "desktop" / "SparklVC.lnk").exists()
    assert target.read_bytes() == b"installed exe"


def test_ensure_installed_never_overwrites_an_existing_executable(tmp_path: Path) -> None:
    source = tmp_path / "SparklVC.exe"
    source.write_bytes(b"new exe")
    local = tmp_path / "local"
    target = installer.installed_executable(local)
    target.parent.mkdir(parents=True)
    target.write_bytes(b"old exe")

    result = installer.ensure_installed(
        source,
        local_app_data=local,
        start_menu=tmp_path / "start menu",
        runner=lambda *args, **kwargs: object(),
    )

    assert result.installed is False
    assert result.executable == target
    assert result.shortcut == tmp_path / "start menu" / "SparklVC.lnk"
    assert target.read_bytes() == b"old exe"


def test_ensure_frozen_install_relaunches_the_installed_copy(tmp_path: Path) -> None:
    source = tmp_path / "downloads" / "SparklVC.exe"
    source.parent.mkdir()
    source.write_bytes(b"one-file exe")
    launched: list[list[str]] = []

    relaunched = installer.ensure_frozen_install(
        source,
        local_app_data=tmp_path / "local",
        start_menu=tmp_path / "start menu",
        runner=lambda *args, **kwargs: object(),
        launcher=lambda command: launched.append(command),
    )

    assert relaunched is True
    assert launched == [[str(installer.installed_executable(tmp_path / "local"))]]


def test_ensure_frozen_install_does_not_relaunch_a_running_installed_copy(
    tmp_path: Path,
) -> None:
    source = installer.installed_executable(tmp_path / "local")
    source.parent.mkdir(parents=True)
    source.write_bytes(b"installed exe")

    def must_not_launch(command: list[str]) -> object:
        raise AssertionError("installed executable was launched twice")

    relaunched = installer.ensure_frozen_install(
        source,
        local_app_data=tmp_path / "local",
        launcher=must_not_launch,
    )

    assert relaunched is False

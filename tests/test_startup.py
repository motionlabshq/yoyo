from __future__ import annotations

import sys
from pathlib import Path

import pytest

from sparklvc.platform import startup


@pytest.mark.skipif(sys.platform != "win32", reason="Windows startup folder")
def test_startup_dir_uses_user_appdata(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APPDATA", str(tmp_path))

    assert startup.startup_dir() == (
        tmp_path / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
    )


def test_shortcut_command_quotes_all_paths(tmp_path: Path) -> None:
    shortcut = tmp_path / "SparklVC's startup.lnk"
    target = Path("C:/Program Files/Python/python.exe")
    workdir = tmp_path / "Project X"
    icon = tmp_path / "icon.ico"

    command = startup.shortcut_command(
        shortcut, target, "-m sparklvc.platform.app", workdir, icon=icon
    )

    assert command[0].lower().endswith("powershell.exe")
    assert "WScript.Shell" in command[-1]
    assert "SparklVC''s startup.lnk" in command[-1]
    assert str(target) in command[-1]
    assert "-m sparklvc.platform.app" in command[-1]
    assert "Project X" in command[-1]
    assert "$s.IconLocation =" in command[-1]
    assert "icon.ico" in command[-1]


def test_enable_start_with_windows_invokes_the_shortcut_command(tmp_path: Path) -> None:
    calls: list[tuple[list[str], dict[str, object]]] = []

    def runner(command: list[str], **kwargs: object) -> object:
        calls.append((command, kwargs))
        return object()

    path = startup.enable_start_with_windows(
        startup_dir_path=tmp_path / "startup",
        runner=runner,
        target=Path("C:/Python/python.exe"),
        arguments="-m sparklvc.platform.app",
        workdir=tmp_path,
    )

    assert path == tmp_path / "startup" / "SparklVC.lnk"
    assert len(calls) == 1
    assert calls[0][1]["check"] is True
    assert "CreateShortcut" in calls[0][0][-1]


def test_default_launch_arguments_point_to_the_platform_app() -> None:
    target, arguments = startup.launch_target()

    assert target == Path(sys.executable)
    assert arguments == "-m sparklvc.platform.app"

from __future__ import annotations

import os
from pathlib import Path

import pytest

from tools import build_installer


def option(command: list[str], name: str) -> str:
    return command[command.index(name) + 1]


def test_build_command_is_windowed_one_file_with_static_ui(tmp_path: Path) -> None:
    command = build_installer.build_command(
        source_root=tmp_path,
        output_dir=tmp_path / "dist",
        work_dir=tmp_path / "build",
    )

    assert "--onefile" in command
    assert "--windowed" in command
    assert option(command, "--name") == "SparklVC"
    assert option(command, "--distpath") == str(tmp_path / "dist")
    assert option(command, "--workpath") == str(tmp_path / "build")
    assert option(command, "--specpath") == str(tmp_path / "build")
    assert command[-1] == str(tmp_path / "run_sparklvc.py")

    added = [command[i + 1] for i, item in enumerate(command) if item == "--add-data"]
    assert any(
        entry.endswith(f"{os.pathsep}sparklvc/web/static") for entry in added
    )
    assert any(
        entry.endswith(f"{os.pathsep}sparklvc/platform") for entry in added
    )
    assert option(command, "--icon").endswith("sparklvc.ico")
    collected = [command[i + 1] for i, item in enumerate(command) if item == "--collect-all"]
    assert {"pystray", "pypdfium2", "psd_tools", "watchdog"} <= set(collected)
    hidden = [command[i + 1] for i, item in enumerate(command) if item == "--hidden-import"]
    assert {"tkinter", "uvicorn.protocols.http.h11_impl"} <= set(hidden)


def test_build_invokes_pyinstaller_and_returns_executable_path(tmp_path: Path) -> None:
    calls: list[list[str]] = []

    def runner(command: list[str]) -> int:
        calls.append(command)
        return 0

    executable = build_installer.build(
        source_root=tmp_path,
        output_dir=tmp_path / "dist",
        work_dir=tmp_path / "build",
        runner=runner,
    )

    assert executable == tmp_path / "dist" / build_installer.EXECUTABLE_NAME
    assert len(calls) == 1
    assert calls[0][-1] == str(tmp_path / "run_sparklvc.py")


def test_build_reports_pyinstaller_failure(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match="PyInstaller failed"):
        build_installer.build(source_root=tmp_path, runner=lambda command: 1)


def test_default_build_entry_point_exists() -> None:
    command = build_installer.build_command()

    assert Path(command[-1]).is_file()
    assert option(command, "--name") == "SparklVC"

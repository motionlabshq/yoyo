"""Build the per-user, one-file Windows SparklVC executable with PyInstaller."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parents[1]
APP_NAME = "SparklVC"
EXECUTABLE_NAME = f"{APP_NAME}.exe" if os.name == "nt" else APP_NAME
ENTRY_POINT = "run_sparklvc.py"
STATIC_TARGET = "sparklvc/web/static"
ICON_TARGET = "sparklvc/platform"
COLLECT_ALL = ("pystray", "pypdfium2", "psd_tools", "watchdog", "uvicorn")
HIDDEN_IMPORTS = (
    "tkinter",
    "anyio",
    "uvicorn.protocols.http.h11_impl",
    "uvicorn.loops.auto",
    "pystray._win32",
    "PIL.Image",
    "PIL.ImageDraw",
)
Runner = Callable[[list[str]], int]


def build_command(
    *,
    source_root: Path = ROOT,
    output_dir: Path | None = None,
    work_dir: Path | None = None,
) -> list[str]:
    """Return the PyInstaller command for the frozen tray application."""
    root = Path(source_root)
    dist = Path(output_dir) if output_dir is not None else root / "dist"
    build = Path(work_dir) if work_dir is not None else root / "build"
    static = root / "sparklvc" / "web" / "static"
    icon = root / "sparklvc" / "platform" / "sparklvc.ico"

    command = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--windowed",
        "--name",
        APP_NAME,
        "--icon",
        str(icon),
        "--distpath",
        str(dist),
        "--workpath",
        str(build),
        "--specpath",
        str(build),
        "--add-data",
        f"{static}{os.pathsep}{STATIC_TARGET}",
        "--add-data",
        f"{icon}{os.pathsep}{ICON_TARGET}",
    ]
    for package in COLLECT_ALL:
        command.extend(("--collect-all", package))
    for module in HIDDEN_IMPORTS:
        command.extend(("--hidden-import", module))
    command.append(str(root / ENTRY_POINT))
    return command


def build(
    *,
    source_root: Path = ROOT,
    output_dir: Path | None = None,
    work_dir: Path | None = None,
    runner: Runner | None = None,
) -> Path:
    """Run PyInstaller and return the built executable path."""
    dist = (
        Path(output_dir)
        if output_dir is not None
        else Path(source_root) / "dist"
    )
    if runner is None:
        runner = lambda command: subprocess.run(command, check=True).returncode
    result = runner(
        build_command(
            source_root=source_root, output_dir=output_dir, work_dir=work_dir
        )
    )
    if result != 0:
        raise RuntimeError(f"PyInstaller failed with exit code {result}")
    return dist / EXECUTABLE_NAME


def main() -> None:
    print(f"Built {build()}")


if __name__ == "__main__":
    main()

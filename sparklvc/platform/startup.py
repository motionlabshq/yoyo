"""Per-user Windows startup shortcut for SparklVC."""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

APP_MODULE = "sparklvc.platform.app"
SHORTCUT_NAME = "SparklVC.lnk"
Runner = Callable[..., object]


def startup_dir() -> Path:
    """Return the current user's Startup folder."""
    if sys.platform == "win32":
        appdata = os.environ.get("APPDATA")
        if not appdata:
            raise RuntimeError("APPDATA is not set")
        return Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
    return Path.home() / ".config" / "autostart"


def launch_target() -> tuple[Path, str]:
    """Return the executable and arguments the shortcut should launch."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable), ""
    return Path(sys.executable), f"-m {APP_MODULE}"


def _powershell_string(value: object) -> str:
    return "'" + str(value).replace("'", "''") + "'"


def shortcut_command(
    shortcut: Path,
    target: Path,
    arguments: str,
    workdir: Path,
    *,
    icon: Path | None = None,
    description: str = "SparklVC - local version history for design files",
) -> list[str]:
    """Build a PowerShell command that writes one .lnk file."""
    lines = [
        f"$s = (New-Object -ComObject WScript.Shell).CreateShortcut({_powershell_string(shortcut)})",
        f"$s.TargetPath = {_powershell_string(target)}",
        f"$s.Arguments = {_powershell_string(arguments)}",
        f"$s.WorkingDirectory = {_powershell_string(workdir)}",
        f"$s.Description = {_powershell_string(description)}",
    ]
    if icon is not None:
        lines.append(f"$s.IconLocation = {_powershell_string(icon)}")
    lines.append("$s.Save()")
    return ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", "; ".join(lines)]


def is_start_with_windows_enabled(startup_dir_path: Path | None = None) -> bool:
    directory = Path(startup_dir_path) if startup_dir_path is not None else startup_dir()
    return (directory / SHORTCUT_NAME).is_file()


def enable_start_with_windows(
    *,
    startup_dir_path: Path | None = None,
    runner: Runner = subprocess.run,
    target: Path | None = None,
    arguments: str | None = None,
    workdir: Path | None = None,
) -> Path:
    """Create or refresh only SparklVC's own per-user Startup shortcut."""
    directory = Path(startup_dir_path) if startup_dir_path is not None else startup_dir()
    directory.mkdir(parents=True, exist_ok=True)
    shortcut = directory / SHORTCUT_NAME

    default_target, default_arguments = launch_target()
    executable = Path(target) if target is not None else default_target
    args = default_arguments if arguments is None else arguments
    working_directory = Path(workdir) if workdir is not None else Path.cwd()

    runner(
        shortcut_command(
            shortcut,
            executable,
            args,
            working_directory,
            icon=executable if executable.suffix.lower() == ".exe" else None,
        ),
        check=True,
        capture_output=True,
        text=True,
    )
    return shortcut

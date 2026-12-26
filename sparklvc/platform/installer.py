"""Per-user, no-admin installation of the frozen SparklVC executable."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .paths import app_data_dir
from .startup import shortcut_command

APP_NAME = "SparklVC"
EXECUTABLE_NAME = f"{APP_NAME}.exe" if sys.platform == "win32" else APP_NAME
Runner = Callable[..., object]
Copier = Callable[[Path, Path], object]
Launcher = Callable[[list[str]], object]


@dataclass(frozen=True)
class InstallResult:
    """Where the installed executable lives and whether a copy was made."""

    executable: Path
    installed: bool
    shortcut: Path | None


def installed_executable(local_app_data: Path | None = None) -> Path:
    """Return the per-user install location, inside SparklVC app data."""
    root = Path(local_app_data) if local_app_data is not None else app_data_dir()
    return root / "App" / EXECUTABLE_NAME


def start_menu_dir() -> Path:
    """Return the current user's Programs folder without admin rights."""
    if sys.platform == "win32":
        appdata = os.environ.get("APPDATA")
        if not appdata:
            raise RuntimeError("APPDATA is not set")
        return (
            Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
        )
    return Path.home() / ".local" / "share" / "applications"


def desktop_dir() -> Path:
    """Return the current user's Desktop folder (per-user, no admin rights)."""
    if sys.platform == "win32":
        # Desktop can be redirected (e.g. OneDrive). Prefer the real shell folder.
        try:
            import ctypes
            from ctypes import wintypes

            buf = ctypes.create_unicode_buffer(wintypes.MAX_PATH)
            CSIDL_DESKTOPDIRECTORY = 0x0010
            if ctypes.windll.shell32.SHGetFolderPathW(None, CSIDL_DESKTOPDIRECTORY, None, 0, buf) == 0:
                value = buf.value.strip()
                if value:
                    return Path(value)
        except Exception:
            pass
        profile = os.environ.get("USERPROFILE")
        if profile:
            candidate = Path(profile) / "Desktop"
            onedrive = os.environ.get("OneDrive")
            if onedrive:
                redirected = Path(onedrive) / "Desktop"
                if redirected.is_dir() and not candidate.is_dir():
                    return redirected
            return candidate
    return Path.home() / "Desktop"


def _create_shortcut(
    shortcut: Path, target: Path, *, runner: Runner
) -> None:
    shortcut.parent.mkdir(parents=True, exist_ok=True)
    runner(
        shortcut_command(shortcut, target, "", target.parent, icon=target),
        check=True,
        capture_output=True,
        text=True,
    )


def ensure_installed(
    source: Path,
    *,
    local_app_data: Path | None = None,
    start_menu: Path | None = None,
    desktop: Path | None = None,
    runner: Runner = subprocess.run,
    copier: Copier = shutil.copy2,
) -> InstallResult:
    """Copy the one-file EXE into LocalAppData and add per-user shortcuts.

    An existing installed executable is never overwritten. Shortcuts are
    refreshed so the app stays easy to find after upgrades.
    """
    source = Path(source).resolve()
    target = installed_executable(local_app_data)
    installed = False
    if source == target.resolve():
        installed = False
    elif target.exists():
        # Never overwrite an existing install. Keep running instead of crashing.
        installed = False
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
        copier(source, target)
        installed = True

    shortcut_directory = (
        Path(start_menu) if start_menu is not None else start_menu_dir()
    )
    shortcut = shortcut_directory / f"{APP_NAME}.lnk"
    if installed or not shortcut.is_file():
        _create_shortcut(shortcut, target, runner=runner)

    desktop_directory = Path(desktop) if desktop is not None else desktop_dir()
    desktop_shortcut = desktop_directory / f"{APP_NAME}.lnk"
    if desktop_directory.is_dir() and (installed or not desktop_shortcut.is_file()):
        _create_shortcut(desktop_shortcut, target, runner=runner)

    return InstallResult(target, installed, shortcut)


def ensure_frozen_install(
    source: Path,
    *,
    launcher: Launcher = subprocess.Popen,
    **kwargs: object,
) -> bool:
    """Install on first frozen launch and relaunch from the installed copy.

    Returns True when this process must exit because a replacement was launched.
    """
    result = ensure_installed(source, **kwargs)  # type: ignore[arg-type]
    if not result.installed:
        return False
    launcher([str(result.executable)])
    return True

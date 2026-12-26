"""Local setup persisted outside every watched folder."""

from __future__ import annotations

import json
import os
import tempfile
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

from ..backup.paths import validate_backup_folder
from ..export.paths import validate_export_folder
from .paths import app_data_dir

CONFIG_FILE = "config.json"
FolderDialog = Callable[..., str | None]


@dataclass(frozen=True)
class AppConfig:
    watched_folder: Path | None
    path: Path
    backup_folder: Path | None = None
    backup_setup_complete: bool = False
    export_folder: Path | None = None
    export_setup_complete: bool = False
    untracked_files: tuple[str, ...] = ()


def default_config_path() -> Path:
    return app_data_dir() / CONFIG_FILE


def _read_data(path: Path) -> dict[str, object]:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"could not read config: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("config must be a JSON object")
    return data


def _optional_path(data: dict[str, object], key: str) -> Path | None:
    value = data.get(key)
    if value in (None, ""):
        return None
    if not isinstance(value, str):
        raise ValueError(f"{key} must be a path string")
    return Path(value)


def _untracked_tuple(data: dict[str, object]) -> tuple[str, ...]:
    value = data.get("untracked_files", [])
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ValueError("untracked_files must be a list of relative paths")
    return tuple(dict.fromkeys(item.replace("\\", "/").strip("/") for item in value))


def _write_data(path: Path, **changes: object) -> AppConfig:
    existing = _read_data(path)
    data = dict(existing)
    data.update(changes)
    upgraded = existing.get("schema") == 2 or bool(
        {"backup_folder", "export_folder"} & data.keys()
    )
    data["schema"] = 2 if upgraded else 1

    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(
        prefix=".config.", suffix=".tmp", dir=path.parent
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(data, handle)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return load_config(path)


def load_config(path: Path | None = None) -> AppConfig:
    """Read the local config, treating a missing file as a first run."""
    config_path = Path(path) if path is not None else default_config_path()
    data = _read_data(config_path)
    return AppConfig(
        watched_folder=_optional_path(data, "watched_folder"),
        path=config_path,
        backup_folder=_optional_path(data, "backup_folder"),
        backup_setup_complete=data.get("backup_setup_complete") is True,
        export_folder=_optional_path(data, "export_folder"),
        export_setup_complete=data.get("export_setup_complete") is True,
        untracked_files=_untracked_tuple(data),
    )


def save_watched_folder(folder: Path, path: Path | None = None) -> AppConfig:
    """Persist the chosen folder atomically; never touch files inside it."""
    source = Path(folder).expanduser()
    if not source.is_dir():
        raise ValueError(f"watched folder does not exist: {source}")

    config_path = Path(path) if path is not None else default_config_path()
    previous = load_config(config_path)
    changes: dict[str, object] = {"watched_folder": str(source.resolve())}
    changed_folder = (
        previous.watched_folder is not None
        and previous.watched_folder.resolve() != source.resolve()
    )
    if changed_folder:
        changes["untracked_files"] = []
    return _write_data(config_path, **changes)


def save_backup_folder(
    folder: Path | None,
    path: Path | None = None,
    *,
    watched_folder: Path | None = None,
    excluded_folders: Iterable[Path] | None = None,
    system_drive: str | None = None,
) -> AppConfig:
    """Persist a local backup folder, or record that setup was declined."""
    config_path = Path(path) if path is not None else default_config_path()
    config = load_config(config_path)
    chosen_watched = watched_folder if watched_folder is not None else config.watched_folder

    resolved: Path | None = None
    if folder is not None:
        excluded = list(excluded_folders) if excluded_folders is not None else [app_data_dir()]
        resolved = validate_backup_folder(
            folder,
            watched_folder=chosen_watched,
            excluded_folders=excluded,
            system_drive=system_drive,
        )

    return _write_data(
        config_path,
        watched_folder=str(chosen_watched.resolve()) if chosen_watched is not None else None,
        backup_folder=str(resolved) if resolved is not None else None,
        backup_setup_complete=True,
    )


def resolve_watched_folder(folder: Path | None, path: Path | None = None) -> Path:
    """Prefer an explicit folder, otherwise use the saved first-run choice."""
    if folder is not None:
        return Path(folder).resolve()
    saved = load_config(path).watched_folder
    if saved is None:
        raise ValueError("no watched folder configured")
    return saved.resolve()


def ensure_watched_folder(
    path: Path | None = None, *, dialog: FolderDialog | None = None
) -> AppConfig | None:
    """Prompt only on first run, then reuse the saved folder."""
    config = load_config(path)
    if config.watched_folder is not None:
        return config

    from .folder_picker import native_folder_dialog

    selected = (dialog or native_folder_dialog)()
    if not selected:
        return None
    return save_watched_folder(Path(selected), config.path)


def ensure_backup_folder(
    path: Path | None = None,
    *,
    dialog: FolderDialog | None = None,
    excluded_folders: Iterable[Path] | None = None,
    system_drive: str | None = None,
) -> AppConfig:
    """Ask once for a second-drive backup folder, then reuse the choice."""
    config = load_config(path)
    if config.backup_setup_complete:
        return config

    from .folder_picker import native_folder_dialog

    selected = (dialog or native_folder_dialog)(
        title="Choose a backup folder on another local drive"
    )
    return save_backup_folder(
        Path(selected) if selected else None,
        config.path,
        excluded_folders=excluded_folders,
        system_drive=system_drive,
    )


def save_export_folder(
    folder: Path | None,
    path: Path | None = None,
    *,
    watched_folder: Path | None = None,
    excluded_folders: Iterable[Path] | None = None,
) -> AppConfig:
    """Persist a local export folder, or record that setup was declined."""
    config_path = Path(path) if path is not None else default_config_path()
    config = load_config(config_path)
    chosen_watched = watched_folder if watched_folder is not None else config.watched_folder

    resolved: Path | None = None
    if folder is not None:
        excluded = list(excluded_folders) if excluded_folders is not None else [app_data_dir()]
        resolved = validate_export_folder(
            folder,
            watched_folder=chosen_watched,
            excluded_folders=excluded,
        )

    return _write_data(
        config_path,
        watched_folder=str(chosen_watched.resolve()) if chosen_watched is not None else None,
        backup_folder=str(config.backup_folder.resolve()) if config.backup_folder is not None else None,
        backup_setup_complete=config.backup_setup_complete,
        export_folder=str(resolved) if resolved is not None else None,
        export_setup_complete=True,
    )


def ensure_export_folder(
    path: Path | None = None,
    *,
    dialog: FolderDialog | None = None,
    watched_folder: Path | None = None,
    excluded_folders: Iterable[Path] | None = None,
) -> AppConfig:
    """Ask once for a local export folder, then reuse the choice."""
    config = load_config(path)
    if config.export_setup_complete:
        return config

    from .folder_picker import native_folder_dialog

    selected = (dialog or native_folder_dialog)(
        title="Choose a folder for exported history bundles"
    )
    return save_export_folder(
        Path(selected) if selected else None,
        config.path,
        watched_folder=watched_folder,
        excluded_folders=excluded_folders,
    )


def ensure_startup_setup(
    path: Path | None = None,
    *,
    watched_dialog: FolderDialog | None = None,
    backup_dialog: FolderDialog | None = None,
    excluded_folders: Iterable[Path] | None = None,
    system_drive: str | None = None,
) -> AppConfig | None:
    """Prompt for the watched and backup folders on every launch, pre-filled.

    Cancelling a dialog keeps the currently saved choice; on first run, cancelling
    the watched folder means the user chose to exit.
    """
    config = load_config(path)
    from .folder_picker import native_folder_dialog

    selected_watched = (watched_dialog or native_folder_dialog)(
        title="Choose the folder SparklVC should watch",
        initial=config.watched_folder,
    )
    if selected_watched:
        config = save_watched_folder(Path(selected_watched), config.path)
    elif config.watched_folder is None:
        return None

    selected_backup = (backup_dialog or native_folder_dialog)(
        title="Choose a backup folder on another local drive",
        initial=config.backup_folder,
    )
    if selected_backup:
        return save_backup_folder(
            Path(selected_backup),
            config.path,
            watched_folder=config.watched_folder,
            excluded_folders=excluded_folders,
            system_drive=system_drive,
        )
    if config.backup_folder is None and not config.backup_setup_complete:
        return save_backup_folder(None, config.path, watched_folder=config.watched_folder)
    return config


def relative_watched_path(path: Path, watched_folder: Path) -> str | None:
    """Return the POSIX relative path inside the watched folder, or None."""
    try:
        return Path(path).resolve().relative_to(Path(watched_folder).resolve()).as_posix()
    except (ValueError, OSError):
        return None


def is_watched_file(
    path: Path, watched_folder: Path, untracked_files: Iterable[str]
) -> bool:
    """Return True when a file is inside the watched folder and not untracked."""
    relative = relative_watched_path(path, watched_folder)
    if relative is None:
        return False
    return relative not in set(untracked_files)


def save_untracked_files(
    files: Iterable[str | Path], path: Path | None = None
) -> AppConfig:
    """Persist relative paths of design files excluded from watching."""
    config_path = Path(path) if path is not None else default_config_path()
    entries: list[str] = []
    for item in files:
        text = str(item).replace("\\", "/").strip("/")
        parts = Path(text).parts
        if not text or Path(text).is_absolute() or ".." in parts:
            raise ValueError(f"untracked file must be a relative path: {item}")
        entries.append(text)
    return _write_data(config_path, untracked_files=sorted(set(entries)))


def set_file_tracked(
    path: Path,
    watched_folder: Path,
    tracked: bool,
    config_path: Path | None = None,
) -> AppConfig:
    """Add or remove a single file from watching without modifying the file."""
    relative = relative_watched_path(path, watched_folder)
    if relative is None:
        raise ValueError("file is outside the watched folder")
    current = list(load_config(config_path).untracked_files)
    if tracked:
        current = [item for item in current if item != relative]
    elif relative not in current:
        current.append(relative)
    return save_untracked_files(current, config_path)

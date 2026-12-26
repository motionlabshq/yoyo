"""OS-specific startup, tray and paths."""

from .config import (
    AppConfig,
    default_config_path,
    ensure_backup_folder,
    ensure_export_folder,
    ensure_watched_folder,
    load_config,
    resolve_watched_folder,
    save_backup_folder,
    save_export_folder,
    save_watched_folder,
)
from .file_id import file_identity
from .folder_picker import native_folder_dialog
from .installer import InstallResult, ensure_frozen_install, ensure_installed
from .paths import app_data_dir, database_path

__all__ = [
    "AppConfig",
    "app_data_dir",
    "database_path",
    "default_config_path",
    "ensure_backup_folder",
    "ensure_watched_folder",
    "ensure_frozen_install",
    "ensure_installed",
    "file_identity",
    "InstallResult",
    "load_config",
    "native_folder_dialog",
    "resolve_watched_folder",
    "save_backup_folder",
    "save_watched_folder",
]

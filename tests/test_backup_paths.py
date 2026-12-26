from __future__ import annotations

import os
from pathlib import Path

import pytest

from sparklvc.backup.paths import validate_backup_folder


def test_accepts_non_system_local_folder(tmp_path: Path) -> None:
    folder = tmp_path / "backups"
    folder.mkdir()

    assert validate_backup_folder(folder, system_drive="Z:") == folder.resolve()


def test_rejects_system_drive(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="system drive"):
        validate_backup_folder(tmp_path, system_drive=tmp_path.drive)


@pytest.mark.skipif(os.name != "nt", reason="UNC paths are Windows-specific")
def test_rejects_network_path(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="local"):
        validate_backup_folder(Path("\\\\server\\share\\sparklvc"), system_drive="Z:")


def test_rejects_cloud_synced_folder(tmp_path: Path) -> None:
    cloud = tmp_path / "OneDrive"
    cloud.mkdir()

    with pytest.raises(ValueError, match="cloud"):
        validate_backup_folder(cloud, system_drive="Z:")


def test_rejects_overlap_with_watched_or_app_data(tmp_path: Path) -> None:
    app = tmp_path / "app"
    backup = app / "backups"
    backup.mkdir(parents=True)

    with pytest.raises(ValueError, match="watched folder"):
        validate_backup_folder(backup, watched_folder=app, system_drive="Z:")

    with pytest.raises(ValueError, match="app data"):
        validate_backup_folder(backup, excluded_folders=(app,), system_drive="Z:")


def test_rejects_missing_folder(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="does not exist"):
        validate_backup_folder(tmp_path / "missing", system_drive="Z:")

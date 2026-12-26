from __future__ import annotations

import os
from pathlib import Path

import pytest

from sparklvc.export.paths import validate_export_folder


def test_accepts_local_folder_on_system_drive(tmp_path: Path) -> None:
    folder = tmp_path / "exports"
    folder.mkdir()

    assert validate_export_folder(folder) == folder.resolve()


@pytest.mark.skipif(os.name != "nt", reason="UNC paths are Windows-specific")
def test_rejects_network_path() -> None:
    with pytest.raises(ValueError, match="local"):
        validate_export_folder(Path("\\\\server\\share\\sparklvc"))


def test_rejects_cloud_synced_folder(tmp_path: Path) -> None:
    cloud = tmp_path / "Google Drive"
    cloud.mkdir()

    with pytest.raises(ValueError, match="cloud"):
        validate_export_folder(cloud)


def test_rejects_overlap_with_watched_or_app_data(tmp_path: Path) -> None:
    app = tmp_path / "app"
    export = app / "exports"
    export.mkdir(parents=True)

    with pytest.raises(ValueError, match="watched folder"):
        validate_export_folder(export, watched_folder=app)

    with pytest.raises(ValueError, match="app data"):
        validate_export_folder(export, excluded_folders=(app,))


def test_rejects_missing_folder(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="does not exist"):
        validate_export_folder(tmp_path / "missing")

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from sparklvc.export import ExportService
from sparklvc.store import Database, HashMismatchError, ObjectStore


def make_data(tmp_path: Path) -> tuple[Path, Database, ObjectStore]:
    data = tmp_path / "app"
    data.mkdir()
    previews = data / "previews"
    previews.mkdir()
    (data / "staging").mkdir()
    (data / "restored").mkdir()
    (data / "config.json").write_text(
        json.dumps({"schema": 2, "watched_folder": "D:\\designs"}), encoding="utf-8"
    )
    database = Database(data / "sparklvc.db")
    objects = ObjectStore(data / "objects")
    return data, database, objects


def add_version(
    database: Database, objects: ObjectStore, document: Path, payload: bytes, saved_at: str
) -> str:
    sha256 = objects.put_bytes(payload)
    record = database.get_or_create_document(str(document), "af")
    version = database.add_version(record.id, sha256, len(payload), saved_at)
    assert version is not None
    preview = Path(version.preview_path or "")
    return sha256


def test_export_writes_history_bundle_and_json_manifest(tmp_path: Path) -> None:
    data, database, objects = make_data(tmp_path)
    watched = tmp_path / "watched"
    watched.mkdir()
    original = watched / "poster.af"
    original.write_bytes(b"designer original")
    sha256 = add_version(
        database, objects, original, b"first version", "2026-12-21T00:00:00+00:00"
    )
    (data / "previews" / "1.png").write_bytes(b"preview bytes")

    destination = tmp_path / "exports"
    destination.mkdir()
    service = ExportService(
        data, database, watched_folder=watched, excluded_folders=(data,)
    )
    result = service.export_to(destination)

    assert result.path.parent == destination
    assert result.path.name.startswith("SparklVC-export-")
    assert result.manifest_path == result.path / "manifest.json"
    assert (result.path / "sparklvc.db").is_file()
    assert (result.path / "config.json").is_file()
    assert (result.path / "previews" / "1.png").read_bytes() == b"preview bytes"
    assert (
        result.path / "objects" / sha256[:2] / sha256
    ).read_bytes() == b"first version"
    assert not (result.path / "staging").exists()
    assert not (result.path / "restored").exists()
    assert original.read_bytes() == b"designer original"

    manifest = json.loads(result.manifest_path.read_text(encoding="utf-8"))
    assert manifest["schema"] == 1
    assert manifest["exported_at"]
    document = manifest["documents"][0]
    assert document["path"] == str(original)
    version = document["versions"][0]
    assert version["sha256"] == sha256
    assert version["size"] == len(b"first version")
    assert version["saved_at"] == "2026-12-21T00:00:00+00:00"
    assert version["object_path"] == f"objects/{sha256[:2]}/{sha256}"
    assert any(item["path"] == f"objects/{sha256[:2]}/{sha256}" for item in manifest["files"])

    with sqlite3.connect(result.path / "sparklvc.db") as connection:
        assert connection.execute("SELECT COUNT(*) FROM versions").fetchone()[0] == 1


def test_repeated_exports_do_not_overwrite(tmp_path: Path) -> None:
    data, database, objects = make_data(tmp_path)
    add_version(
        database,
        objects,
        tmp_path / "poster.af",
        b"first version",
        "2026-12-21T00:00:00+00:00",
    )
    destination = tmp_path / "exports"
    destination.mkdir()
    service = ExportService(data, database)

    first = service.export_to(destination)
    second = service.export_to(destination)

    assert first.path != second.path
    assert first.manifest_path.is_file()
    assert second.manifest_path.is_file()


def test_export_rejects_corrupt_object(tmp_path: Path) -> None:
    data, database, objects = make_data(tmp_path)
    sha256 = add_version(
        database,
        objects,
        tmp_path / "poster.af",
        b"first version",
        "2026-12-21T00:00:00+00:00",
    )
    objects.path_for(sha256).write_bytes(b"corrupted")
    destination = tmp_path / "exports"
    destination.mkdir()

    service = ExportService(data, database)

    with pytest.raises(HashMismatchError):
        service.export_to(destination)


def test_export_rejects_invalid_destination(tmp_path: Path) -> None:
    data, database, _ = make_data(tmp_path)
    watched = tmp_path / "watched"
    watched.mkdir()
    invalid = watched / "exports"
    invalid.mkdir()

    service = ExportService(data, database, watched_folder=watched)

    with pytest.raises(ValueError, match="watched folder"):
        service.export_to(invalid)
    assert list(invalid.iterdir()) == []

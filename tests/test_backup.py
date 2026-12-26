from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from types import SimpleNamespace

import pytest

from sparklvc.backup import BackupScheduler, BackupService, check_disk_space
from sparklvc.store import Database, HashMismatchError, ObjectStore


def make_data(tmp_path: Path) -> tuple[Path, Database, ObjectStore]:
    data = tmp_path / "app"
    data.mkdir()
    (data / "previews").mkdir()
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
    return sha256


def test_backup_copies_app_data_and_leaves_watched_files_untouched(tmp_path: Path) -> None:
    data, database, objects = make_data(tmp_path)
    watched = tmp_path / "watched"
    watched.mkdir()
    original = watched / "poster.af"
    original.write_bytes(b"designer original")
    sha256 = add_version(
        database, objects, original, b"first version", "2026-12-21T00:00:00+00:00"
    )

    service = BackupService(data, tmp_path / "backup-drive", database=database)
    result = service.backup_once()

    root = tmp_path / "backup-drive" / "SparklVC"
    assert result.destination == root
    assert result.files_copied >= 3
    assert result.bytes_copied > 0
    assert (root / "sparklvc.db").is_file()
    assert (root / "config.json").is_file()
    assert (root / "previews").is_dir()
    assert (root / "objects" / sha256[:2] / sha256).read_bytes() == b"first version"
    assert not (root / "staging").exists()
    assert not (root / "restored").exists()
    assert original.read_bytes() == b"designer original"

    with sqlite3.connect(root / "sparklvc.db") as connection:
        assert connection.execute("SELECT COUNT(*) FROM versions").fetchone()[0] == 1


def test_backup_is_incremental(tmp_path: Path) -> None:
    data, database, objects = make_data(tmp_path)
    document = tmp_path / "poster.af"
    first = add_version(
        database, objects, document, b"first version", "2026-12-21T00:00:00+00:00"
    )
    service = BackupService(data, tmp_path / "backup-drive", database=database)
    service.backup_once()

    second = add_version(
        database, objects, document, b"second version", "2026-12-21T01:00:00+00:00"
    )
    service.backup_once()

    root = tmp_path / "backup-drive" / "SparklVC"
    assert (root / "objects" / first[:2] / first).is_file()
    assert (root / "objects" / second[:2] / second).is_file()
    with sqlite3.connect(root / "sparklvc.db") as connection:
        assert connection.execute("SELECT COUNT(*) FROM versions").fetchone()[0] == 2


def test_backup_rejects_corrupt_object(tmp_path: Path) -> None:
    data, database, objects = make_data(tmp_path)
    sha256 = add_version(
        database,
        objects,
        tmp_path / "poster.af",
        b"first version",
        "2026-12-21T00:00:00+00:00",
    )
    objects.path_for(sha256).write_bytes(b"corrupted")

    service = BackupService(data, tmp_path / "backup-drive", database=database)

    with pytest.raises(HashMismatchError):
        service.backup_once()


def test_low_disk_warning_uses_two_gigabyte_threshold(tmp_path: Path) -> None:
    free = 2 * 1024**3 - 1

    warnings = check_disk_space([tmp_path], usage=lambda path: SimpleNamespace(free=free))

    assert len(warnings) == 1
    assert warnings[0].free_bytes == free
    assert "Low disk space" in warnings[0].message
    assert "2.0 GB" in warnings[0].message


def test_no_low_disk_warning_at_threshold(tmp_path: Path) -> None:
    warnings = check_disk_space(
        [tmp_path], usage=lambda path: SimpleNamespace(free=2 * 1024**3)
    )

    assert warnings == []


def test_scheduler_records_backup_results_and_errors() -> None:
    class FakeService:
        def __init__(self) -> None:
            self.calls = 0
            self.fail = False

        def backup_once(self) -> object:
            self.calls += 1
            if self.fail:
                raise RuntimeError("backup drive missing")
            return object()

    errors: list[Exception] = []
    service = FakeService()
    scheduler = BackupScheduler(service, on_error=errors.append)

    result = scheduler.tick()

    assert service.calls == 1
    assert result is not None
    assert scheduler.last_result is result
    assert scheduler.last_error is None

    service.fail = True
    assert scheduler.tick() is None
    assert scheduler.last_error == "backup drive missing"
    assert len(errors) == 1

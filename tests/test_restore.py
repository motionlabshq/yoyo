from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from sparklvc.store import Database, HashMismatchError, ObjectStore, RestoreService


def make_version(tmp_path: Path) -> tuple[Database, ObjectStore, int, int, bytes]:
    database = Database(tmp_path / "app" / "sparklvc.db")
    objects = ObjectStore(tmp_path / "app" / "objects")
    source = tmp_path / "designs" / "poster.af"
    source.parent.mkdir(parents=True, exist_ok=True)
    data = b"design bytes" * 100
    source.write_bytes(data)
    sha256, size = objects.put_file(source)
    document = database.get_or_create_document(str(source), "af")
    version = database.add_version(document.id, sha256, size, "2026-12-21T10:00:00+00:00")
    assert version is not None
    return database, objects, document.id, version.id, data


def test_restore_writes_verified_copy_outside_the_source_folder(tmp_path: Path) -> None:
    database, objects, document_id, version_id, data = make_version(tmp_path)
    restored_dir = tmp_path / "restored"
    service = RestoreService(database, objects, restored_dir)

    copy = service.restore(document_id, version_id, stamp="2026-12-21 1430")

    assert copy.path == restored_dir / "poster (restored 2026-12-21 1430).af"
    assert copy.path.read_bytes() == data
    assert copy.sha256 == hashlib.sha256(data).hexdigest()
    assert copy.size == len(data)
    assert copy.overwritten is False
    database.close()


def test_restore_never_overwrites_an_existing_copy(tmp_path: Path) -> None:
    database, objects, document_id, version_id, data = make_version(tmp_path)
    restored_dir = tmp_path / "restored"
    restored_dir.mkdir(parents=True, exist_ok=True)
    first = restored_dir / "poster (restored 2026-12-21 1430).af"
    first.write_bytes(b"previous restore")
    service = RestoreService(database, objects, restored_dir)

    copy = service.restore(document_id, version_id, stamp="2026-12-21 1430")

    assert copy.path == restored_dir / "poster (restored 2026-12-21 1430) (2).af"
    assert copy.path.read_bytes() == data
    assert first.read_bytes() == b"previous restore"
    database.close()


def test_corrupt_object_does_not_create_a_restored_copy(tmp_path: Path) -> None:
    database, objects, document_id, version_id, _ = make_version(tmp_path)
    version = database.get_version(version_id)
    assert version is not None
    objects.path_for(version.sha256).write_bytes(b"tampered")
    restored_dir = tmp_path / "restored"
    service = RestoreService(database, objects, restored_dir)

    with pytest.raises(HashMismatchError):
        service.restore(document_id, version_id, stamp="2026-12-21 1430")

    assert not restored_dir.exists() or not any(restored_dir.iterdir())
    database.close()


def test_restore_rejects_a_version_from_another_document(tmp_path: Path) -> None:
    database, objects, document_id, version_id, _ = make_version(tmp_path)
    other = database.get_or_create_document(str(tmp_path / "other.af"), "af")
    service = RestoreService(database, objects, tmp_path / "restored")

    with pytest.raises(ValueError):
        service.restore(other.id, version_id, stamp="2026-12-21 1430")

    assert document_id != other.id
    database.close()

from __future__ import annotations

from pathlib import Path

from sparklvc.store import Database


def test_rename_by_file_id_keeps_document_and_versions(tmp_path: Path) -> None:
    database = Database(tmp_path / "app" / "sparklvc.db")
    try:
        file_id = "volume-index-1"
        original = database.get_or_create_document(
            r"C:\designs\poster.af", "af", file_id
        )
        database.add_version(original.id, "a" * 64, 10, "2026-12-21T10:00:00+00:00")

        renamed = database.get_or_create_document(
            r"C:\designs\poster-final.af", "af", file_id
        )

        assert renamed.id == original.id
        assert renamed.path == r"C:\designs\poster-final.af"
        assert renamed.file_id == file_id
        assert database.find_document_by_file_id(file_id) == renamed
        assert len(database.list_versions(renamed.id)) == 1
    finally:
        database.close()


def test_existing_document_gains_file_id(tmp_path: Path) -> None:
    database = Database(tmp_path / "app" / "sparklvc.db")
    try:
        path = r"C:\designs\poster.af"
        without_id = database.get_or_create_document(path, "af")
        assert without_id.file_id is None

        with_id = database.get_or_create_document(path, "af", "volume-index-2")

        assert with_id.id == without_id.id
        assert with_id.file_id == "volume-index-2"
    finally:
        database.close()

from __future__ import annotations

import time
from pathlib import Path

from sparklvc.agent.capture import CaptureService, start_capture_watching
from sparklvc.store import Database, ObjectStore


def test_rename_keeps_the_same_document_and_history(tmp_path: Path) -> None:
    folder = tmp_path / "watched"
    folder.mkdir()
    service = CaptureService(
        database=Database(tmp_path / "app" / "sparklvc.db"),
        objects=ObjectStore(tmp_path / "app" / "objects"),
        staging_dir=tmp_path / "staging",
        stable_seconds=0.0,
        poll_interval=0.0,
    )
    watcher = start_capture_watching(
        folder, service, excluded_folders=(tmp_path / "app",)
    )

    try:
        original = folder / "poster.af"
        original.write_bytes(b"identical bytes")
        deadline = time.monotonic() + 10.0
        while time.monotonic() < deadline and not service.database.list_documents():
            time.sleep(0.05)
        documents = service.database.list_documents()
        assert len(documents) == 1
        document_id = documents[0].id

        renamed = folder / "poster-final.af"
        original.rename(renamed)
        deadline = time.monotonic() + 10.0
        while time.monotonic() < deadline:
            current = service.database.get_document_by_path(str(renamed))
            if current is not None:
                break
            time.sleep(0.05)
        else:
            raise AssertionError("renamed path was not recorded")

        assert current.id == document_id
        assert len(service.database.list_versions(current.id)) == 1
    finally:
        watcher.stop()
        service.database.close()

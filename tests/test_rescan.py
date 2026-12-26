from __future__ import annotations

import logging
import sqlite3
from pathlib import Path

import pytest

from sparklvc.agent.rescan import rescan_folder
from sparklvc.agent.capture import CaptureService
from sparklvc.store import Database, ObjectStore


def make_service(tmp_path: Path) -> CaptureService:
    return CaptureService(
        database=Database(tmp_path / "app" / "sparklvc.db"),
        objects=ObjectStore(tmp_path / "app" / "objects"),
        staging_dir=tmp_path / "staging",
        stable_seconds=0.0,
        poll_interval=0.0,
    )


def test_rescan_captures_existing_files_and_skips_duplicates(tmp_path: Path) -> None:
    folder = tmp_path / "watched"
    (folder / "nested").mkdir(parents=True)
    (folder / "poster.af").write_bytes(b"first")
    (folder / "nested" / "card.psd").write_bytes(b"second")
    (folder / "~$poster.af").write_bytes(b"lock")
    service = make_service(tmp_path)

    first_run = rescan_folder(folder, service, excluded_folders=(tmp_path / "app",))
    second_run = rescan_folder(folder, service, excluded_folders=(tmp_path / "app",))

    assert len(first_run) == 2
    assert {item.status for item in first_run} == {"created"}
    assert len(second_run) == 2
    assert {item.status for item in second_run} == {"duplicate"}
    assert len(service.database.list_documents()) == 2
    service.database.close()


def test_rescan_retries_failed_file_and_continues_after_another_failure(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    folder = tmp_path / "watched"
    folder.mkdir()
    retry_file = folder / "retry.af"
    failed_file = folder / "failed.psd"
    retry_file.write_bytes(b"retry")
    failed_file.write_bytes(b"failed")
    service = make_service(tmp_path)
    original_capture = service.capture
    attempts: dict[str, int] = {}

    def flaky_capture(path: Path):
        attempts[path.name] = attempts.get(path.name, 0) + 1
        if path.name == "retry.af" and attempts[path.name] == 1:
            raise sqlite3.OperationalError("database is locked")
        if path.name == "failed.psd":
            raise PermissionError("file is unavailable")
        return original_capture(path)

    service.capture = flaky_capture  # type: ignore[method-assign]
    with caplog.at_level(logging.WARNING):
        results = rescan_folder(
            folder,
            service,
            excluded_folders=(tmp_path / "app",),
            retries=1,
            retry_delay=0,
        )

    assert len(results) == 1
    assert results[0].status == "created"
    assert attempts == {"failed.psd": 2, "retry.af": 2}
    assert "database is locked" in caplog.text
    assert "will be retried during the next startup rescan" in caplog.text
    service.database.close()


def test_rescan_ignores_excluded_folder(tmp_path: Path) -> None:
    folder = tmp_path / "watched"
    excluded = folder / "SparklVC"
    excluded.mkdir(parents=True)
    (excluded / "hidden.af").write_bytes(b"hidden")
    service = make_service(tmp_path)

    results = rescan_folder(folder, service, excluded_folders=(excluded,))

    assert results == []
    assert service.database.list_documents() == []
    service.database.close()

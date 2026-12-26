from __future__ import annotations

import sqlite3
import threading
import time
from pathlib import Path

from sparklvc.store import Database, Version


def make_database(tmp_path: Path) -> Database:
    return Database(tmp_path / "app" / "sparklvc.db")


def test_initializes_wal_schema(tmp_path: Path) -> None:
    database = make_database(tmp_path)
    try:
        journal_mode = database.connection.execute("PRAGMA journal_mode").fetchone()[0]
        assert journal_mode.lower() == "wal"

        tables = {
            row[0]
            for row in database.connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
        assert {"documents", "versions"} <= tables
    finally:
        database.close()


def test_concurrent_database_writer_waits_for_existing_write_lock(tmp_path: Path) -> None:
    path = tmp_path / "app" / "sparklvc.db"
    first = Database(path)
    second = Database(path, busy_timeout_ms=2_000)
    document = first.get_or_create_document("poster.af", "af")
    blocker = sqlite3.connect(path, timeout=1, isolation_level=None)
    blocker.execute("BEGIN IMMEDIATE")
    started = threading.Event()
    result: list[object] = []
    failures: list[BaseException] = []

    def write_from_second_connection() -> None:
        started.set()
        try:
            result.append(
                second.add_version(
                    document.id,
                    "c" * 64,
                    100,
                    "2026-12-23T10:00:00+00:00",
                )
            )
        except BaseException as exc:
            failures.append(exc)

    writer = threading.Thread(target=write_from_second_connection)
    try:
        assert second.connection.execute("PRAGMA busy_timeout").fetchone()[0] == 2_000
        assert first.connection.execute("PRAGMA busy_timeout").fetchone()[0] == 30_000
        writer.start()
        assert started.wait(timeout=1)
        time.sleep(0.2)
        blocker.execute("ROLLBACK")
        writer.join(timeout=3)

        assert not writer.is_alive()
        assert failures == []
        assert len(result) == 1
        assert result[0] is not None
        assert len(first.list_versions(document.id)) == 1
    finally:
        if writer.is_alive():
            blocker.execute("ROLLBACK")
            writer.join(timeout=3)
        blocker.close()
        first.close()
        second.close()


def test_locked_write_rolls_back_so_connection_can_retry(tmp_path: Path) -> None:
    path = tmp_path / "app" / "sparklvc.db"
    database = Database(path, busy_timeout_ms=50)
    document = database.get_or_create_document("poster.af", "af")
    blocker = sqlite3.connect(path, timeout=1, isolation_level=None)
    blocker.execute("BEGIN IMMEDIATE")

    try:
        try:
            database.add_version(
                document.id,
                "d" * 64,
                100,
                "2026-12-23T10:00:00+00:00",
            )
        except sqlite3.OperationalError as exc:
            assert "locked" in str(exc).lower()
        else:
            raise AssertionError("write should time out while the other writer holds a lock")
        assert database.connection.in_transaction is False

        blocker.execute("ROLLBACK")
        version = database.add_version(
            document.id,
            "d" * 64,
            100,
            "2026-12-23T10:00:00+00:00",
        )
        assert version is not None
    finally:
        if database.connection.in_transaction:
            database.connection.rollback()
        try:
            blocker.execute("ROLLBACK")
        except sqlite3.OperationalError:
            pass
        blocker.close()
        database.close()


def test_document_reuse_and_version_deduplication(tmp_path: Path) -> None:
    database = make_database(tmp_path)
    try:
        path = r"C:\designs\poster.psd"
        first = database.get_or_create_document(path, "psd")
        again = database.get_or_create_document(path, "psd")
        assert again.id == first.id

        saved_at = "2026-12-21T10:00:00+00:00"
        version = database.add_version(
            first.id,
            "a" * 64,
            100,
            saved_at,
            preview_status="missing",
        )
        assert version is not None

        duplicate = database.add_version(
            first.id,
            "a" * 64,
            100,
            "2026-12-21T10:00:01+00:00",
            preview_status="missing",
        )
        assert duplicate is None

        second = database.add_version(
            first.id,
            "b" * 64,
            240,
            "2026-12-21T10:05:00+00:00",
            preview_path="previews/b.png",
            preview_status="ok",
            width=800,
            height=600,
        )
        assert second is not None
        assert isinstance(second, Version)

        versions = database.list_versions(first.id)
        assert [item.sha256 for item in versions] == ["a" * 64, "b" * 64]
        assert versions[1].preview_status == "ok"
        assert (versions[1].width, versions[1].height) == (800, 600)
        assert database.list_documents() == [first]
    finally:
        database.close()

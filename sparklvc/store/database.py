"""SQLite metadata store for documents and immutable versions."""

from __future__ import annotations

import os
import sqlite3
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

PREVIEW_STATUSES = ("ok", "low_res", "missing")
DEFAULT_BUSY_TIMEOUT_MS = 30_000


def _database_is_local(path: Path) -> bool:
    """WAL requires local filesystem locking; avoid it on network volumes."""
    value = str(path)
    if value.startswith(("\\\\", "//")):
        return False
    if os.name == "nt":
        try:
            import ctypes

            root = path.resolve().anchor
            if not root:
                return False
            drive_type = ctypes.windll.kernel32.GetDriveTypeW(root)
            # DRIVE_REMOVABLE, DRIVE_FIXED, DRIVE_RAMDISK
            return drive_type in (2, 3, 6)
        except (AttributeError, OSError):
            return False
    return True


@dataclass(frozen=True)
class Document:
    id: int
    path: str
    format: str
    created_at: str
    file_id: str | None = None


@dataclass(frozen=True)
class Version:
    id: int
    document_id: int
    sha256: str
    size: int
    saved_at: str
    preview_path: str | None
    preview_status: str
    width: int | None
    height: int | None


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Database:
    """Owns the SQLite connection and the SparklVC schema."""

    SCHEMA = """
    CREATE TABLE IF NOT EXISTS documents (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        path TEXT NOT NULL UNIQUE,
        format TEXT NOT NULL,
        file_id TEXT,
        created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS versions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
        sha256 TEXT NOT NULL CHECK(length(sha256) = 64),
        size INTEGER NOT NULL CHECK(size >= 0),
        saved_at TEXT NOT NULL,
        preview_path TEXT,
        preview_status TEXT NOT NULL DEFAULT 'missing'
            CHECK(preview_status IN ('ok', 'low_res', 'missing')),
        width INTEGER,
        height INTEGER,
        UNIQUE(document_id, sha256)
    );

    CREATE INDEX IF NOT EXISTS versions_document_saved_at
        ON versions(document_id, saved_at);
    """

    def __init__(
        self, path: Path, *, busy_timeout_ms: int = DEFAULT_BUSY_TIMEOUT_MS
    ) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.connection = sqlite3.connect(
            self.path,
            timeout=max(0, busy_timeout_ms) / 1000,
            check_same_thread=False,
        )
        self.connection.row_factory = sqlite3.Row
        self.connection.execute(f"PRAGMA busy_timeout={max(0, busy_timeout_ms)}")
        journal_mode = "WAL" if _database_is_local(self.path) else "DELETE"
        self.connection.execute(f"PRAGMA journal_mode={journal_mode}")
        self.connection.execute("PRAGMA foreign_keys=ON")
        self.connection.executescript(self.SCHEMA)

        columns = {
            row[1] for row in self.connection.execute("PRAGMA table_info(documents)")
        }
        if "file_id" not in columns:
            self.connection.execute("ALTER TABLE documents ADD COLUMN file_id TEXT")
        self.connection.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS documents_file_id
            ON documents(file_id) WHERE file_id IS NOT NULL
            """
        )
        self.connection.commit()

    def close(self) -> None:
        with self.lock:
            self.connection.close()

    def backup_to(self, target: Path) -> Path:
        """Write a consistent snapshot of the database to ``target``."""
        target = Path(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        destination = sqlite3.connect(target)
        try:
            with self.lock:
                self.connection.backup(destination)
        finally:
            destination.close()
        return target

    def __enter__(self) -> Database:
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        self.close()

    @staticmethod
    def _document(row: sqlite3.Row) -> Document:
        return Document(
            id=row["id"],
            path=row["path"],
            format=row["format"],
            created_at=row["created_at"],
            file_id=row["file_id"],
        )

    @staticmethod
    def _version(row: sqlite3.Row) -> Version:
        return Version(
            id=row["id"],
            document_id=row["document_id"],
            sha256=row["sha256"],
            size=row["size"],
            saved_at=row["saved_at"],
            preview_path=row["preview_path"],
            preview_status=row["preview_status"],
            width=row["width"],
            height=row["height"],
        )

    def _fetch(self, document_id: int) -> Document:
        row = self.connection.execute(
            "SELECT * FROM documents WHERE id = ?", (document_id,)
        ).fetchone()
        assert row is not None
        return self._document(row)

    def get_or_create_document(
        self, path: str, file_format: str, file_id: str | None = None
    ) -> Document:
        with self.lock:
            row = None
            if file_id is not None:
                row = self.connection.execute(
                    "SELECT * FROM documents WHERE file_id = ?", (file_id,)
                ).fetchone()

            if row is None:
                row = self.connection.execute(
                    "SELECT * FROM documents WHERE path = ?", (path,)
                ).fetchone()

            if row is None:
                try:
                    cursor = self.connection.execute(
                        """
                        INSERT INTO documents (path, format, file_id, created_at)
                        VALUES (?, ?, ?, ?)
                        """,
                        (path, file_format, file_id, utc_now()),
                    )
                    self.connection.commit()
                except BaseException:
                    self.connection.rollback()
                    raise
                return self._fetch(cursor.lastrowid)

            changes: dict[str, object] = {}
            if row["path"] != path:
                changes["path"] = path
            if row["format"] != file_format:
                changes["format"] = file_format
            if file_id is not None and row["file_id"] != file_id:
                changes["file_id"] = file_id

            if changes:
                assignments = ", ".join(f"{column} = ?" for column in changes)
                try:
                    self.connection.execute(
                        f"UPDATE documents SET {assignments} WHERE id = ?",
                        (*changes.values(), row["id"]),
                    )
                    self.connection.commit()
                except BaseException:
                    self.connection.rollback()
                    raise

            return self._fetch(row["id"])

    def add_version(
        self,
        document_id: int,
        sha256: str,
        size: int,
        saved_at: str,
        *,
        preview_path: str | None = None,
        preview_status: str = "missing",
        width: int | None = None,
        height: int | None = None,
    ) -> Version | None:
        """Insert a version, or return ``None`` for identical content."""
        if preview_status not in PREVIEW_STATUSES:
            raise ValueError(f"invalid preview status: {preview_status}")

        with self.lock:
            try:
                cursor = self.connection.execute(
                    """
                    INSERT INTO versions (
                        document_id, sha256, size, saved_at,
                        preview_path, preview_status, width, height
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        document_id,
                        sha256,
                        size,
                        saved_at,
                        preview_path,
                        preview_status,
                        width,
                        height,
                    ),
                )
                self.connection.commit()
            except sqlite3.IntegrityError:
                self.connection.rollback()
                return None
            except BaseException:
                self.connection.rollback()
                raise
            row = self.connection.execute(
                "SELECT * FROM versions WHERE id = ?", (cursor.lastrowid,)
            ).fetchone()
            assert row is not None
            return self._version(row)

    def update_preview(
        self,
        version_id: int,
        preview_path: str,
        preview_status: str,
        width: int | None,
        height: int | None,
    ) -> None:
        """Record a preview result for one version."""
        if preview_status not in PREVIEW_STATUSES:
            raise ValueError(f"invalid preview status: {preview_status}")

        with self.lock:
            try:
                self.connection.execute(
                    """
                    UPDATE versions
                    SET preview_path = ?, preview_status = ?, width = ?, height = ?
                    WHERE id = ?
                    """,
                    (preview_path, preview_status, width, height, version_id),
                )
                self.connection.commit()
            except BaseException:
                self.connection.rollback()
                raise

    def list_documents(self) -> list[Document]:
        with self.lock:
            rows = self.connection.execute(
                "SELECT * FROM documents ORDER BY id"
            ).fetchall()
            return [self._document(row) for row in rows]

    def list_versions(self, document_id: int) -> list[Version]:
        with self.lock:
            rows = self.connection.execute(
                "SELECT * FROM versions WHERE document_id = ? ORDER BY saved_at, id",
                (document_id,),
            ).fetchall()
            return [self._version(row) for row in rows]

    def get_document_by_path(self, path: str) -> Document | None:
        with self.lock:
            row = self.connection.execute(
                "SELECT * FROM documents WHERE path = ?", (path,)
            ).fetchone()
            return None if row is None else self._document(row)

    def get_document(self, document_id: int) -> Document | None:
        with self.lock:
            row = self.connection.execute(
                "SELECT * FROM documents WHERE id = ?", (document_id,)
            ).fetchone()
            return None if row is None else self._document(row)

    def get_version(self, version_id: int) -> Version | None:
        with self.lock:
            row = self.connection.execute(
                "SELECT * FROM versions WHERE id = ?", (version_id,)
            ).fetchone()
            return None if row is None else self._version(row)

    def find_document_by_file_id(self, file_id: str) -> Document | None:
        with self.lock:
            row = self.connection.execute(
                "SELECT * FROM documents WHERE file_id = ?", (file_id,)
            ).fetchone()
            return None if row is None else self._document(row)

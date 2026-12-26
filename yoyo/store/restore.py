"""Restore immutable versions as new files outside the watched folder."""

from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .database import Database
from .objects import CHUNK_SIZE, HashMismatchError, ObjectStore


@dataclass(frozen=True)
class RestoredCopy:
    """Description of a newly written restored file."""

    path: Path
    version_id: int
    sha256: str
    size: int
    overwritten: bool = False


class RestoreService:
    """Copies a verified stored object to a new, automatically named file."""

    def __init__(self, database: Database, objects: ObjectStore, restored_dir: Path) -> None:
        self.database = database
        self.objects = objects
        self.restored_dir = Path(restored_dir)

    def restore(
        self, document_id: int, version_id: int, *, stamp: str | None = None
    ) -> RestoredCopy:
        document = self.database.get_document(document_id)
        if document is None:
            raise ValueError("document not found")

        version = self.database.get_version(version_id)
        if version is None or version.document_id != document_id:
            raise ValueError("version not found for this document")

        source = self.objects.get_path(version.sha256)
        destination = self._destination(document.path, stamp)
        self.restored_dir.mkdir(parents=True, exist_ok=True)

        digest = hashlib.sha256()
        copied = 0
        created = False
        try:
            with source.open("rb") as reader, destination.open("xb") as writer:
                created = True
                while chunk := reader.read(CHUNK_SIZE):
                    digest.update(chunk)
                    writer.write(chunk)
                    copied += len(chunk)
                writer.flush()
                os.fsync(writer.fileno())
        except FileExistsError:
            raise
        except BaseException:
            if created:
                destination.unlink(missing_ok=True)
            raise

        if digest.hexdigest() != version.sha256 or copied != version.size:
            destination.unlink(missing_ok=True)
            raise HashMismatchError(f"restored copy failed verification: {destination}")

        return RestoredCopy(
            path=destination,
            version_id=version.id,
            sha256=version.sha256,
            size=version.size,
        )

    def _destination(self, document_path: str, stamp: str | None) -> Path:
        source = Path(document_path)
        timestamp = stamp or datetime.now().strftime("%Y-%m-%d %H%M")
        basename = f"{source.stem} (restored {timestamp})"
        candidate = self.restored_dir / f"{basename}{source.suffix}"
        counter = 2
        while candidate.exists():
            candidate = self.restored_dir / f"{basename} ({counter}){source.suffix}"
            counter += 1
        return candidate

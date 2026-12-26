"""Export SparklVC history as a portable bundle with a JSON manifest."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from ..store import Database, HashMismatchError, utc_now
from .paths import validate_export_folder

CHUNK_SIZE = 1024 * 1024
MANAGED_FILES = ("config.json",)
MANAGED_DIRS = ("objects", "previews")


@dataclass(frozen=True)
class ExportResult:
    path: Path
    manifest_path: Path
    files_copied: int
    bytes_copied: int
    exported_at: str


class ExportService:
    """Write a new history bundle without modifying designer files."""

    def __init__(
        self,
        data_dir: Path,
        database: Database,
        *,
        watched_folder: Path | None = None,
        excluded_folders: Iterable[Path] | None = None,
    ) -> None:
        self.data_dir = Path(data_dir)
        self.database = database
        self.watched_folder = watched_folder
        self.excluded_folders = excluded_folders

    def export_to(self, destination: Path) -> ExportResult:
        root = validate_export_folder(
            destination,
            watched_folder=self.watched_folder,
            excluded_folders=self.excluded_folders,
        )
        stamp = datetime.now(timezone.utc).strftime("SparklVC-export-%Y-%m-%d-%H%M-")
        path = Path(tempfile.mkdtemp(prefix=stamp, dir=root))
        exported_at = utc_now()
        files: list[dict[str, object]] = []

        try:
            database_copy = path / self.database.path.name
            self.database.backup_to(database_copy)
            self._record_file(database_copy, path, files)

            for name in MANAGED_FILES:
                source = self.data_dir / name
                if source.is_file():
                    target = path / name
                    shutil.copy2(source, target)
                    self._record_file(target, path, files)

            for name in MANAGED_DIRS:
                source = self.data_dir / name
                if source.is_dir():
                    self._copy_tree(source, path / name, path, files, verify=name == "objects")

            manifest = self._build_manifest(files, exported_at)
            manifest_path = path / "manifest.json"
            self._write_manifest(manifest_path, manifest)
        except Exception:
            shutil.rmtree(path, ignore_errors=True)
            raise

        return ExportResult(
            path=path,
            manifest_path=manifest_path,
            files_copied=len(files),
            bytes_copied=sum(int(item["size"]) for item in files),
            exported_at=exported_at,
        )

    def _copy_tree(
        self,
        source: Path,
        target: Path,
        root: Path,
        files: list[dict[str, object]],
        *,
        verify: bool,
    ) -> None:
        target.mkdir(parents=True, exist_ok=True)
        for item in sorted(source.rglob("*")):
            if not item.is_file() or item.name.startswith("."):
                continue
            destination = target / item.relative_to(source)
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(item, destination)
            if verify and len(item.name) == 64:
                self._verify_object(destination)
            self._record_file(destination, root, files)

    @staticmethod
    def _record_file(
        path: Path, root: Path, files: list[dict[str, object]]
    ) -> None:
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(CHUNK_SIZE), b""):
                digest.update(chunk)
        files.append(
            {
                "path": path.relative_to(root).as_posix(),
                "sha256": digest.hexdigest(),
                "size": path.stat().st_size,
            }
        )

    @staticmethod
    def _verify_object(path: Path) -> None:
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(CHUNK_SIZE), b""):
                digest.update(chunk)
        if digest.hexdigest() != path.name:
            raise HashMismatchError(f"exported object {path.name} is corrupt")

    def _build_manifest(
        self, files: list[dict[str, object]], exported_at: str
    ) -> dict[str, object]:
        documents: list[dict[str, object]] = []
        for document in self.database.list_documents():
            versions: list[dict[str, object]] = []
            for version in self.database.list_versions(document.id):
                preview = (
                    f"previews/{version.id}.png"
                    if version.preview_path
                    and (self.data_dir / "previews" / f"{version.id}.png").is_file()
                    else None
                )
                versions.append(
                    {
                        "id": version.id,
                        "saved_at": version.saved_at,
                        "sha256": version.sha256,
                        "size": version.size,
                        "preview_status": version.preview_status,
                        "width": version.width,
                        "height": version.height,
                        "object_path": f"objects/{version.sha256[:2]}/{version.sha256}",
                        "preview_path": preview,
                    }
                )
            documents.append(
                {
                    "id": document.id,
                    "path": document.path,
                    "format": document.format,
                    "file_id": document.file_id,
                    "created_at": document.created_at,
                    "versions": versions,
                }
            )
        return {
            "schema": 1,
            "exported_at": exported_at,
            "documents": documents,
            "files": sorted(files, key=lambda item: str(item["path"])),
        }

    @staticmethod
    def _write_manifest(path: Path, manifest: dict[str, object]) -> None:
        descriptor, temporary = tempfile.mkstemp(
            prefix=".manifest.", suffix=".json", dir=path.parent
        )
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                json.dump(manifest, handle, indent=2)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

"""Preview processing that runs outside the capture path.

Every extraction is attempted with a timeout. A failed or timed-out preview is
recorded as ``missing`` and never prevents the version itself from being kept.
"""

from __future__ import annotations

import logging
import os
import tempfile
from collections.abc import Callable, Mapping
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import dataclass
from pathlib import Path

from ..store import Database, HashMismatchError, ObjectStore, Version
from . import PreviewResult, PreviewStatus
from .af import MISSING_REASON, extract_preview

logger = logging.getLogger(__name__)

Extractor = Callable[[Path, Path], PreviewResult]

FORMAT_HINTS: dict[str, str] = {
    "af": MISSING_REASON,
    "afdesign": MISSING_REASON,
    "afphoto": MISSING_REASON,
}

DEFAULT_EXTRACTORS: dict[str, Extractor] = {
    "af": extract_preview,
    "afdesign": extract_preview,
    "afphoto": extract_preview,
}


@dataclass(frozen=True)
class PreviewOutcome:
    """Result of one preview attempt."""

    version_id: int
    status: PreviewStatus
    reason: str | None = None
    error: str | None = None


class PreviewService:
    """Creates previews for stored versions that do not have one yet."""

    def __init__(
        self,
        database: Database,
        objects: ObjectStore,
        previews_dir: Path,
        *,
        extractors: Mapping[str, Extractor] | None = None,
        timeout: float = 30.0,
    ) -> None:
        self.database = database
        self.objects = objects
        self.previews_dir = Path(previews_dir)
        self.extractors = dict(DEFAULT_EXTRACTORS if extractors is None else extractors)
        self.timeout = timeout
        self.work_dir = self.previews_dir / ".work"
        self.previews_dir.mkdir(parents=True, exist_ok=True)
        self.work_dir.mkdir(parents=True, exist_ok=True)

    def reason_path(self, version_id: int) -> Path:
        return self.previews_dir / "reasons" / f"{version_id}.txt"

    def read_reason(self, version_id: int) -> str | None:
        path = self.reason_path(version_id)
        return path.read_text(encoding="utf-8") if path.is_file() else None

    def process_version(self, version_id: int) -> PreviewOutcome | None:
        version = self.database.get_version(version_id)
        if version is None or version.preview_path is not None:
            return None
        document = self.database.get_document(version.document_id)
        if document is None:
            return None
        extractor = self.extractors.get(document.format.lower())
        if extractor is None:
            return None
        return self._process_one(document.format, version, extractor)

    def process_all(self) -> list[PreviewOutcome]:
        outcomes: list[PreviewOutcome] = []

        for document in self.database.list_documents():
            extractor = self.extractors.get(document.format.lower())
            if extractor is None:
                continue

            for version in self.database.list_versions(document.id):
                if version.preview_path is not None:
                    continue
                outcomes.append(self._process_one(document.format, version, extractor))

        return outcomes

    def _process_one(
        self, file_format: str, version: Version, extractor: Extractor
    ) -> PreviewOutcome:
        hint = FORMAT_HINTS.get(file_format.lower(), "Preview could not be created.")
        descriptor, temporary_name = tempfile.mkstemp(
            prefix=f"{version.id}.", suffix=".png", dir=self.work_dir
        )
        os.close(descriptor)
        temporary = Path(temporary_name)

        try:
            try:
                source = self.objects.get_path(version.sha256)
            except (FileNotFoundError, HashMismatchError, ValueError, OSError) as exc:
                return self._record_failure(
                    version,
                    f"Stored source is unavailable: {exc}",
                    hint,
                    error=f"Stored source is unavailable: {exc}",
                )

            try:
                with ThreadPoolExecutor(max_workers=1) as pool:
                    future = pool.submit(extractor, source, temporary)
                    result = future.result(timeout=self.timeout)
            except FutureTimeout:
                message = f"Preview timeout after {self.timeout:g}s"
                return self._record_failure(version, message, hint, error=message)
            except Exception as exc:  # A preview failure must never stop capture.
                logger.warning("preview failed for version %s: %s", version.id, exc)
                message = f"Preview could not be created: {exc}"
                return self._record_failure(version, message, hint, error=message)

            if result.status not in ("ok", "low_res", "missing"):
                message = f"Extractor returned unknown status {result.status!r}"
                return self._record_failure(version, message, hint, error=message)

            if result.status == "missing":
                return self._record_failure(
                    version, result.reason or hint, hint, error=None
                )

            image_path = Path(result.image_path) if result.image_path else temporary
            if not image_path.is_file():
                message = "Extractor did not produce an image"
                return self._record_failure(version, message, hint, error=message)

            destination = self.previews_dir / f"{version.id}.png"
            if image_path != destination:
                os.replace(image_path, destination)

            self.database.update_preview(
                version.id,
                str(destination),
                result.status,
                result.width,
                result.height,
            )
            if result.reason:
                self._write_reason(version.id, result.reason)
            else:
                self._remove_reason(version.id)

            return PreviewOutcome(version.id, result.status, result.reason, None)
        finally:
            if temporary.exists():
                try:
                    temporary.unlink()
                except OSError as exc:  # A late worker may still hold the file.
                    logger.debug("could not remove preview temp %s: %s", temporary, exc)

    def _record_failure(
        self, version: Version, reason: str, hint: str, *, error: str | None = None
    ) -> PreviewOutcome:
        message = reason if hint in reason else f"{reason} {hint}"
        logger.warning("preview missing for version %s: %s", version.id, message)
        self.database.update_preview(version.id, "", "missing", None, None)
        self._write_reason(version.id, message)
        return PreviewOutcome(
            version_id=version.id,
            status="missing",
            reason=message,
            error=error,
        )

    def _write_reason(self, version_id: int, reason: str) -> None:
        path = self.reason_path(version_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(reason, encoding="utf-8")

    def _remove_reason(self, version_id: int) -> None:
        self.reason_path(version_id).unlink(missing_ok=True)

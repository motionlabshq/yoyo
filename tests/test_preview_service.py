from __future__ import annotations

import time
from pathlib import Path

import pytest

from sparklvc.previews import PreviewResult
from sparklvc.previews.af import extract_preview
from sparklvc.previews.service import PreviewService
from sparklvc.store import Database, ObjectStore

SAMPLE = Path(__file__).resolve().parents[1] / "samples" / "Instagram.af"


def make_service(tmp_path: Path, **kwargs: object) -> PreviewService:
    database = Database(tmp_path / "app" / "sparklvc.db")
    objects = ObjectStore(tmp_path / "app" / "objects")
    return PreviewService(
        database=database,
        objects=objects,
        previews_dir=tmp_path / "previews",
        **kwargs,
    )


def add_version(service: PreviewService, file_format: str, data: bytes) -> int:
    sha256 = service.objects.put_bytes(data)
    size = len(data)
    document = service.database.get_or_create_document("poster." + file_format, file_format)
    version = service.database.add_version(
        document.id, sha256, size, "2026-12-21T10:00:00+00:00"
    )
    assert version is not None
    return version.id


@pytest.mark.skipif(not SAMPLE.exists(), reason="real Affinity sample not present")
def test_processes_real_af_preview(tmp_path: Path) -> None:
    service = make_service(tmp_path)
    version_id = add_version(service, "af", SAMPLE.read_bytes())

    outcomes = service.process_all()

    assert len(outcomes) == 1
    version = next(item for item in service.database.list_versions(1) if item.id == version_id)
    assert version.preview_status == "low_res"
    assert (version.width, version.height) == (512, 80)
    assert version.preview_path
    assert Path(version.preview_path).exists()
    service.database.close()


def test_missing_preview_is_recorded_once(tmp_path: Path) -> None:
    def missing(_source: Path, _destination: Path) -> PreviewResult:
        return PreviewResult(status="missing", reason="no thumbnail")

    service = make_service(tmp_path, extractors={"af": missing})
    add_version(service, "af", b"no thumbnail here")

    first = service.process_all()
    second = service.process_all()

    assert first[0].status == "missing"
    assert first[0].error is None
    assert second == []
    version = service.database.list_versions(1)[0]
    assert version.preview_path == ""
    service.database.close()


def test_preview_timeout_is_reported_without_raising(tmp_path: Path) -> None:
    def slow(_source: Path, _destination: Path) -> PreviewResult:
        time.sleep(0.2)
        return PreviewResult(status="ok")

    service = make_service(tmp_path, extractors={"af": slow}, timeout=0.01)
    add_version(service, "af", b"slow")

    outcomes = service.process_all()

    assert outcomes[0].status == "missing"
    assert outcomes[0].error is not None
    assert "timeout" in outcomes[0].error.lower()
    service.database.close()


def test_unsupported_format_is_left_unprocessed(tmp_path: Path) -> None:
    service = make_service(tmp_path)
    version_id = add_version(service, "psd", b"not rendered yet")

    assert service.process_all() == []
    version = next(item for item in service.database.list_versions(1) if item.id == version_id)
    assert version.preview_status == "missing"
    service.database.close()


def test_default_extractors_cover_affinity_formats(tmp_path: Path) -> None:
    service = make_service(tmp_path)
    assert set(service.extractors) == {"af", "afdesign", "afphoto"}
    assert service.extractors["af"] is extract_preview


def test_process_version_creates_preview_for_new_capture(tmp_path: Path) -> None:
    service = make_service(tmp_path)
    version_id = add_version(service, "af", b"not a png")

    outcome = service.process_version(version_id)

    assert outcome is not None
    assert outcome.status == "missing"
    version = service.database.get_version(version_id)
    assert version is not None
    assert version.preview_status == "missing"

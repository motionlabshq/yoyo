from __future__ import annotations

import hashlib
import time
from pathlib import Path

import pytest

from sparklvc.agent.capture import CaptureService, start_capture_watching
from sparklvc.store import Database, ObjectStore, Version


@pytest.fixture
def service(tmp_path: Path) -> CaptureService:
    return CaptureService(
        database=Database(tmp_path / "app" / "sparklvc.db"),
        objects=ObjectStore(tmp_path / "app" / "objects"),
        staging_dir=tmp_path / "staging",
        stable_seconds=0.0,
        poll_interval=0.0,
    )


def test_capture_creates_version_and_immutable_object(
    service: CaptureService, tmp_path: Path
) -> None:
    source = tmp_path / "poster.af"
    data = b"first completed save"
    source.write_bytes(data)
    digest = hashlib.sha256(data).hexdigest()

    result = service.capture(source)

    assert result.status == "created"
    assert result.sha256 == digest
    assert isinstance(result.version, Version)
    assert service.objects.path_for(digest).read_bytes() == data
    assert len(service.database.list_versions(result.document.id)) == 1
    assert not list(service.staging_dir.iterdir())
    assert source.read_bytes() == data


def test_identical_content_is_not_a_second_version(
    service: CaptureService, tmp_path: Path
) -> None:
    source = tmp_path / "poster.af"
    source.write_bytes(b"same bytes")

    first = service.capture(source)
    second = service.capture(source)

    assert first.status == "created"
    assert second.status == "duplicate"
    assert second.version is None
    assert len(service.database.list_versions(first.document.id)) == 1


def test_changed_content_creates_second_version(
    service: CaptureService, tmp_path: Path
) -> None:
    source = tmp_path / "poster.af"
    source.write_bytes(b"one")
    first = service.capture(source)

    source.write_bytes(b"two")
    second = service.capture(source)

    assert second.status == "created"
    versions = service.database.list_versions(first.document.id)
    assert len(versions) == 2
    assert versions[0].sha256 != versions[1].sha256


def test_capture_runs_after_capture_hook_for_new_versions(
    service: CaptureService, tmp_path: Path
) -> None:
    seen: list[str] = []
    service.after_capture = lambda result: seen.append(result.status)
    source = tmp_path / "poster.af"
    source.write_bytes(b"one")
    service.capture(source)
    source.write_bytes(b"one")
    service.capture(source)
    source.write_bytes(b"two")
    service.capture(source)

    assert seen == ["created", "created"]


def test_capture_hook_failure_does_not_lose_version(tmp_path: Path) -> None:
    service = CaptureService(
        database=Database(tmp_path / "app" / "sparklvc.db"),
        objects=ObjectStore(tmp_path / "app" / "objects"),
        staging_dir=tmp_path / "staging",
        stable_seconds=0.0,
        poll_interval=0.0,
        after_capture=lambda result: (_ for _ in ()).throw(RuntimeError("boom")),
    )
    source = tmp_path / "poster.af"
    source.write_bytes(b"first completed save")

    result = service.capture(source)

    assert result.status == "created"
    assert len(service.database.list_versions(result.document.id)) == 1


def test_watcher_capture_creates_versions(tmp_path: Path) -> None:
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

    def wait_for_version_count(expected: int, timeout: float = 10.0) -> None:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            documents = service.database.list_documents()
            if documents and len(service.database.list_versions(documents[0].id)) >= expected:
                return
            time.sleep(0.05)
        raise AssertionError(f"expected {expected} versions within {timeout}s")

    try:
        source = folder / "poster.af"
        source.write_bytes(b"save one")
        wait_for_version_count(1)

        source.write_bytes(b"save two")
        wait_for_version_count(2)
    finally:
        watcher.stop()
        service.database.close()

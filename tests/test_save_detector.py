from __future__ import annotations

import os
import shutil
from pathlib import Path

import pytest

from sparklvc.agent.save_detector import (
    FileChangedDuringCopy,
    FileSnapshot,
    capture_stable_file,
    wait_until_stable,
)


def test_waits_until_snapshot_is_stable() -> None:
    path = Path(r"C:\designs\poster.psd")
    times = iter([0.0, 0.0, 0.2, 2.9, 3.0])
    snapshots = iter(
        [
            FileSnapshot(path, 100, 1),
            FileSnapshot(path, 120, 2),
            FileSnapshot(path, 120, 2),
            FileSnapshot(path, 120, 2),
        ]
    )
    sleeps: list[float] = []

    result = wait_until_stable(
        path,
        stable_seconds=3.0,
        poll_interval=0.2,
        timeout=10.0,
        now=lambda: next(times),
        sleep=sleeps.append,
        snapshotter=lambda _: next(snapshots),
        readability_check=lambda _: True,
    )

    assert result == FileSnapshot(path, 120, 2)
    assert sleeps == [0.2, 0.2, 0.2]


def test_unstable_file_times_out() -> None:
    path = Path(r"C:\designs\poster.psd")
    times = iter([0.0, 0.0, 0.5, 1.0, 1.5])
    snapshot_number = 0

    def changing_snapshot(_: Path) -> FileSnapshot:
        nonlocal snapshot_number
        snapshot_number += 1
        return FileSnapshot(path, snapshot_number, snapshot_number)

    with pytest.raises(TimeoutError):
        wait_until_stable(
            path,
            stable_seconds=3.0,
            poll_interval=0.5,
            timeout=1.0,
            now=lambda: next(times),
            sleep=lambda _: None,
            snapshotter=changing_snapshot,
            readability_check=lambda _: True,
        )


def test_capture_copies_stable_source(tmp_path: Path) -> None:
    source = tmp_path / "poster.af"
    source.write_bytes(b"completed save")
    before = source.read_bytes()

    captured = capture_stable_file(
        source,
        tmp_path / "copies",
        stable_seconds=0.0,
        poll_interval=0.0,
    )

    assert captured.attempts == 1
    assert captured.size == len(before)
    assert captured.copy_path.read_bytes() == before
    assert source.read_bytes() == before
    assert captured.copy_path.parent == tmp_path / "copies"


def test_capture_retries_when_source_changes_during_copy(tmp_path: Path) -> None:
    source = tmp_path / "poster.af"
    source.write_bytes(b"first")
    changes = 0

    def flaky_copy(src: Path, destination: Path) -> None:
        nonlocal changes
        shutil.copyfile(src, destination)
        changes += 1
        if changes == 1:
            with src.open("ab") as handle:
                handle.write(b"-changed")
            stat = src.stat()
            os.utime(src, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000_000))

    captured = capture_stable_file(
        source,
        tmp_path / "copies",
        stable_seconds=0.0,
        poll_interval=0.0,
        copy_file=flaky_copy,
    )

    assert captured.attempts == 2
    assert captured.copy_path.read_bytes() == source.read_bytes()


def test_capture_gives_up_after_three_changed_copies(tmp_path: Path) -> None:
    source = tmp_path / "poster.af"
    source.write_bytes(b"first")

    def always_changing(src: Path, destination: Path) -> None:
        shutil.copyfile(src, destination)
        with src.open("ab") as handle:
            handle.write(b"x")
        stat = src.stat()
        os.utime(src, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000_000))

    with pytest.raises(FileChangedDuringCopy):
        capture_stable_file(
            source,
            tmp_path / "copies",
            stable_seconds=0.0,
            poll_interval=0.0,
            max_copy_attempts=3,
            copy_file=always_changing,
        )

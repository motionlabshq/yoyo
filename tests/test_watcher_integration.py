from __future__ import annotations

import time
from pathlib import Path

from sparklvc.agent.watcher import WatchEvent, start_watching


def wait_for(events: list[WatchEvent], kind: str, timeout: float = 5.0) -> WatchEvent:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        for event in events:
            if event.kind == kind:
                return event
        time.sleep(0.05)
    raise AssertionError(f"no {kind!r} event within {timeout}s; saw {[e.kind for e in events]}")


def test_watcher_logs_real_folder_events(tmp_path: Path) -> None:
    folder = tmp_path / "watched"
    folder.mkdir()
    events: list[WatchEvent] = []
    watcher = start_watching(
        folder,
        events.append,
        excluded_folders=(tmp_path / "appdata",),
    )

    try:
        source = folder / "poster.af"
        source.write_bytes(b"first save")
        wait_for(events, "created")

        source.write_bytes(b"second save")
        wait_for(events, "modified")

        renamed = folder / "poster-v2.af"
        source.rename(renamed)
        moved = wait_for(events, "moved")
        assert moved.target == renamed

        ignored = folder / "~$poster.af"
        ignored.write_bytes(b"lock")
        time.sleep(0.3)
        assert all(event.path != ignored for event in events)
    finally:
        watcher.stop()

    kinds = {event.kind for event in events}
    assert {"created", "modified", "moved"} <= kinds

from __future__ import annotations

from pathlib import Path

from sparklvc.agent.events import EventLogger, WatchEvent


def test_event_logger_writes_json_lines(tmp_path: Path) -> None:
    log = EventLogger(tmp_path / "logs" / "events.jsonl")
    event = WatchEvent(kind="created", path=Path(r"C:\designs\poster.af"))

    log.log(event)

    rows = log.read_all()
    assert len(rows) == 1
    assert rows[0]["kind"] == "created"
    assert rows[0]["path"] == r"C:\designs\poster.af"
    assert rows[0]["observed_at"]

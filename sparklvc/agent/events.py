"""Raw filesystem events and their append-only JSONL log."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path


def observed_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


@dataclass(frozen=True)
class WatchEvent:
    kind: str
    path: Path
    target: Path | None = None
    observed_at: str = field(default_factory=observed_now)

    def to_dict(self) -> dict[str, str | None]:
        return {
            "kind": self.kind,
            "path": str(self.path),
            "target": None if self.target is None else str(self.target),
            "observed_at": self.observed_at,
        }


class EventLogger:
    """Appends raw watch events to one JSON line per event."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def log(self, event: WatchEvent) -> None:
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(event.to_dict(), ensure_ascii=False) + "\n")

    def read_all(self) -> list[dict[str, str | None]]:
        if not self.path.exists():
            return []
        with self.path.open("r", encoding="utf-8") as handle:
            return [json.loads(line) for line in handle if line.strip()]

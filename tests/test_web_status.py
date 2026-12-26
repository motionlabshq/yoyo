from __future__ import annotations

from pathlib import Path

from sparklvc.store import Database
from sparklvc.web import create_app
from web_asgi import get_json


def test_status_endpoint_exposes_backup_state_and_warnings(tmp_path: Path) -> None:
    database = Database(tmp_path / "sparklvc.db")
    status = {
        "backup_enabled": True,
        "backup_folder": str(tmp_path / "backups"),
        "last_backup_at": None,
        "last_error": None,
        "warnings": [{"message": "Low disk space"}],
    }
    app = create_app(
        database, tmp_path / "previews", status_provider=lambda: status
    )

    payload = get_json(app, "/api/status")
    assert {key: value for key, value in payload.items() if key != "restored_folder"} == status
    assert payload["restored_folder"] == str(tmp_path / "restored")


def test_status_endpoint_has_safe_defaults(tmp_path: Path) -> None:
    database = Database(tmp_path / "sparklvc.db")

    payload = get_json(create_app(database, tmp_path / "previews"), "/api/status")

    assert payload["backup_enabled"] is False
    assert payload["backup_folder"] is None
    assert payload["warnings"] == []

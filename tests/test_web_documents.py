from __future__ import annotations

import asyncio
import inspect
from pathlib import Path

from sparklvc.store import Database
from sparklvc.web import create_app
from sparklvc.web.server import run_server

from web_asgi import get_json, request


def make_database(tmp_path: Path) -> Database:
    database = Database(tmp_path / "app" / "sparklvc.db")
    first = database.get_or_create_document(r"C:\designs\poster.af", "af")
    database.add_version(first.id, "a" * 64, 10, "2026-12-21T10:00:00+00:00")
    database.add_version(first.id, "b" * 64, 20, "2026-12-21T11:00:00+00:00")

    second = database.get_or_create_document(r"C:\designs\card.psd", "psd")
    database.add_version(second.id, "c" * 64, 30, "2026-12-21T09:00:00+00:00")
    return database


def test_document_list_is_automatic_and_sorted(tmp_path: Path) -> None:
    database = make_database(tmp_path)
    app = create_app(database, tmp_path / "previews")

    payload = get_json(app, "/api/documents")

    assert [item["label"] for item in payload["documents"]] == [
        "poster.af",
        "card.psd",
    ]
    assert payload["documents"][0]["version_count"] == 2
    assert payload["documents"][0]["latest_saved_at"] == "2026-12-21T11:00:00+00:00"
    assert all("name" not in item for item in payload["documents"])
    database.close()


def test_timeline_shows_preview_and_missing_reason(tmp_path: Path) -> None:
    database = make_database(tmp_path)
    previews = tmp_path / "previews"
    preview_file = previews / "2.png"
    preview_file.parent.mkdir(parents=True, exist_ok=True)
    preview_file.write_bytes(b"png")
    reason_dir = previews / "reasons"
    reason_dir.mkdir(parents=True, exist_ok=True)
    (reason_dir / "1.txt").write_text("No embedded PNG thumbnail found.", encoding="utf-8")
    database.update_preview(2, str(preview_file), "low_res", 512, 80)
    database.update_preview(3, "", "missing", None, None)
    app = create_app(database, previews)

    payload = get_json(app, "/api/documents/1/versions")

    assert payload["document"]["label"] == "poster.af"
    assert [item["id"] for item in payload["versions"]] == [1, 2]
    assert payload["versions"][1]["preview_url"] == "/previews/2.png"
    assert payload["versions"][1]["preview_status"] == "low_res"
    assert (payload["versions"][1]["width"], payload["versions"][1]["height"]) == (
        512,
        80,
    )
    assert payload["versions"][0]["reason"] == "No embedded PNG thumbnail found."
    database.close()


def test_index_and_preview_file_are_served(tmp_path: Path) -> None:
    database = make_database(tmp_path)
    previews = tmp_path / "previews"
    (previews / "2.png").parent.mkdir(parents=True, exist_ok=True)
    (previews / "2.png").write_bytes(b"png")
    app = create_app(database, previews)

    index_status, index_body = asyncio.run(request(app, "/"))
    preview_status, preview_body = asyncio.run(request(app, "/previews/2.png"))

    assert index_status == 200
    assert b"SparklVC" in index_body
    assert b"/static/app.js" in index_body
    assert preview_status == 200
    assert preview_body == b"png"
    database.close()


def test_non_local_host_is_rejected(tmp_path: Path) -> None:
    database = make_database(tmp_path)
    app = create_app(database, tmp_path / "previews")

    status, _ = asyncio.run(
        request(app, "/api/documents", headers={b"host": b"evil.example"})
    )

    assert status == 403
    database.close()


def test_server_defaults_to_loopback_only() -> None:
    signature = inspect.signature(run_server)
    assert signature.parameters["host"].default == "127.0.0.1"

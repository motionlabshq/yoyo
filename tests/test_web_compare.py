from __future__ import annotations

import asyncio
from pathlib import Path

from sparklvc.store import Database
from sparklvc.web import create_app

from web_asgi import get_json, request

STATIC = Path(__file__).resolve().parents[1] / "sparklvc" / "web" / "static"


def make_compare_database(tmp_path: Path) -> Database:
    database = Database(tmp_path / "app" / "sparklvc.db")
    document = database.get_or_create_document(r"C:\designs\poster.af", "af")
    database.add_version(document.id, "a" * 64, 10, "2026-12-21T10:00:00+00:00")
    database.add_version(document.id, "b" * 64, 20, "2026-12-21T11:00:00+00:00")

    previews = tmp_path / "previews"
    previews.mkdir(parents=True, exist_ok=True)
    (previews / "1.png").write_bytes(b"left")
    (previews / "2.png").write_bytes(b"right")
    database.update_preview(1, str(previews / "1.png"), "low_res", 512, 80)
    database.update_preview(2, str(previews / "2.png"), "low_res", 512, 80)
    return database


def test_compare_returns_both_previews_when_sizes_match(tmp_path: Path) -> None:
    database = make_compare_database(tmp_path)
    app = create_app(database, tmp_path / "previews")

    payload = get_json(app, "/api/documents/1/compare?left=1&right=2")

    assert payload["document"]["label"] == "poster.af"
    assert payload["left"]["preview_url"] == "/previews/1.png"
    assert payload["right"]["preview_url"] == "/previews/2.png"
    assert payload["same_size"] is True
    assert payload["size_warning"] is None
    database.close()


def test_compare_warns_when_sizes_differ_without_stretching(tmp_path: Path) -> None:
    database = make_compare_database(tmp_path)
    database.update_preview(2, str(tmp_path / "previews" / "2.png"), "ok", 1024, 256)
    app = create_app(database, tmp_path / "previews")

    payload = get_json(app, "/api/documents/1/compare?left=1&right=2")

    assert payload["same_size"] is False
    assert "512" in payload["size_warning"]
    assert "1024" in payload["size_warning"]
    assert payload["stretch"] is False
    database.close()


def test_compare_rejects_unknown_version(tmp_path: Path) -> None:
    database = make_compare_database(tmp_path)
    app = create_app(database, tmp_path / "previews")

    status, _ = asyncio.run(request(app, "/api/documents/1/compare?left=1&right=99"))

    assert status == 404
    database.close()


def test_ui_has_compare_panes_and_synced_controls() -> None:
    index = (STATIC / "index.html").read_text(encoding="utf-8")
    script = (STATIC / "app.js").read_text(encoding="utf-8")
    styles = (STATIC / "style.css").read_text(encoding="utf-8")

    assert 'id="compare"' in index
    assert 'id="compare-warning"' in index
    assert 'id="left-preview"' in index
    assert 'id="right-preview"' in index
    assert "syncZoom" in script
    assert "syncPan" in script
    assert "applyCompareTransform" in script
    assert "--zoom" in script
    assert "transform: translate(calc(-50%" in styles
    assert "cursor: grab" in styles

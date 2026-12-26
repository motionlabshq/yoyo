from __future__ import annotations

import asyncio
from io import BytesIO
from pathlib import Path

from PIL import Image

from sparklvc.store import Database
from sparklvc.web import create_app

from web_asgi import get_json, request

STATIC = Path(__file__).resolve().parents[1] / "sparklvc" / "web" / "static"


def make_diff_database(tmp_path: Path) -> Database:
    database = Database(tmp_path / "app" / "sparklvc.db")
    document = database.get_or_create_document(r"C:\designs\poster.af", "af")
    database.add_version(document.id, "a" * 64, 10, "2026-12-21T10:00:00+00:00")
    database.add_version(document.id, "b" * 64, 20, "2026-12-21T11:00:00+00:00")

    previews = tmp_path / "previews"
    previews.mkdir(parents=True, exist_ok=True)
    left = Image.new("RGB", (2, 1), (10, 20, 30))
    right = Image.new("RGB", (2, 1), (10, 20, 30))
    right.putpixel((0, 0), (200, 30, 40))
    left.save(previews / "1.png")
    right.save(previews / "2.png")
    database.update_preview(1, str(previews / "1.png"), "ok", 2, 1)
    database.update_preview(2, str(previews / "2.png"), "ok", 2, 1)
    return database


def test_diff_endpoint_reports_changed_pixels(tmp_path: Path) -> None:
    database = make_diff_database(tmp_path)
    app = create_app(database, tmp_path / "previews")

    payload = get_json(app, "/api/documents/1/diff?left=1&right=2")

    assert payload["status"] == "ok"
    assert payload["changed_pixels"] == 1
    assert payload["total_pixels"] == 2
    assert payload["diff_url"] == "/api/documents/1/diff.png?left=1&right=2"
    database.close()


def test_diff_image_endpoint_returns_a_png(tmp_path: Path) -> None:
    database = make_diff_database(tmp_path)
    app = create_app(database, tmp_path / "previews")

    status, body = asyncio.run(request(app, "/api/documents/1/diff.png?left=1&right=2"))

    assert status == 200
    overlay = Image.open(BytesIO(body))
    assert overlay.size == (2, 1)
    assert overlay.getpixel((0, 0))[3] > 0
    assert overlay.getpixel((1, 0))[3] == 0
    database.close()


def test_diff_warns_when_sizes_differ(tmp_path: Path) -> None:
    database = make_diff_database(tmp_path)
    database.update_preview(2, str(tmp_path / "previews" / "2.png"), "ok", 3, 1)
    app = create_app(database, tmp_path / "previews")

    payload = get_json(app, "/api/documents/1/diff?left=1&right=2")

    assert payload["status"] == "size_mismatch"
    assert payload["diff_url"] is None
    assert payload["size_warning"]
    database.close()


def test_diff_reports_missing_preview(tmp_path: Path) -> None:
    database = make_diff_database(tmp_path)
    (tmp_path / "previews" / "2.png").unlink()
    app = create_app(database, tmp_path / "previews")

    payload = get_json(app, "/api/documents/1/diff?left=1&right=2")

    assert payload["status"] == "missing_preview"
    assert payload["diff_url"] is None
    database.close()


def test_ui_has_changed_pixel_mode() -> None:
    index = (STATIC / "index.html").read_text(encoding="utf-8")
    script = (STATIC / "app.js").read_text(encoding="utf-8")
    styles = (STATIC / "style.css").read_text(encoding="utf-8")

    assert 'id="mode-changes"' in index
    assert 'id="changes"' in index
    assert 'id="changes-overlay"' in index
    assert 'id="highlight-opacity"' in index
    assert "syncChangesHighlight" in script
    assert "changed_pixels" in script
    assert "changes-stage" in styles

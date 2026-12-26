from __future__ import annotations

from pathlib import Path

from sparklvc.store import Database
from sparklvc.web import create_app

from web_asgi import get_json

STATIC = Path(__file__).resolve().parents[1] / "sparklvc" / "web" / "static"


def make_overlay_database(tmp_path: Path) -> Database:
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


def test_overlay_is_available_for_matching_previews(tmp_path: Path) -> None:
    database = make_overlay_database(tmp_path)
    app = create_app(database, tmp_path / "previews")

    payload = get_json(app, "/api/documents/1/compare?left=1&right=2")

    assert payload["overlay_available"] is True
    assert payload["size_warning"] is None
    database.close()


def test_overlay_is_unavailable_when_sizes_differ(tmp_path: Path) -> None:
    database = make_overlay_database(tmp_path)
    database.update_preview(2, str(tmp_path / "previews" / "2.png"), "ok", 1024, 256)
    app = create_app(database, tmp_path / "previews")

    payload = get_json(app, "/api/documents/1/compare?left=1&right=2")

    assert payload["overlay_available"] is False
    assert payload["size_warning"]
    database.close()


def test_overlay_is_unavailable_when_preview_is_missing(tmp_path: Path) -> None:
    database = make_overlay_database(tmp_path)
    (tmp_path / "previews" / "2.png").unlink()
    app = create_app(database, tmp_path / "previews")

    payload = get_json(app, "/api/documents/1/compare?left=1&right=2")

    assert payload["overlay_available"] is False
    assert payload["right"]["preview_url"] is None
    database.close()


def test_ui_has_overlay_slider_and_mode_switch() -> None:
    index = (STATIC / "index.html").read_text(encoding="utf-8")
    script = (STATIC / "app.js").read_text(encoding="utf-8")
    styles = (STATIC / "style.css").read_text(encoding="utf-8")

    assert 'id="overlay"' in index
    assert 'id="overlay-slider"' in index
    assert 'type="range"' in index
    assert 'id="mode-overlay"' in index
    assert "syncOverlaySlider" in script
    assert "overlay_available" in script
    assert "clip-path" in styles or "clipPath" in script

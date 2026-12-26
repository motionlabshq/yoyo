from __future__ import annotations

import asyncio
import hashlib
import json
import re
from pathlib import Path

import pytest

from sparklvc.store import Database, ObjectStore
from sparklvc.web import create_app

from web_asgi import request

STATIC = Path(__file__).resolve().parents[1] / "sparklvc" / "web" / "static"
RESTORE_PATH = "/api/documents/1/versions/1/restore"


def make_restore_app(tmp_path: Path) -> tuple[object, Database, Path, bytes]:
    database = Database(tmp_path / "app" / "sparklvc.db")
    objects = ObjectStore(tmp_path / "app" / "objects")
    source = tmp_path / "designs" / "poster.af"
    source.parent.mkdir(parents=True, exist_ok=True)
    data = b"design bytes" * 100
    source.write_bytes(data)
    sha256, size = objects.put_file(source)
    document = database.get_or_create_document(str(source), "af")
    version = database.add_version(document.id, sha256, size, "2026-12-21T10:00:00+00:00")
    assert version is not None
    restored_dir = tmp_path / "restored"
    app = create_app(
        database,
        tmp_path / "app" / "previews",
        objects=objects,
        restored_dir=restored_dir,
    )
    return app, database, restored_dir, data


def served_session_token(app: object) -> str:
    status, body = asyncio.run(request(app, "/"))
    assert status == 200
    match = re.search(rb'name="sparklvc-session" content="([^"]+)"', body)
    assert match is not None
    token = match.group(1).decode("utf-8")
    assert token and token != "__SESSION_TOKEN__"
    return token


def test_restore_requires_a_session_token(tmp_path: Path) -> None:
    app, database, restored_dir, _ = make_restore_app(tmp_path)

    status, _ = asyncio.run(request(app, RESTORE_PATH, method="POST"))

    assert status == 403
    assert not restored_dir.exists() or not any(restored_dir.iterdir())
    database.close()


def test_restore_with_token_writes_a_new_file(tmp_path: Path) -> None:
    app, database, restored_dir, data = make_restore_app(tmp_path)
    token = served_session_token(app)

    status, body = asyncio.run(
        request(
            app,
            RESTORE_PATH,
            method="POST",
            headers={
                b"host": b"127.0.0.1:8000",
                b"x-sparklvc-token": token.encode("utf-8"),
            },
        )
    )

    assert status == 200
    payload = json.loads(body)
    path = Path(payload["path"])
    assert path.is_file()
    assert path.read_bytes() == data
    assert payload["overwritten"] is False
    assert payload["sha256"] == hashlib.sha256(data).hexdigest()
    database.close()


def test_index_injects_a_session_token(tmp_path: Path) -> None:
    app, database, _, _ = make_restore_app(tmp_path)

    status, body = asyncio.run(request(app, "/"))

    assert status == 200
    assert b'name="sparklvc-session"' in body
    assert b"__SESSION_TOKEN__" not in body
    database.close()


def test_ui_restores_without_typing_a_name() -> None:
    index = (STATIC / "index.html").read_text(encoding="utf-8")
    script = (STATIC / "app.js").read_text(encoding="utf-8")

    assert 'name="sparklvc-session"' in index
    assert "__SESSION_TOKEN__" in index
    assert 'type="text"' not in index
    assert "/restore" in script
    assert "x-sparklvc-token" in script


def test_status_exposes_restored_folder(tmp_path: Path) -> None:
    app, database, restored_dir, _ = make_restore_app(tmp_path)

    status, body = asyncio.run(
        request(app, "/api/status", headers={b"host": b"127.0.0.1:8000"})
    )

    assert status == 200
    payload = json.loads(body)
    assert payload["restored_folder"] == str(restored_dir)
    database.close()


def test_restore_response_includes_restored_folder(tmp_path: Path) -> None:
    app, database, restored_dir, _ = make_restore_app(tmp_path)
    token = served_session_token(app)

    status, body = asyncio.run(
        request(
            app,
            RESTORE_PATH,
            method="POST",
            headers={
                b"host": b"127.0.0.1:8000",
                b"x-sparklvc-token": token.encode("utf-8"),
            },
        )
    )

    assert status == 200
    payload = json.loads(body)
    assert payload["restored_folder"] == str(restored_dir)
    database.close()


def test_open_restored_folder_requires_a_session_token(tmp_path: Path) -> None:
    app, database, _, _ = make_restore_app(tmp_path)

    status, _ = asyncio.run(
        request(app, "/api/restored-folder/open", method="POST")
    )

    assert status == 403
    database.close()


def test_open_restored_folder_opens_the_folder_with_token(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from sparklvc.web import app as web_module

    app, database, restored_dir, _ = make_restore_app(tmp_path)
    token = served_session_token(app)
    opened: list[Path] = []
    monkeypatch.setattr(
        web_module, "open_folder", lambda folder: opened.append(folder), raising=False
    )

    status, _ = asyncio.run(
        request(
            app,
            "/api/restored-folder/open",
            method="POST",
            headers={
                b"host": b"127.0.0.1:8000",
                b"x-sparklvc-token": token.encode("utf-8"),
            },
        )
    )

    assert status == 200
    assert opened == [restored_dir]
    assert restored_dir.is_dir()
    database.close()

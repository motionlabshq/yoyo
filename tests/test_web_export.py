from __future__ import annotations

import asyncio
import json
from pathlib import Path

from sparklvc.export import ExportService
from sparklvc.store import Database
from sparklvc.web import create_app
from web_asgi import request


def make_app(tmp_path: Path, export_folder: Path | None) -> object:
    data = tmp_path / "app"
    data.mkdir(exist_ok=True)
    (data / "previews").mkdir(exist_ok=True)
    database = Database(data / "sparklvc.db")
    destination = tmp_path / "exports"
    destination.mkdir()
    service = ExportService(data, database)
    return create_app(
        database,
        data / "previews",
        session_token="secret-token",
        export_service=service,
        export_folder_provider=lambda: export_folder,
    )


def test_export_endpoint_writes_a_bundle_with_session_token(tmp_path: Path) -> None:
    app = make_app(tmp_path, tmp_path / "exports")

    status, body = asyncio.run(
        request(
            app,
            "/api/export",
            method="POST",
            headers={
                b"host": b"127.0.0.1:8000",
                b"x-sparklvc-token": b"secret-token",
            },
        )
    )

    assert status == 200
    payload = json.loads(body)
    assert Path(payload["manifest_path"]).is_file()
    assert Path(payload["path"]).name.startswith("SparklVC-export-")
    assert payload["files_copied"] >= 1


def test_export_endpoint_requires_session_token(tmp_path: Path) -> None:
    app = make_app(tmp_path, tmp_path / "exports")

    status, _ = asyncio.run(request(app, "/api/export", method="POST"))

    assert status == 403


def test_export_endpoint_reports_missing_folder(tmp_path: Path) -> None:
    app = make_app(tmp_path, None)

    status, body = asyncio.run(
        request(
            app,
            "/api/export",
            method="POST",
            headers={
                b"host": b"127.0.0.1:8000",
                b"x-sparklvc-token": b"secret-token",
            },
        )
    )

    assert status == 409
    assert b"no export folder" in body.lower()


def test_export_endpoint_reports_invalid_folder_choice(tmp_path: Path) -> None:
    data = tmp_path / "app"
    data.mkdir(exist_ok=True)
    (data / "previews").mkdir(exist_ok=True)
    database = Database(data / "sparklvc.db")
    service = ExportService(data, database)
    app = create_app(
        database,
        data / "previews",
        session_token="secret-token",
        export_service=service,
        export_folder_provider=lambda: (_ for _ in ()).throw(
            ValueError("export folder must be outside the watched folder")
        ),
    )

    status, body = asyncio.run(
        request(
            app,
            "/api/export",
            method="POST",
            headers={
                b"host": b"127.0.0.1:8000",
                b"x-sparklvc-token": b"secret-token",
            },
        )
    )

    assert status == 400
    assert b"outside the watched folder" in body.lower()

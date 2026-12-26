"""Local read-only web API and static UI for documents, timelines and compare."""

from __future__ import annotations

import os
import secrets
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.types import ASGIApp, Receive, Scope, Send

from ..agent.watcher import is_design_file, is_inside
from ..export import ExportService
from ..platform.config import relative_watched_path
from ..previews.diff import build_diff
from ..store import Database, Document, HashMismatchError, ObjectStore, RestoreService, Version

def static_dir() -> Path:
    """Find the web UI in source or inside the PyInstaller bundle."""
    bundle = getattr(sys, "_MEIPASS", None)
    if bundle:
        return Path(bundle) / "sparklvc" / "web" / "static"
    return Path(__file__).parent / "static"


STATIC_DIR = static_dir()
ALLOWED_HOSTS = {"127.0.0.1", "localhost", "::1"}
SESSION_HEADER = "x-sparklvc-token"


def open_folder(folder: Path) -> None:
    """Reveal a local folder in the operating system's file manager."""
    folder.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        os.startfile(str(folder))  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(folder)])
    else:
        subprocess.Popen(["xdg-open", str(folder)])


def _normalise_host(host: str) -> str:
    value = host.strip().lower()
    if value.startswith("["):
        closing = value.find("]")
        return value[1:closing] if closing > 0 else value
    if value.count(":") == 1:
        return value.rsplit(":", 1)[0]
    return value


def _label(path: str) -> str:
    return Path(path).name


def _document_meta(document: Document) -> dict[str, object]:
    return {
        "id": document.id,
        "label": _label(document.path),
        "path": document.path,
        "format": document.format,
    }


def _size_warning(left: dict[str, object], right: dict[str, object]) -> str | None:
    if left["width"] is None or right["width"] is None:
        return "Size is unavailable for one or both previews."
    if left["width"] == right["width"] and left["height"] == right["height"]:
        return None
    return (
        f"Different sizes: {left['width']}×{left['height']} and "
        f"{right['width']}×{right['height']}. Shown at native proportions; not stretched."
    )


def _overlay_available(
    left: dict[str, object], right: dict[str, object], warning: str | None
) -> bool:
    return bool(
        warning is None and left["preview_url"] and right["preview_url"]
    )


class LocalHostMiddleware:
    """Reject requests that do not arrive with a local Host header."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = dict(scope.get("headers", []))
        host = headers.get(b"host", b"").decode("latin-1")
        if _normalise_host(host) not in ALLOWED_HOSTS:
            await PlainTextResponse("Local host only", status_code=403)(
                scope, receive, send
            )
            return
        await self.app(scope, receive, send)


def create_app(
    database: Database,
    previews_dir: Path,
    *,
    objects: ObjectStore | None = None,
    restored_dir: Path | None = None,
    session_token: str | None = None,
    status_provider: Callable[[], dict[str, object]] | None = None,
    export_service: ExportService | None = None,
    export_folder_provider: Callable[[], Path | None] | None = None,
    watched_folder: Callable[[], Path | None] | Path | None = None,
    is_tracked: Callable[[Path], bool] | None = None,
    set_file_tracked: Callable[[Path, bool], None] | None = None,
) -> FastAPI:
    """Build the web app around an existing database and preview folder."""
    previews = Path(previews_dir)
    previews.mkdir(parents=True, exist_ok=True)
    (previews / "reasons").mkdir(parents=True, exist_ok=True)

    object_store = objects if objects is not None else ObjectStore(database.path.parent / "objects")
    restored = (
        Path(restored_dir) if restored_dir is not None else database.path.parent / "restored"
    )
    restore_service = RestoreService(database, object_store, restored)
    token = session_token if session_token is not None else secrets.token_urlsafe(32)

    def current_watched_folder() -> Path | None:
        return watched_folder() if callable(watched_folder) else watched_folder

    def visible_documents() -> list[Document]:
        root = current_watched_folder()
        return [
            document
            for document in database.list_documents()
            if root is None
            or (
                (is_tracked is None or is_tracked(Path(document.path)))
                and relative_watched_path(Path(document.path), root) is not None
            )
        ]

    def version_row(version: Version) -> dict[str, object]:
        reason_path = previews / "reasons" / f"{version.id}.txt"
        preview_url = None
        if version.preview_path and Path(version.preview_path).is_file():
            preview_url = f"/previews/{version.id}.png"
        return {
            "id": version.id,
            "saved_at": version.saved_at,
            "preview_url": preview_url,
            "preview_status": version.preview_status,
            "width": version.width,
            "height": version.height,
            "reason": (
                reason_path.read_text(encoding="utf-8")
                if reason_path.is_file()
                else None
            ),
        }

    def find_document(document_id: int) -> Document:
        document = next(
            (item for item in visible_documents() if item.id == document_id),
            None,
        )
        if document is None:
            raise HTTPException(status_code=404, detail="document not found")
        return document

    def find_version_record(document_id: int, version_id: int) -> Version:
        for version in database.list_versions(document_id):
            if version.id == version_id:
                return version
        raise HTTPException(status_code=404, detail="version not found")

    def find_version(document_id: int, version_id: int) -> dict[str, object]:
        return version_row(find_version_record(document_id, version_id))

    def build_diff_payload(
        document_id: int, left: int, right: int
    ) -> tuple[dict[str, object], bytes]:
        document = find_document(document_id)
        left_version = find_version_record(document_id, left)
        right_version = find_version_record(document_id, right)
        left_row = version_row(left_version)
        right_row = version_row(right_version)
        payload: dict[str, object] = {
            "document": _document_meta(document),
            "left": left_row,
            "right": right_row,
            "status": "error",
            "changed_pixels": 0,
            "total_pixels": 0,
            "diff_url": None,
            "size_warning": None,
            "reason": None,
        }

        warning = _size_warning(left_row, right_row)
        if warning:
            payload.update(status="size_mismatch", size_warning=warning)
            return payload, b""

        if not left_row["preview_url"] or not right_row["preview_url"]:
            payload.update(status="missing_preview", reason="Preview unavailable.")
            return payload, b""

        assert left_version.preview_path and right_version.preview_path
        result = build_diff(Path(left_version.preview_path), Path(right_version.preview_path))
        if result.status != "ok":
            payload.update(
                status=result.status,
                size_warning=result.reason if result.status == "size_mismatch" else None,
                reason=result.reason,
            )
            return payload, b""

        payload.update(
            status="ok",
            changed_pixels=result.changed_pixels,
            total_pixels=result.total_pixels,
            diff_url=f"/api/documents/{document_id}/diff.png?left={left}&right={right}",
        )
        return payload, result.image_bytes

    app = FastAPI(title="SparklVC", docs_url=None, redoc_url=None)
    app.add_middleware(LocalHostMiddleware)
    app.state.session_token = token

    @app.get("/api/documents")
    def documents() -> dict[str, list[dict[str, object]]]:
        rows: list[dict[str, object]] = []
        for document in visible_documents():
            versions = database.list_versions(document.id)
            latest = max((version.saved_at for version in versions), default=None)
            rows.append(
                {
                    **_document_meta(document),
                    "version_count": len(versions),
                    "latest_saved_at": latest,
                }
            )
        return {"documents": rows}

    @app.get("/api/files")
    def files_tree() -> dict[str, object]:
        root = current_watched_folder()
        if root is None:
            raise HTTPException(status_code=503, detail="no watched folder configured")

        indexed: dict[str, dict[str, object]] = {}
        for document in database.list_documents():
            rel = relative_watched_path(Path(document.path), root)
            if rel is None:
                continue
            versions = database.list_versions(document.id)
            indexed[rel] = {
                "document_id": document.id,
                "version_count": len(versions),
                "latest_saved_at": max((v.saved_at for v in versions), default=None),
            }

        tree: list[dict[str, object]] = []
        folders: dict[str, dict[str, object]] = {}

        def folder_node(rel_folder: str) -> dict[str, object]:
            if rel_folder not in folders:
                node: dict[str, object] = {
                    "type": "folder",
                    "name": Path(rel_folder).name,
                    "path": rel_folder,
                    "children": [],
                }
                folders[rel_folder] = node
                if "/" in rel_folder:
                    parent = rel_folder.rsplit("/", 1)[0]
                    parent_node = folder_node(parent)
                    children = parent_node.get("children")
                    assert isinstance(children, list)
                    children.append(node)
                else:
                    tree.append(node)
            return folders[rel_folder]

        def add_file(rel: str, exists: bool) -> None:
            path = root / rel
            meta = indexed.get(rel, {})
            parent = rel.rsplit("/", 1)[0] if "/" in rel else ""
            if parent:
                parent_node = folder_node(parent)
                children = parent_node.get("children")
                assert isinstance(children, list)
            else:
                children = tree
            children.append(
                {
                    "type": "file",
                    "name": Path(rel).name,
                    "path": rel,
                    "tracked": is_tracked is None or is_tracked(path),
                    "document_id": meta.get("document_id"),
                    "version_count": int(meta.get("version_count", 0)),
                    "latest_saved_at": meta.get("latest_saved_at"),
                    "exists": exists,
                }
            )

        skip_dirs = (database.path.parent.resolve(), restored.resolve())
        seen: set[str] = set()
        for candidate in sorted(root.rglob("*")):
            if any(is_inside(candidate, skip) for skip in skip_dirs):
                continue
            if not candidate.is_file() or not is_design_file(candidate):
                continue
            rel = relative_watched_path(candidate, root)
            if rel is None:
                continue
            seen.add(rel)
            add_file(rel, True)
        for rel in indexed:
            if rel not in seen:
                add_file(rel, False)

        def sort_nodes(nodes: list[dict[str, object]]) -> None:
            nodes.sort(
                key=lambda item: (
                    item["type"] != "folder",
                    str(item["name"]).lower(),
                )
            )
            for item in nodes:
                if item["type"] == "folder":
                    children = item["children"]
                    assert isinstance(children, list)
                    sort_nodes(children)

        def prune_empty(nodes: list[dict[str, object]]) -> list[dict[str, object]]:
            kept: list[dict[str, object]] = []
            for item in nodes:
                if item["type"] == "folder":
                    children = item["children"]
                    assert isinstance(children, list)
                    kept_children = prune_empty(children)
                    if kept_children:
                        item["children"] = kept_children
                        kept.append(item)
                else:
                    kept.append(item)
            return kept

        sort_nodes(tree)
        return {"watched_folder": str(root), "tree": prune_empty(tree)}

    @app.post("/api/files/track")
    async def track_file(request: Request) -> dict[str, object]:
        provided = request.headers.get(SESSION_HEADER)
        if provided is None or not secrets.compare_digest(provided, token):
            raise HTTPException(status_code=403, detail="session token required")
        root = current_watched_folder()
        if root is None or set_file_tracked is None:
            raise HTTPException(
                status_code=503, detail="selective tracking is unavailable"
            )
        try:
            body = await request.json()
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="invalid JSON") from exc
        if not isinstance(body, dict):
            raise HTTPException(status_code=400, detail="invalid payload")
        rel_text = body.get("path")
        tracked = body.get("tracked")
        if not isinstance(rel_text, str) or not isinstance(tracked, bool):
            raise HTTPException(status_code=400, detail="path and tracked are required")
        rel = Path(rel_text.replace("\\", "/"))
        if rel.is_absolute() or ".." in rel.parts:
            raise HTTPException(
                status_code=400, detail="path must be inside the watched folder"
            )
        target = (root / rel).resolve()
        relative = relative_watched_path(target, root)
        if relative is None:
            raise HTTPException(
                status_code=400, detail="path must be inside the watched folder"
            )
        if not is_design_file(target):
            raise HTTPException(
                status_code=400,
                detail="only supported design files can be tracked",
            )
        if not target.is_file():
            raise HTTPException(status_code=404, detail="design file not found")
        try:
            set_file_tracked(target, tracked)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"path": relative, "tracked": tracked}

    @app.get("/api/documents/{document_id}/versions")
    def timeline(document_id: int) -> dict[str, object]:
        document = find_document(document_id)
        return {
            "document": _document_meta(document),
            "versions": [
                version_row(version)
                for version in database.list_versions(document.id)
            ],
        }

    @app.get("/api/documents/{document_id}/compare")
    def compare(document_id: int, left: int, right: int) -> dict[str, object]:
        document = find_document(document_id)
        left_row = find_version(document_id, left)
        right_row = find_version(document_id, right)
        warning = _size_warning(left_row, right_row)
        return {
            "document": _document_meta(document),
            "left": left_row,
            "right": right_row,
            "same_size": warning is None,
            "size_warning": warning,
            "stretch": False,
            "overlay_available": _overlay_available(left_row, right_row, warning),
        }

    @app.get("/api/documents/{document_id}/diff")
    def diff(document_id: int, left: int, right: int) -> dict[str, object]:
        payload, _ = build_diff_payload(document_id, left, right)
        return payload

    @app.get("/api/documents/{document_id}/diff.png")
    def diff_image(document_id: int, left: int, right: int) -> Response:
        payload, image = build_diff_payload(document_id, left, right)
        if not image:
            reason = payload.get("reason") or payload.get("size_warning") or "diff unavailable"
            raise HTTPException(status_code=404, detail=str(reason))
        return Response(content=image, media_type="image/png")

    @app.post("/api/documents/{document_id}/versions/{version_id}/restore")
    def restore_version(
        document_id: int, version_id: int, request: Request
    ) -> dict[str, object]:
        provided = request.headers.get(SESSION_HEADER)
        if provided is None or not secrets.compare_digest(provided, token):
            raise HTTPException(status_code=403, detail="session token required")
        try:
            copy = restore_service.restore(document_id, version_id)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except HashMismatchError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {
            "path": str(copy.path),
            "filename": copy.path.name,
            "version_id": copy.version_id,
            "sha256": copy.sha256,
            "size": copy.size,
            "overwritten": copy.overwritten,
            "restored_folder": str(restored),
        }

    @app.post("/api/restored-folder/open")
    def show_restored_folder(request: Request) -> dict[str, object]:
        provided = request.headers.get(SESSION_HEADER)
        if provided is None or not secrets.compare_digest(provided, token):
            raise HTTPException(status_code=403, detail="session token required")
        restored.mkdir(parents=True, exist_ok=True)
        open_folder(restored)
        return {"path": str(restored)}

    @app.post("/api/export")
    def export_history(request: Request) -> dict[str, object]:
        provided = request.headers.get(SESSION_HEADER)
        if provided is None or not secrets.compare_digest(provided, token):
            raise HTTPException(status_code=403, detail="session token required")
        if export_service is None or export_folder_provider is None:
            raise HTTPException(status_code=503, detail="export is unavailable")
        try:
            folder = export_folder_provider()
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if folder is None:
            raise HTTPException(status_code=409, detail="no export folder configured")
        try:
            result = export_service.export_to(folder)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except HashMismatchError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {
            "path": str(result.path),
            "manifest_path": str(result.manifest_path),
            "files_copied": result.files_copied,
            "bytes_copied": result.bytes_copied,
            "exported_at": result.exported_at,
        }

    @app.get("/api/status")
    def storage_status() -> dict[str, object]:
        payload = (
            {
                "backup_enabled": False,
                "backup_folder": None,
                "export_folder": None,
                "last_backup_at": None,
                "last_error": None,
                "warnings": [],
            }
            if status_provider is None
            else status_provider()
        )
        return {**payload, "restored_folder": str(restored)}

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    app.mount("/previews", StaticFiles(directory=previews), name="previews")

    @app.get("/")
    def index() -> HTMLResponse:
        html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
        return HTMLResponse(html.replace("__SESSION_TOKEN__", token))

    return app

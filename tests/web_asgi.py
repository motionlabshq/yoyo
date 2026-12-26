"""Small ASGI request helper so tests do not need an HTTP client."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable, Mapping
from typing import Any

App = Callable[..., Awaitable[None]]


async def request(
    app: App,
    path: str,
    *,
    method: str = "GET",
    headers: Mapping[bytes, bytes] | None = None,
    body: bytes = b"",
) -> tuple[int, bytes]:
    messages: list[dict[str, Any]] = []
    route, _, query = path.partition("?")

    async def receive() -> dict[str, Any]:
        return {"type": "http.request", "body": body, "more_body": False}

    async def send(message: dict[str, Any]) -> None:
        messages.append(message)

    scope: dict[str, Any] = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.4"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": route,
        "raw_path": route.encode("utf-8"),
        "query_string": query.encode("utf-8"),
        "root_path": "",
        "headers": list(headers.items()) if headers else [(b"host", b"127.0.0.1:8000")],
        "client": ("127.0.0.1", 51000),
        "server": ("127.0.0.1", 8000),
    }

    await app(scope, receive, send)
    status = next(
        item["status"] for item in messages if item["type"] == "http.response.start"
    )
    body = b"".join(
        item.get("body", b"") for item in messages if item["type"] == "http.response.body"
    )
    return status, body


def get_json(app: App, path: str) -> Any:
    status, body = asyncio.run(request(app, path))
    assert status == 200
    return json.loads(body)

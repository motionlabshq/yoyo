"""Loopback-only server entry point."""

from __future__ import annotations

from collections.abc import Callable

import uvicorn


def run_server(
    app: Callable[..., object], *, host: str = "127.0.0.1", port: int = 8765
) -> None:
    """Serve the web view on the local machine only."""
    uvicorn.run(app, host=host, port=port, log_level="info")

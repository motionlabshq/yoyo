"""Web layer for SparklVC.

This package exposes:
- `create_app(...)` to build the local FastAPI application
- `run_server(...)` to serve it on localhost
"""

from .app import create_app
from .server import run_server

__all__ = ["create_app", "run_server"]

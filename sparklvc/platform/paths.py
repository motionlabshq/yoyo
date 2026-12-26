"""Local application paths. Nothing here is inside a watched folder."""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_DATA_FOLDER = "SparklVC"
DATABASE_FILE = "sparklvc.db"


def app_data_dir() -> Path:
    """Return the per-user SparklVC data directory without creating it."""
    if sys.platform == "win32":
        local_app_data = os.environ.get("LOCALAPPDATA")
        if local_app_data:
            return Path(local_app_data) / APP_DATA_FOLDER
    return Path.home() / "AppData" / "Local" / APP_DATA_FOLDER


def database_path() -> Path:
    return app_data_dir() / DATABASE_FILE

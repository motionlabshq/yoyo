from __future__ import annotations

import sys
from pathlib import Path

import pytest

from sparklvc.platform.paths import app_data_dir, database_path


@pytest.mark.skipif(sys.platform != "win32", reason="Windows-specific path test")
def test_app_data_uses_localappdata(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))

    assert app_data_dir() == tmp_path / "SparklVC"
    assert database_path() == tmp_path / "SparklVC" / "sparklvc.db"

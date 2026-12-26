from __future__ import annotations

from pathlib import Path

import pytest

from sparklvc.web import app as web_app


def test_static_dir_uses_bundled_ui_when_frozen(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(web_app.sys, "_MEIPASS", str(tmp_path), raising=False)

    assert web_app.static_dir() == tmp_path / "sparklvc" / "web" / "static"


def test_static_dir_uses_source_ui_when_not_frozen(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delattr(web_app.sys, "_MEIPASS", raising=False)

    assert web_app.static_dir() == Path(web_app.__file__).parent / "static"

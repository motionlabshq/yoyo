from __future__ import annotations

from pathlib import Path

import pytest

from sparklvc.agent.watcher import is_design_file, is_ignored_path, is_inside


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("poster.psd", True),
        ("poster.PSB", True),
        ("art.ai", True),
        ("design.af", True),
        ("design.afdesign", True),
        ("photo.afphoto", True),
        ("notes.txt", False),
        ("~$poster.psd", False),
        (".~lock.poster.psd#", False),
        ("poster.psd.tmp", False),
        ("poster.autosave.psd", False),
        ("poster.recovery.psd", False),
        ("Thumbs.db", False),
    ],
)
def test_design_file_filter(name: str, expected: bool) -> None:
    assert is_design_file(Path(r"C:\designs") / name) is expected


def test_ignored_path_helper() -> None:
    assert is_ignored_path(Path("~$poster.psd"))
    assert is_ignored_path(Path("poster.temp.psd"))
    assert not is_ignored_path(Path("poster.psd"))


def test_inside_check() -> None:
    folder = Path(r"C:\designs")
    assert is_inside(folder / "nested" / "poster.psd", folder)
    assert not is_inside(Path(r"C:\other\poster.psd"), folder)

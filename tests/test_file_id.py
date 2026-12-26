from __future__ import annotations

from pathlib import Path

from sparklvc.platform.file_id import file_identity


def test_file_identity_survives_rename(tmp_path: Path) -> None:
    original = tmp_path / "poster.af"
    original.write_bytes(b"same content")
    identity = file_identity(original)

    renamed = tmp_path / "poster-v2.af"
    original.rename(renamed)

    assert file_identity(renamed) == identity

    other = tmp_path / "other.af"
    other.write_bytes(b"same content")
    assert file_identity(other) != identity

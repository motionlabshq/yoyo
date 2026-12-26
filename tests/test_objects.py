from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from sparklvc.store import HashMismatchError, ObjectStore


def test_put_bytes_is_immutable_and_located_by_hash(tmp_path: Path) -> None:
    store = ObjectStore(tmp_path / "objects")
    data = b"hello sparklvc"
    digest = hashlib.sha256(data).hexdigest()

    assert store.put_bytes(data) == digest
    assert store.put_bytes(data) == digest

    path = store.path_for(digest)
    assert path == tmp_path / "objects" / digest[:2] / digest
    assert store.read_bytes(digest) == data
    assert len(list((tmp_path / "objects").rglob(digest))) == 1


def test_put_file_streams_and_leaves_source_untouched(tmp_path: Path) -> None:
    store = ObjectStore(tmp_path / "objects")
    source = tmp_path / "poster.psd"
    data = b"x" * 1_000_000
    source.write_bytes(data)
    digest = hashlib.sha256(data).hexdigest()

    stored_hash, size = store.put_file(source)

    assert stored_hash == digest
    assert size == 1_000_000
    assert source.read_bytes() == data
    assert store.read_bytes(digest) == data


def test_corrupt_object_is_detected(tmp_path: Path) -> None:
    store = ObjectStore(tmp_path / "objects")
    digest = store.put_bytes(b"original")
    store.path_for(digest).write_bytes(b"tampered")

    with pytest.raises(HashMismatchError):
        store.read_bytes(digest)


def test_missing_object_raises(tmp_path: Path) -> None:
    store = ObjectStore(tmp_path / "objects")

    with pytest.raises(FileNotFoundError):
        store.read_bytes("0" * 64)

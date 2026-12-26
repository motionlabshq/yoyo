"""Immutable whole-file object store addressed by SHA-256."""

from __future__ import annotations

import hashlib
import os
import tempfile
from pathlib import Path

CHUNK_SIZE = 1024 * 1024


class HashMismatchError(RuntimeError):
    """Raised when a stored object no longer matches its hash."""


class ObjectStore:
    """Stores objects at ``objects/<first 2 hash chars>/<hash>``."""

    def __init__(self, root: Path) -> None:
        self.root = Path(root)

    @staticmethod
    def _validate(sha256: str) -> None:
        if len(sha256) != 64 or any(char not in "0123456789abcdef" for char in sha256):
            raise ValueError(f"invalid SHA-256: {sha256}")

    def path_for(self, sha256: str) -> Path:
        self._validate(sha256)
        return self.root / sha256[:2] / sha256

    def _install(self, temporary: str, destination: Path, sha256: str) -> None:
        if destination.exists():
            self.verify(sha256)
            return
        os.replace(temporary, destination)

    def put_bytes(self, data: bytes) -> str:
        sha256 = hashlib.sha256(data).hexdigest()
        destination = self.path_for(sha256)
        if destination.exists():
            self.verify(sha256)
            return sha256

        destination.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary = tempfile.mkstemp(
            prefix=f".{sha256}.", suffix=".tmp", dir=destination.parent
        )
        try:
            with os.fdopen(descriptor, "wb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            self._install(temporary, destination, sha256)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)
        return sha256

    def put_file(self, source: Path) -> tuple[str, int]:
        """Copy ``source`` into the store without modifying it."""
        source = Path(source)
        self.root.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256()
        size = 0

        descriptor, temporary = tempfile.mkstemp(
            prefix=".incoming.", suffix=".tmp", dir=self.root
        )
        try:
            with os.fdopen(descriptor, "wb") as output, source.open("rb") as input_file:
                while chunk := input_file.read(CHUNK_SIZE):
                    digest.update(chunk)
                    output.write(chunk)
                    size += len(chunk)
                output.flush()
                os.fsync(output.fileno())

            sha256 = digest.hexdigest()
            destination = self.path_for(sha256)
            destination.parent.mkdir(parents=True, exist_ok=True)
            self._install(temporary, destination, sha256)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

        return sha256, size

    def verify(self, sha256: str) -> None:
        path = self.path_for(sha256)
        if not path.is_file():
            raise FileNotFoundError(path)

        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(CHUNK_SIZE), b""):
                digest.update(chunk)
        if digest.hexdigest() != sha256:
            raise HashMismatchError(f"stored object {sha256} is corrupt")

    def get_path(self, sha256: str) -> Path:
        self.verify(sha256)
        return self.path_for(sha256)

    def read_bytes(self, sha256: str) -> bytes:
        self.verify(sha256)
        return self.path_for(sha256).read_bytes()

"""Per-user process lock to keep two SparklVC agents off the same database."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
from typing import BinaryIO


class InstanceLock:
    """Hold an OS process lock for the lifetime of one app process.

    Windows uses a named semaphore, which coordinates distinct processes and
    may be released from the tray callback thread. Other platforms use an
    advisory file lock. The operating system releases either lock automatically
    when its owning process exits or crashes.
    """

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._file: BinaryIO | None = None
        self._semaphore: object | None = None
        self._kernel32: object | None = None

    def acquire(self) -> bool:
        if self._file is not None or self._semaphore is not None:
            return True
        if os.name == "nt":
            return self._acquire_windows_semaphore()
        return self._acquire_file_lock()

    def _acquire_windows_semaphore(self) -> bool:
        import ctypes
        from ctypes import wintypes

        self.path.parent.mkdir(parents=True, exist_ok=True)
        identity = str(self.path.resolve()).casefold().encode("utf-8")
        suffix = hashlib.sha256(identity).hexdigest()[:32]
        semaphore_name = f"Global\\SparklVC-{suffix}"
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        create_semaphore = kernel32.CreateSemaphoreW
        create_semaphore.argtypes = (
            wintypes.LPVOID,
            wintypes.LONG,
            wintypes.LONG,
            wintypes.LPCWSTR,
        )
        create_semaphore.restype = wintypes.HANDLE
        wait_for_single_object = kernel32.WaitForSingleObject
        wait_for_single_object.argtypes = (wintypes.HANDLE, wintypes.DWORD)
        wait_for_single_object.restype = wintypes.DWORD
        close_handle = kernel32.CloseHandle
        close_handle.argtypes = (wintypes.HANDLE,)
        close_handle.restype = wintypes.BOOL
        semaphore = create_semaphore(None, 1, 1, semaphore_name)
        if not semaphore:
            raise ctypes.WinError(ctypes.get_last_error())
        wait_result = wait_for_single_object(semaphore, 0)
        if wait_result == 258:  # WAIT_TIMEOUT: another process owns the slot.
            close_handle(semaphore)
            return False
        if wait_result != 0:  # WAIT_OBJECT_0
            close_handle(semaphore)
            raise ctypes.WinError(ctypes.get_last_error())
        self._kernel32 = kernel32
        self._semaphore = semaphore
        return True

    def _acquire_file_lock(self) -> bool:
        import fcntl

        self.path.parent.mkdir(parents=True, exist_ok=True)
        handle = self.path.open("a+b")
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            handle.close()
            return False
        self._file = handle
        return True

    def release(self) -> None:
        handle = self._file
        self._file = None
        if handle is not None:
            import fcntl

            try:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
            finally:
                handle.close()

        semaphore = self._semaphore
        kernel32 = self._kernel32
        self._semaphore = None
        self._kernel32 = None
        if semaphore is not None and kernel32 is not None:
            import ctypes
            from ctypes import wintypes

            kernel32.ReleaseSemaphore.argtypes = (
                wintypes.HANDLE,
                wintypes.LONG,
                ctypes.POINTER(wintypes.LONG),
            )
            kernel32.ReleaseSemaphore.restype = wintypes.BOOL
            kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
            kernel32.CloseHandle.restype = wintypes.BOOL
            try:
                kernel32.ReleaseSemaphore(semaphore, 1, None)
            finally:
                kernel32.CloseHandle(semaphore)

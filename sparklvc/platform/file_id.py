"""Stable Windows file identity used to keep history across renames."""

from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes
from pathlib import Path


class _FileTime(ctypes.Structure):
    _fields_ = [
        ("dwLowDateTime", wintypes.DWORD),
        ("dwHighDateTime", wintypes.DWORD),
    ]


class _ByHandleFileInformation(ctypes.Structure):
    _fields_ = [
        ("dwFileAttributes", wintypes.DWORD),
        ("ftCreationTime", _FileTime),
        ("ftLastAccessTime", _FileTime),
        ("ftLastWriteTime", _FileTime),
        ("dwVolumeSerialNumber", wintypes.DWORD),
        ("nFileSizeHigh", wintypes.DWORD),
        ("nFileSizeLow", wintypes.DWORD),
        ("nNumberOfLinks", wintypes.DWORD),
        ("nFileIndexHigh", wintypes.DWORD),
        ("nFileIndexLow", wintypes.DWORD),
    ]


def _windows_file_identity(path: Path) -> str:
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateFileW.restype = wintypes.HANDLE
    kernel32.CreateFileW.argtypes = [
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.LPVOID,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.HANDLE,
    ]
    kernel32.GetFileInformationByHandle.restype = wintypes.BOOL
    kernel32.GetFileInformationByHandle.argtypes = [
        wintypes.HANDLE,
        ctypes.POINTER(_ByHandleFileInformation),
    ]
    kernel32.CloseHandle.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]

    share_all = 0x1 | 0x2 | 0x4
    open_existing = 3
    file_attribute_normal = 0x80
    invalid_handle = wintypes.HANDLE(-1).value

    handle = kernel32.CreateFileW(
        str(path),
        0,
        share_all,
        None,
        open_existing,
        file_attribute_normal,
        None,
    )
    if handle is None or handle == invalid_handle:
        raise ctypes.WinError(ctypes.get_last_error())

    try:
        information = _ByHandleFileInformation()
        if not kernel32.GetFileInformationByHandle(handle, ctypes.byref(information)):
            raise ctypes.WinError(ctypes.get_last_error())
        return (
            f"{information.dwVolumeSerialNumber:08x}-"
            f"{information.nFileIndexHigh:08x}-{information.nFileIndexLow:08x}"
        )
    finally:
        kernel32.CloseHandle(handle)


def file_identity(path: Path) -> str:
    """Return an identity that normally survives a rename on the same volume."""
    path = Path(path)
    if sys.platform == "win32":
        return _windows_file_identity(path)
    stat = path.stat()
    return f"{stat.st_dev:x}-{stat.st_ino:x}"

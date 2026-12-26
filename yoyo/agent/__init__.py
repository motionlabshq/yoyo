"""Folder watching and save detection."""

from .capture import CaptureResult, CaptureService, start_capture_watching
from .events import EventLogger, WatchEvent
from .rescan import rescan_folder
from .save_detector import CapturedFile, FileSnapshot, capture_stable_file, wait_until_stable
from .watcher import is_design_file, is_ignored_path, start_watching

__all__ = [
    "CapturedFile",
    "CaptureResult",
    "CaptureService",
    "EventLogger",
    "FileSnapshot",
    "WatchEvent",
    "capture_stable_file",
    "is_design_file",
    "is_ignored_path",
    "rescan_folder",
    "start_capture_watching",
    "start_watching",
    "wait_until_stable",
]

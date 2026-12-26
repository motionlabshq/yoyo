"""Second-drive backup and local disk-space warnings."""

from __future__ import annotations

from .paths import is_inside, is_local_folder, validate_backup_folder
from .service import (
    LOW_DISK_BYTES,
    BackupResult,
    BackupScheduler,
    BackupService,
    DiskWarning,
    check_disk_space,
)

__all__ = [
    "LOW_DISK_BYTES",
    "BackupResult",
    "BackupScheduler",
    "BackupService",
    "DiskWarning",
    "check_disk_space",
    "is_inside",
    "is_local_folder",
    "validate_backup_folder",
]

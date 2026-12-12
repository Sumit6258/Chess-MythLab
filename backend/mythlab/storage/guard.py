# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Free-space guards.

The internal disk on the development machine has only a few GB free. Any code
that writes to internal storage (database growth, scratch copies, exports)
asks the guard first, and the guard refuses rather than letting the disk fill.
"""

from __future__ import annotations

import shutil
from pathlib import Path

from mythlab.config import Settings

GB = 1024**3


class InsufficientSpaceError(RuntimeError):
    pass


def _existing_ancestor(path: Path) -> Path:
    for candidate in (path, *path.parents):
        if candidate.exists():
            return candidate
    return Path.cwd()


def internal_free_bytes(settings: Settings) -> int:
    """Free bytes on the disk that holds the database (internal storage)."""
    return shutil.disk_usage(_existing_ancestor(settings.db_path.parent)).free


def ensure_internal_headroom(settings: Settings, planned_bytes: int) -> None:
    """Raise if writing ``planned_bytes`` would leave too little internal space."""
    free = internal_free_bytes(settings)
    reserve = int(settings.min_internal_free_gb * GB)
    if free - planned_bytes < reserve:
        raise InsufficientSpaceError(
            f"Refusing to write {planned_bytes / GB:.2f} GB to internal storage: only "
            f"{free / GB:.2f} GB free and {settings.min_internal_free_gb:.1f} GB must stay "
            "free for the operating system. Free some space or move the work to the "
            "external data directory."
        )


def ensure_path_headroom(path: Path, planned_bytes: int, reserve_bytes: int = GB) -> None:
    """Same check for any path, used for the external drive."""
    free = shutil.disk_usage(_existing_ancestor(path)).free
    if free - planned_bytes < reserve_bytes:
        raise InsufficientSpaceError(
            f"Not enough space at {path}: {free / GB:.2f} GB free, "
            f"{planned_bytes / GB:.2f} GB needed plus {reserve_bytes / GB:.1f} GB reserve."
        )

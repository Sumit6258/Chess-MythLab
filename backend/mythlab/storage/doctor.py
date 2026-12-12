# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Read-only health check of the data directory.

Reports problems; never fixes them by deleting anything.
"""

from __future__ import annotations

import os
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from mythlab.config import Settings
from mythlab.storage.atomic import PARTIAL_SUFFIX
from mythlab.storage.datadir import DataDirStatus, inspect_data_dir

# Folders created by macOS on external volumes. Never ours, never scanned.
_SKIP_DIRS = {
    ".Spotlight-V100",
    ".Trashes",
    ".fseventsd",
    ".TemporaryItems",
    ".DocumentRevisions-V100",
}


@dataclass(frozen=True, slots=True)
class OrphanFile:
    relpath: str
    size_bytes: int
    modified_at: str


@dataclass(slots=True)
class DoctorReport:
    status: DataDirStatus
    orphans: list[OrphanFile] = field(default_factory=list)
    appledouble_files: int = 0

    @property
    def healthy(self) -> bool:
        return self.status.ready and not self.orphans

    def to_dict(self) -> dict[str, Any]:
        return {
            "healthy": self.healthy,
            "status": self.status.to_dict(),
            "orphans": [asdict(o) for o in self.orphans],
            "appledouble_files": self.appledouble_files,
        }


def run_doctor(settings: Settings) -> DoctorReport:
    status = inspect_data_dir(settings)
    report = DoctorReport(status=status)
    if status.path is None or not status.path.is_dir():
        return report
    root: Path = status.path
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in _SKIP_DIRS]
        for name in filenames:
            if name.startswith("._"):
                # AppleDouble metadata files that macOS writes on exFAT/FAT drives.
                report.appledouble_files += 1
                continue
            if name.endswith(PARTIAL_SUFFIX):
                full = Path(dirpath) / name
                stat = full.stat()
                report.orphans.append(
                    OrphanFile(
                        relpath=str(full.relative_to(root)),
                        size_bytes=stat.st_size,
                        modified_at=datetime.fromtimestamp(stat.st_mtime, UTC).isoformat(
                            timespec="seconds"
                        ),
                    )
                )
    report.orphans.sort(key=lambda o: o.relpath)
    return report

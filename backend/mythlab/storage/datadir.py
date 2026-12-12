# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""The data-directory contract.

Bulk data lives under ``CHESSMYTHLAB_DATA_DIR`` on the external drive. The
folder only counts as usable when it holds a marker file created explicitly by
``mythlab storage init``. Why so strict:

* If the external drive is not mounted, a path to it may not exist, or (on some
  systems) may exist as an empty folder on the internal disk. Writing there
  would fill the small internal disk.
* The marker carries an ID. If a different folder or drive is plugged in at the
  same path, the ID will not match the one recorded in the database, and the
  datasets are reported as unavailable rather than missing or deleted.

The application never creates the marker by itself.
"""

from __future__ import annotations

import json
import platform
import shutil
import tempfile
import uuid
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

from mythlab.config import Settings
from mythlab.provenance import OWNER, PROJECT_NAME
from mythlab.storage.atomic import write_json_atomic

MARKER_NAME = ".mythlab-datadir.json"
LAYOUT_VERSION = 1
LAYOUT_DIRS = (
    "imports",
    "datasets",
    "evals",
    "models",
    "reports",
    "tablebases",
    "caches",
    "backups",
    "tmp",
)


class DataDirState(StrEnum):
    NOT_CONFIGURED = "not_configured"
    MISSING = "missing"
    NOT_A_DIRECTORY = "not_a_directory"
    UNINITIALISED = "uninitialised"
    MARKER_INVALID = "marker_invalid"
    NOT_WRITABLE = "not_writable"
    READY = "ready"


@dataclass(frozen=True, slots=True)
class DataDirMarker:
    datadir_id: str
    created_at: str
    layout_version: int


@dataclass(frozen=True, slots=True)
class DataDirStatus:
    state: DataDirState
    path: Path | None
    message: str
    marker: DataDirMarker | None = None
    free_bytes: int | None = None
    total_bytes: int | None = None
    same_device_as_repo: bool | None = None

    @property
    def ready(self) -> bool:
        return self.state is DataDirState.READY

    def to_dict(self) -> dict[str, Any]:
        return {
            "state": self.state.value,
            "ready": self.ready,
            "path": str(self.path) if self.path else None,
            "message": self.message,
            "marker": asdict(self.marker) if self.marker else None,
            "free_bytes": self.free_bytes,
            "total_bytes": self.total_bytes,
            "same_device_as_repo": self.same_device_as_repo,
        }


class DataDirError(RuntimeError):
    """Raised when the data directory cannot be used. Carries the status."""

    def __init__(self, status: DataDirStatus) -> None:
        super().__init__(status.message)
        self.status = status


def _mount_hint() -> str:
    if platform.system() == "Darwin":
        return (
            "Check that the external drive is connected and shows up in Finder "
            "(external volumes are mounted under /Volumes on macOS)."
        )
    return "Check that the external drive is connected and mounted."


def _read_marker(path: Path) -> DataDirMarker | None:
    try:
        raw = json.loads((path / MARKER_NAME).read_text(encoding="utf-8"))
        marker = DataDirMarker(
            datadir_id=str(raw["datadir_id"]),
            created_at=str(raw["created_at"]),
            layout_version=int(raw["layout_version"]),
        )
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if not marker.datadir_id.startswith("dd_"):
        return None
    return marker


def _is_writable(path: Path) -> bool:
    try:
        with tempfile.NamedTemporaryFile(dir=path, prefix=".mythlab-write-test-"):
            return True
    except OSError:
        return False


def _same_device(a: Path, b: Path) -> bool | None:
    try:
        return a.stat().st_dev == b.stat().st_dev
    except OSError:
        return None


def inspect_data_dir(settings: Settings) -> DataDirStatus:  # noqa: PLR0911 - one guard per state
    """Describe the data directory without changing anything."""
    path = settings.data_dir
    if path is None:
        return DataDirStatus(
            DataDirState.NOT_CONFIGURED,
            None,
            "CHESSMYTHLAB_DATA_DIR is not set. Add it to the .env file in the "
            "repository root, pointing at a folder on the external drive.",
        )
    if not path.exists():
        return DataDirStatus(
            DataDirState.MISSING,
            path,
            f"The data directory {path} does not exist. {_mount_hint()}",
        )
    if not path.is_dir():
        return DataDirStatus(
            DataDirState.NOT_A_DIRECTORY, path, f"{path} exists but is not a folder."
        )

    usage = shutil.disk_usage(path)
    same_device = _same_device(path, settings.repo_root)
    common: dict[str, Any] = {
        "free_bytes": usage.free,
        "total_bytes": usage.total,
        "same_device_as_repo": same_device,
    }

    if not (path / MARKER_NAME).exists():
        return DataDirStatus(
            DataDirState.UNINITIALISED,
            path,
            f"{path} has no {MARKER_NAME}. Run 'mythlab storage init' once to set it up.",
            **common,
        )
    marker = _read_marker(path)
    if marker is None:
        return DataDirStatus(
            DataDirState.MARKER_INVALID,
            path,
            f"{path / MARKER_NAME} is unreadable or malformed. It was not changed; "
            "inspect it manually before continuing.",
            **common,
        )
    if not _is_writable(path):
        return DataDirStatus(
            DataDirState.NOT_WRITABLE,
            path,
            f"{path} is not writable. Check permissions, or whether the drive is "
            "formatted read-only for macOS (NTFS drives are read-only by default).",
            marker=marker,
            **common,
        )
    return DataDirStatus(DataDirState.READY, path, "Data directory is ready.", marker, **common)


def require_ready(settings: Settings) -> DataDirStatus:
    status = inspect_data_dir(settings)
    if not status.ready:
        raise DataDirError(status)
    return status


def init_data_dir(settings: Settings, *, allow_same_device: bool = False) -> DataDirMarker:
    """Create the marker and folder layout. Safe to run more than once.

    The folder itself must already exist. Creating it automatically would
    defeat the purpose: a missing folder usually means the drive is unplugged.
    """
    status = inspect_data_dir(settings)
    path = status.path
    if status.state in {
        DataDirState.NOT_CONFIGURED,
        DataDirState.MISSING,
        DataDirState.NOT_A_DIRECTORY,
        DataDirState.MARKER_INVALID,
        DataDirState.NOT_WRITABLE,
    }:
        hint = " Create the folder yourself first." if status.state is DataDirState.MISSING else ""
        raise DataDirError(DataDirStatus(status.state, path, status.message + hint))
    assert path is not None  # narrowed by the states above

    if status.same_device_as_repo and not allow_same_device:
        raise DataDirError(
            DataDirStatus(
                status.state,
                path,
                f"{path} is on the same disk as the repository. Bulk data is meant for "
                "the external drive. Re-run with --allow-same-device to override deliberately.",
                free_bytes=status.free_bytes,
                total_bytes=status.total_bytes,
                same_device_as_repo=True,
            )
        )

    marker = status.marker
    if marker is None:
        marker = DataDirMarker(
            datadir_id=f"dd_{uuid.uuid4().hex}",
            created_at=datetime.now(UTC).isoformat(timespec="seconds"),
            layout_version=LAYOUT_VERSION,
        )
        write_json_atomic(
            path / MARKER_NAME,
            {**asdict(marker), "project": PROJECT_NAME, "owner": OWNER},
        )
    for name in LAYOUT_DIRS:
        (path / name).mkdir(exist_ok=True)
    return marker

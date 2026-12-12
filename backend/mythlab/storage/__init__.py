# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Storage: data-directory contract, atomic writes, space guards, doctor."""

from mythlab.storage.atomic import (
    PARTIAL_SUFFIX,
    atomic_writer,
    write_bytes_atomic,
    write_json_atomic,
    write_text_atomic,
)
from mythlab.storage.datadir import (
    LAYOUT_DIRS,
    MARKER_NAME,
    DataDirError,
    DataDirMarker,
    DataDirState,
    DataDirStatus,
    init_data_dir,
    inspect_data_dir,
    require_ready,
)
from mythlab.storage.doctor import DoctorReport, run_doctor
from mythlab.storage.guard import (
    InsufficientSpaceError,
    ensure_internal_headroom,
    ensure_path_headroom,
    internal_free_bytes,
)

__all__ = [
    "LAYOUT_DIRS",
    "MARKER_NAME",
    "PARTIAL_SUFFIX",
    "DataDirError",
    "DataDirMarker",
    "DataDirState",
    "DataDirStatus",
    "DoctorReport",
    "InsufficientSpaceError",
    "atomic_writer",
    "ensure_internal_headroom",
    "ensure_path_headroom",
    "init_data_dir",
    "inspect_data_dir",
    "internal_free_bytes",
    "require_ready",
    "run_doctor",
    "write_bytes_atomic",
    "write_json_atomic",
    "write_text_atomic",
]

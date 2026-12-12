# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Crash-safe file writes.

Pattern: write to ``<name>.partial`` in the destination folder, flush it to the
device, then rename it over the final name with ``os.replace``. A rename inside
one filesystem is atomic, so a reader sees either the old file or the complete
new one, never half a file.

If the process dies mid-write, an orphaned ``.partial`` file remains. That is
deliberate: ``mythlab storage doctor`` reports orphans and never deletes them,
because deleting files is always an explicit user decision in this project.

macOS note: plain ``fsync`` on macOS asks the drive to accept the data but does
not force it out of the drive's own cache. ``F_FULLFSYNC`` does. It is slower,
so it is used here (once per file) and not for every small write elsewhere.
"""

from __future__ import annotations

import json
import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any, BinaryIO

try:  # fcntl does not exist on Windows
    import fcntl
except ImportError:  # pragma: no cover - exercised only on Windows
    fcntl = None  # type: ignore[assignment]

PARTIAL_SUFFIX = ".partial"


def partial_path(path: Path) -> Path:
    return path.with_name(path.name + PARTIAL_SUFFIX)


def _flush_to_device(fd: int) -> None:
    full_fsync = getattr(fcntl, "F_FULLFSYNC", None) if fcntl is not None else None
    if full_fsync is not None:
        try:
            fcntl.fcntl(fd, full_fsync)
        except OSError:
            # Some filesystems (for example exFAT or network drives) reject it.
            os.fsync(fd)
        else:
            return
    else:
        os.fsync(fd)


def _fsync_directory(directory: Path) -> None:
    """Persist the rename itself. Best effort: not every filesystem allows it."""
    if os.name != "posix":
        return
    try:
        fd = os.open(directory, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


@contextmanager
def atomic_writer(path: Path) -> Iterator[BinaryIO]:
    """Open ``path`` for an all-or-nothing binary write.

    Raises ``FileExistsError`` if a ``.partial`` file already exists, because
    that means another writer is active or an earlier run crashed. Silently
    overwriting it could destroy the only clue about what went wrong.
    """
    tmp = partial_path(path)
    handle = tmp.open("xb")
    try:
        yield handle
        handle.flush()
        _flush_to_device(handle.fileno())
    except BaseException:
        handle.close()
        # This temporary file was created by this call and holds incomplete
        # data, so removing it is cleanup, not deletion of user data.
        tmp.unlink(missing_ok=True)
        raise
    handle.close()
    tmp.replace(path)  # Path.replace is os.replace: atomic within one filesystem
    _fsync_directory(path.parent)


def write_bytes_atomic(path: Path, data: bytes) -> None:
    with atomic_writer(path) as handle:
        handle.write(data)


def write_text_atomic(path: Path, text: str) -> None:
    write_bytes_atomic(path, text.encode("utf-8"))


def write_json_atomic(path: Path, payload: Any) -> None:
    write_text_atomic(path, json.dumps(payload, indent=2, sort_keys=True) + "\n")

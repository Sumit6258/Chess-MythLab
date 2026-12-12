# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""The engine slot: one engine process at a time, across processes.

Stockfish with its hash table is the largest consumer of memory after model
training, and the machine has 8 GB. The API (interactive analysis) and the
worker (benchmarks, later experiments) are separate processes, so a lock held
in memory would not stop them running two engines together. A file lock does.

``flock`` locks belong to an open file description, so two threads of the same
process that each open the file also exclude each other.
"""

from __future__ import annotations

import os
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from mythlab.config import Settings

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows has no fcntl
    fcntl = None  # type: ignore[assignment]

POLL_SECONDS = 0.1


class EngineBusyError(RuntimeError):
    """Another engine process is running; only one may run at a time."""


def _holder_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8").strip() or "another task"
    except OSError:
        return "another task"


@contextmanager
def engine_slot(settings: Settings, *, holder: str, wait_seconds: float = 0.0) -> Iterator[None]:
    """Hold the engine slot, waiting up to ``wait_seconds`` for it.

    ``holder`` is a short description ("analysis request", "worker job job_...")
    written into the lock file so a refused caller can say who has the engine.
    """
    path = settings.db_path.parent / "engine.lock"
    path.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + wait_seconds
    with path.open("a+", encoding="utf-8") as handle:
        if fcntl is not None:
            while True:
                try:
                    fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() >= deadline:
                        raise EngineBusyError(
                            f"The engine is in use ({_holder_text(path)}). Only one engine runs at a "
                            "time; try again when it finishes."
                        ) from None
                    time.sleep(POLL_SECONDS)
        handle.seek(0)
        handle.truncate()
        handle.write(f"{holder}, pid {os.getpid()}")
        handle.flush()
        try:
            yield
        finally:
            handle.seek(0)
            handle.truncate()
            handle.flush()

# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Per-engine log files.

Each engine gets ``logs/engine-<id>.log`` next to the database, on the internal
disk. The log records every UCI line sent and received (from python-chess's
``chess.engine`` logger) plus process events: start, options, restarts, exit
codes. Files rotate at 512 KB with two backups, so one engine can never use
more than about 1.5 MB.
"""

from __future__ import annotations

import logging
from collections import deque
from collections.abc import Iterator
from contextlib import contextmanager
from logging.handlers import RotatingFileHandler
from pathlib import Path

from mythlab.config import Settings

MAX_BYTES = 512 * 1024
BACKUPS = 2
EVENT_LOGGER = "mythlab.engines"
UCI_LOGGER = "chess.engine"


def log_path(settings: Settings, engine_id: str) -> Path:
    return settings.db_path.parent / "logs" / f"engine-{engine_id}.log"


@contextmanager
def engine_logging(path: Path | None) -> Iterator[logging.Logger]:
    """Route UCI traffic and engine events to ``path`` for the duration of a session.

    With ``path=None`` (a probe before registration) events are not written.
    """
    events = logging.getLogger(EVENT_LOGGER)
    if path is None:
        yield events
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(path, maxBytes=MAX_BYTES, backupCount=BACKUPS, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    handler.setLevel(logging.DEBUG)
    uci = logging.getLogger(UCI_LOGGER)
    previous = (uci.level, events.level)
    uci.setLevel(logging.DEBUG)
    events.setLevel(logging.DEBUG)
    uci.addHandler(handler)
    events.addHandler(handler)
    try:
        yield events
    finally:
        uci.removeHandler(handler)
        events.removeHandler(handler)
        uci.setLevel(previous[0])
        events.setLevel(previous[1])
        handler.close()


def tail(path: Path, lines: int = 100) -> list[str]:
    """The last ``lines`` lines of the current log file (empty if none)."""
    if not path.exists():
        return []
    with path.open(encoding="utf-8", errors="replace") as handle:
        return [line.rstrip("\n") for line in deque(handle, maxlen=max(1, lines))]

# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Worker liveness recorded in the database.

The worker writes one row, ``worker_heartbeats.id = "main"`` (only one worker
runs at a time, enforced by the worker lock). Any process that can read the
database can tell whether the worker is alive, including an API running in a
different container, where the worker's process ID means nothing.

The worker is alive when its row is not marked stopped and either the row was
updated in the last ``ALIVE_SECONDS``, or the job it is running sent a
heartbeat within the stale-job window (a long unit of work updates the job,
not necessarily the worker row). Writes are throttled to one every
``BEAT_SECONDS`` unless the state changes, so an idle worker does not keep the
database (and its replication) busy.
"""

from __future__ import annotations

import os
import socket
import threading
import time
from datetime import timedelta
from typing import Any

from sqlalchemy.orm import Session

from mythlab import __version__
from mythlab.database.models import JobRecord, WorkerHeartbeatRecord
from mythlab.jobs.queue import STALE_AFTER_SECONDS, aware, now

WORKER_ID = "main"
BEAT_SECONDS = 10.0
ALIVE_SECONDS = 30.0


class _Throttle:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._last: tuple[str | None, bool] | None = None
        self._at = 0.0

    def due(self, state: tuple[str | None, bool]) -> bool:
        with self._lock:
            stamp = time.monotonic()
            if state != self._last or stamp - self._at >= BEAT_SECONDS:
                self._last, self._at = state, stamp
                return True
            return False

    def reset(self) -> None:
        with self._lock:
            self._last, self._at = None, 0.0


throttle = _Throttle()


def beat(
    session: Session, current_job: str | None, *, stopped: bool = False, force: bool = False
) -> None:
    """Record that the worker is alive (or stopped). Throttled unless ``force``."""
    if not force and not throttle.due((current_job, stopped)):
        return
    row = session.get(WorkerHeartbeatRecord, WORKER_ID)
    stamp = now()
    if row is None:
        row = WorkerHeartbeatRecord(id=WORKER_ID, started_at=stamp)
        session.add(row)
    if row.stopped and not stopped:
        row.started_at = stamp  # a new worker run
    row.hostname = socket.gethostname()[:255]
    row.pid = os.getpid()
    row.heartbeat_at = stamp
    row.current_job_id = current_job
    row.stopped = stopped
    row.version = __version__


def status(session: Session) -> dict[str, Any]:
    row = session.get(WorkerHeartbeatRecord, WORKER_ID)
    if row is None:
        return {"alive": False, "pid": None, "current_job": None, "heartbeat_at": None}
    beat_at = aware(row.heartbeat_at)
    if row.stopped:
        stopped_at = beat_at.isoformat(timespec="seconds") if beat_at else None
        return {
            "alive": False,
            "pid": None,
            "current_job": None,
            "heartbeat_at": stopped_at,
            "stopped": True,
        }
    stamp = now()
    alive = beat_at is not None and stamp - beat_at < timedelta(seconds=ALIVE_SECONDS)
    if not alive and row.current_job_id:
        job = session.get(JobRecord, row.current_job_id)
        job_beat = aware(job.heartbeat_at) if job is not None else None
        alive = (
            job is not None
            and job.status == "running"
            and job_beat is not None
            and stamp - job_beat < timedelta(seconds=STALE_AFTER_SECONDS)
        )
    if alive and row.hostname == socket.gethostname() and not _pid_alive(row.pid):
        alive = False  # same machine or container, and the process is gone: no need to wait
    return {
        "alive": alive,
        "pid": row.pid if alive else None,
        "current_job": row.current_job_id if alive else None,
        "heartbeat_at": beat_at.isoformat(timespec="seconds") if beat_at else None,
    }


def _pid_alive(pid: int | None) -> bool:
    if not pid:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True

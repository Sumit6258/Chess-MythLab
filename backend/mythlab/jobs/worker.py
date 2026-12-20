# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""The single background worker.

One worker process runs one job at a time. That rule keeps dataset generation,
engine analysis and (later) training from competing for the 8 GB of RAM on the
reference machine. An exclusive file lock enforces it: a second worker fails
fast instead of running in parallel.

Handlers receive a ``JobContext`` and must:

* call ``ctx.progress(...)`` once per unit of work (cheap; database writes are
  throttled to one per heartbeat interval),
* call ``ctx.save_checkpoint(...)`` whenever durable output has been written,
* call ``ctx.check_stop()`` at unit boundaries, after any checkpoint.

``check_stop`` raises when the user cancelled the job, when the worker was
asked to shut down (Ctrl+C or SIGTERM), or when the process exceeds the memory
ceiling. Every stop therefore happens at a unit boundary with the checkpoint
saved, which is what makes resuming exact.
"""

from __future__ import annotations

import json
import os
import signal
import threading
import time
import traceback
from collections.abc import Callable, Iterator
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass, field
from types import FrameType
from typing import Any

import psutil
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from mythlab.config import Settings
from mythlab.database import make_engine, make_session_factory, session_scope, upgrade_database
from mythlab.database.models import JobRecord
from mythlab.jobs import heartbeat
from mythlab.jobs.queue import claim, mark_stale_jobs, now

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows has no fcntl
    fcntl = None  # type: ignore[assignment]

HEARTBEAT_SECONDS = 2.0
Log = Callable[[str], None]


class JobCancelledError(Exception):
    """The user asked to cancel this job."""


class JobInterruptedError(Exception):
    """The job must stop for a reason outside the job: shutdown or memory ceiling."""


class WorkerAlreadyRunningError(RuntimeError):
    pass


Handler = Callable[["JobContext", dict[str, Any], Settings], dict[str, Any]]
HANDLERS: dict[str, Handler] = {}


def register(job_type: str) -> Callable[[Handler], Handler]:
    def decorator(func: Handler) -> Handler:
        HANDLERS[job_type] = func
        return func

    return decorator


class StopSignal:
    """Shared flag set by signal handlers and read by running jobs."""

    def __init__(self) -> None:
        self._event = threading.Event()
        self.reason: str | None = None

    def set(self, reason: str) -> None:
        self.reason = reason
        self._event.set()

    def is_set(self) -> bool:
        return self._event.is_set()

    def wait(self, timeout: float) -> bool:
        """Sleep up to ``timeout`` seconds, waking early if a stop is requested."""
        return self._event.wait(timeout)


@dataclass
class JobContext:
    factory: sessionmaker[Session]
    job_id: str
    checkpoint: dict[str, Any] = field(default_factory=dict)
    memory_ceiling_mb: float = 1500.0
    stop: StopSignal = field(default_factory=StopSignal)
    peak_rss_mb: float = 0.0
    # Public mode: a wall-clock limit per run for jobs owned by visitors.
    max_seconds: float | None = None
    _started: float = field(default_factory=time.monotonic)
    _last_beat: float = 0.0
    _cancel: bool = False
    _over_ceiling: bool = False
    _process: psutil.Process = field(default_factory=psutil.Process)

    def sample_memory(self) -> float:
        rss = self._process.memory_info().rss / 1024**2
        self.peak_rss_mb = max(self.peak_rss_mb, rss)
        if rss > self.memory_ceiling_mb:
            self._over_ceiling = True
        return rss

    def progress(
        self,
        done: int,
        total: int | None = None,
        *,
        unit: str | None = None,
        note: str | None = None,
        force: bool = False,
    ) -> None:
        """Record progress; the database is written at most once per heartbeat interval."""
        self.sample_memory()
        if not force and time.monotonic() - self._last_beat < HEARTBEAT_SECONDS:
            return
        self._last_beat = time.monotonic()
        with session_scope(self.factory) as session:
            job = session.get(JobRecord, self.job_id)
            assert job is not None
            job.progress_done = done
            job.progress_total = total
            job.progress_unit = unit
            job.progress_note = note[:300] if note else None
            job.heartbeat_at = now()
            job.peak_rss_mb = round(self.peak_rss_mb, 1)
            self._cancel = job.cancel_requested
            heartbeat.beat(session, self.job_id)

    def save_checkpoint(self, checkpoint: dict[str, Any]) -> None:
        """Persist resume state immediately (never throttled)."""
        self.checkpoint = checkpoint
        with session_scope(self.factory) as session:
            job = session.get(JobRecord, self.job_id)
            assert job is not None
            job.checkpoint_json = json.dumps(checkpoint, sort_keys=True)
            job.heartbeat_at = now()

    def stop_reason(self) -> str | None:
        if self.stop.is_set():
            return self.stop.reason or "The worker was asked to stop."
        if self.max_seconds is not None and time.monotonic() - self._started > self.max_seconds:
            return (
                f"The job reached the maximum run time of {self.max_seconds / 60:.0f} minutes per run. "
                "Progress up to the last checkpoint is kept; it can be resumed."
            )
        if self._over_ceiling:
            return (
                f"The worker exceeded its memory ceiling of {self.memory_ceiling_mb:.0f} MB "
                f"(peak {self.peak_rss_mb:.0f} MB). Close other applications or raise "
                "CHESSMYTHLAB_WORKER_MEMORY_CEILING_MB, then resume."
            )
        return None

    def check_stop(self) -> None:
        if self._cancel:
            raise JobCancelledError
        reason = self.stop_reason()
        if reason:
            raise JobInterruptedError(reason)


# ------------------------------------------------------------------ worker identity

_FACTORIES: dict[str, sessionmaker[Session]] = {}


def _factory_for(settings: Settings) -> sessionmaker[Session]:
    key = str(settings.db_path)
    found = _FACTORIES.get(key)
    if found is None:
        found = _FACTORIES[key] = make_session_factory(make_engine(settings))
    return found


def write_worker_state(
    settings: Settings,
    current_job: str | None,
    *,
    stopped: bool = False,
    factory: sessionmaker[Session] | None = None,
) -> None:
    """Record the worker's state in the database (throttled; see ``heartbeat``)."""
    with session_scope(factory or _factory_for(settings)) as session:
        heartbeat.beat(session, current_job, stopped=stopped, force=stopped)


def worker_status(
    settings: Settings, factory: sessionmaker[Session] | None = None
) -> dict[str, Any]:
    """Whether a worker is alive, from its heartbeat row in the database.

    Works from any process or container that can read the database; the
    process table is consulted only when the worker ran on this same host.
    """
    try:
        with (factory or _factory_for(settings))() as session:
            return heartbeat.status(session)
    except SQLAlchemyError:  # database not created or not migrated yet
        return {"alive": False, "pid": None, "current_job": None, "heartbeat_at": None}


@contextmanager
def single_worker_lock(settings: Settings) -> Iterator[None]:
    lock_path = settings.db_path.parent / "worker.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("w") as handle:
        if fcntl is not None:
            try:
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise WorkerAlreadyRunningError(
                    "Another Chess MythLab worker is already running; only one may run at a time."
                ) from None
        yield


@contextmanager
def graceful_signals(stop: StopSignal, log: Log) -> Iterator[None]:
    """First Ctrl+C, SIGTERM or SIGHUP: finish the current unit, checkpoint, stop. Second: exit at once.

    SIGHUP is what a terminal sends when its window or tab closes; treating it
    like SIGTERM lets the worker checkpoint instead of dying mid-unit.
    """

    def handler(signum: int, _frame: FrameType | None) -> None:
        if stop.is_set():
            raise KeyboardInterrupt
        name = signal.Signals(signum).name
        stop.set(f"The worker was stopped ({name}) while this job was running.")
        log("Stopping after the current unit of work (press Ctrl+C again to exit immediately)...")

    handled = [signal.SIGINT, signal.SIGTERM]
    if hasattr(signal, "SIGHUP"):  # not available on Windows
        handled.append(signal.SIGHUP)
    previous = {sig: signal.signal(sig, handler) for sig in handled}
    try:
        yield
    finally:
        for sig, old in previous.items():
            signal.signal(sig, old)


PARENT_CHECK_SECONDS = 2.0


def watch_parent(parent_pid: int, stop: StopSignal, log: Log) -> threading.Thread:
    """Stop the worker gracefully if the process that started it exits.

    ``mythlab serve --worker`` stops its worker on a normal shutdown. If the
    server is killed outright it gets no chance to, and the orphaned worker is
    re-parented; this check notices and stops it at the next unit boundary.
    """

    def run() -> None:
        while not stop.is_set():
            if os.getppid() != parent_pid:
                stop.set(
                    "The API server that started this worker exited while this job was running."
                )
                log("The API server exited; stopping after the current unit of work.")
                return
            stop.wait(PARENT_CHECK_SECONDS)

    thread = threading.Thread(target=run, name="mythlab-parent-watch", daemon=True)
    thread.start()
    return thread


# ------------------------------------------------------------------ execution


def execute_job(
    factory: sessionmaker[Session], settings: Settings, job_id: str, stop: StopSignal | None = None
) -> str:
    """Run one claimed job to a final state and return that state."""
    with session_scope(factory) as session:
        job = session.get(JobRecord, job_id)
        assert job is not None
        job_type = job.type
        payload = json.loads(job.payload_json)
        checkpoint = json.loads(job.checkpoint_json) if job.checkpoint_json else {}
        visitor_job = job.owner_id not in {"local", "public"}
    ctx = JobContext(
        factory=factory,
        job_id=job_id,
        checkpoint=checkpoint,
        memory_ceiling_mb=settings.worker_memory_ceiling_mb,
        stop=stop or StopSignal(),
        max_seconds=settings.public_job_max_seconds if settings.is_public and visitor_job else None,
    )
    status, result, reason = "failed", None, None
    try:
        handler = HANDLERS.get(job_type)
        if handler is None:
            raise RuntimeError(f"No handler is registered for job type {job_type!r}.")
        result = handler(ctx, payload, settings)
        status = "completed"
    except JobCancelledError:
        status, reason = (
            "cancelled",
            "Cancelled by request; progress up to the last checkpoint is kept.",
        )
    except JobInterruptedError as exc:
        status, reason = "interrupted", str(exc)
    except Exception as exc:
        trace = traceback.format_tb(exc.__traceback__)[-3:]
        reason = "".join(traceback.format_exception_only(exc)).strip() + "\n" + "".join(trace)
    ctx.sample_memory()
    with session_scope(factory) as session:
        job = session.get(JobRecord, job_id)
        assert job is not None
        job.status = status
        job.status_reason = reason
        job.finished_at = now()
        job.heartbeat_at = now()
        job.cancel_requested = False
        job.peak_rss_mb = round(ctx.peak_rss_mb, 1)
        if result is not None:
            job.result_json = json.dumps(result, sort_keys=True, default=str)
    return status


MAINTENANCE_SECONDS = 600.0


class Maintenance:
    """Periodic housekeeping while the worker is idle (public mode only).

    Deletes data whose grace period has ended, expired sessions and old quota
    counters. Local mode never deletes anything, so this does nothing there.
    """

    def __init__(self) -> None:
        self._last = 0.0

    def run_if_due(self, factory: sessionmaker[Session], settings: Settings, log: Log) -> None:
        if not settings.is_public or time.monotonic() - self._last < MAINTENANCE_SECONDS:
            return
        self._last = time.monotonic()
        from mythlab.access.deletion import purge_due  # noqa: PLC0415
        from mythlab.access.identity import purge_expired_sessions  # noqa: PLC0415
        from mythlab.access.quotas import prune_old_usage  # noqa: PLC0415

        try:
            with session_scope(factory) as session:
                report = purge_due(session, settings)
                purge_expired_sessions(session)
                prune_old_usage(session)
            if report.purged:
                log(f"Permanently deleted {len(report.purged)} object(s) after the grace period.")
        except Exception as exc:  # housekeeping must never stop the worker
            log(f"Maintenance failed and will be retried: {exc}")


def _prepare(settings: Settings) -> sessionmaker[Session]:
    import mythlab.compiler.jobs  # noqa: PLC0415 - registers the experiment handlers
    import mythlab.engines.checks  # noqa: PLC0415 - registers the engine check handlers
    import mythlab.evidence.service  # noqa: PLC0415 - registers the analysis handler
    import mythlab.position_foundry.jobs  # noqa: PLC0415 - registers the Foundry handlers
    import mythlab.simulation.jobs  # noqa: PLC0415 - registers the experiment run handler
    import mythlab.sources.jobs  # noqa: F401, PLC0415 - registers the Chess.com import handler

    upgrade_database(settings)
    return make_session_factory(make_engine(settings))


def run_worker(
    settings: Settings,
    *,
    once: bool = False,
    poll_seconds: float = 1.0,
    log: Log = print,
    handle_signals: bool = False,
    parent_pid: int | None = None,
) -> int:
    """Process jobs until stopped. ``once=True`` drains the queue and returns.

    ``parent_pid`` ties the worker's lifetime to the process that started it.
    """
    factory = _prepare(settings)
    stop = StopSignal()
    processed = 0
    maintenance = Maintenance()
    with single_worker_lock(settings):
        if parent_pid is not None:
            watch_parent(parent_pid, stop, log)
        heartbeat.throttle.reset()
        with session_scope(factory) as session:
            stale = mark_stale_jobs(session)
            heartbeat.beat(session, None, force=True)
        if stale:
            log(f"Marked {stale} job(s) left running by a previous worker as interrupted.")
        signals = graceful_signals(stop, log) if handle_signals else nullcontext()
        with signals:
            try:
                while not stop.is_set():
                    with factory() as session:
                        job = claim(session)
                        job_id = job.id if job else None
                    if job_id is None:
                        if once:
                            break
                        write_worker_state(settings, None, factory=factory)
                        maintenance.run_if_due(factory, settings, log)
                        stop.wait(poll_seconds)
                        continue
                    write_worker_state(settings, job_id, factory=factory)
                    log(f"Running {job_id}...")
                    status = execute_job(factory, settings, job_id, stop)
                    processed += 1
                    log(f"{job_id}: {status}")
            finally:
                write_worker_state(settings, None, stopped=True, factory=factory)
    return processed


def run_job_now(
    settings: Settings, job_id: str, *, log: Log = print, handle_signals: bool = False
) -> str:
    """Run one specific queued job in this process (used by ``--now``)."""
    factory = _prepare(settings)
    stop = StopSignal()
    with single_worker_lock(settings):
        with factory() as session:
            if claim(session, job_id) is None:
                raise RuntimeError(f"Job {job_id} is not queued.")
        signals = graceful_signals(stop, log) if handle_signals else nullcontext()
        with signals:
            try:
                write_worker_state(settings, job_id, factory=factory)
                return execute_job(factory, settings, job_id, stop)
            finally:
                write_worker_state(settings, None, stopped=True, factory=factory)

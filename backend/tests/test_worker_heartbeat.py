# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Worker liveness from the database: what lets the API and worker live in separate containers."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

from mythlab.cli import main
from mythlab.config import Settings
from mythlab.database import (
    WorkerHeartbeatRecord,
    make_engine,
    make_session_factory,
    session_scope,
    upgrade_database,
)
from mythlab.jobs import heartbeat, run_worker, worker_status
from mythlab.jobs.queue import enqueue, now
from tests.conftest import make_settings


def _factory(settings: Settings):  # type: ignore[no-untyped-def]
    upgrade_database(settings)
    return make_session_factory(make_engine(settings))


def test_no_heartbeat_means_not_alive(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    assert worker_status(settings)["alive"] is False  # database not even created
    _factory(settings)
    assert worker_status(settings)["alive"] is False


def test_worker_health_command(tmp_path: Path) -> None:
    """The process-level case (start, SIGTERM) is covered in test_worker_lifecycle.py."""
    settings = make_settings(tmp_path)
    factory = _factory(settings)
    run_worker(settings, once=True, log=lambda _m: None)
    assert main(["worker-health"], settings) == 1  # it ran and stopped
    heartbeat.throttle.reset()
    with session_scope(factory) as session:
        heartbeat.beat(session, None)
    assert main(["worker-health"], settings) == 0


def test_a_worker_in_another_container_is_judged_by_freshness(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    factory = _factory(settings)
    with session_scope(factory) as session:
        session.add(
            WorkerHeartbeatRecord(
                id=heartbeat.WORKER_ID,
                hostname="another-container",
                pid=1,
                started_at=now(),
                heartbeat_at=now(),
                stopped=False,
                version="x",
            )
        )
    assert worker_status(settings, factory)["alive"] is True
    with session_scope(factory) as session:
        row = session.get(WorkerHeartbeatRecord, heartbeat.WORKER_ID)
        assert row is not None
        row.heartbeat_at = now() - timedelta(seconds=heartbeat.ALIVE_SECONDS + 5)
    assert worker_status(settings, factory)["alive"] is False


def test_a_long_unit_of_work_keeps_the_worker_alive(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    factory = _factory(settings)
    with session_scope(factory) as session:
        job = enqueue(session, "noop", {})
        job.status, job.heartbeat_at = "running", now()
        session.add(
            WorkerHeartbeatRecord(
                id=heartbeat.WORKER_ID,
                hostname="another-container",
                pid=1,
                started_at=now(),
                heartbeat_at=now() - timedelta(minutes=5),
                current_job_id=job.id,
                stopped=False,
                version="x",
            )
        )
    assert worker_status(settings, factory)["alive"] is True


def test_heartbeat_writes_are_throttled(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    factory = _factory(settings)
    heartbeat.throttle.reset()
    with session_scope(factory) as session:
        heartbeat.beat(session, None)
    with session_scope(factory) as session:
        first = session.get(WorkerHeartbeatRecord, heartbeat.WORKER_ID)
        assert first is not None
        stamp = first.heartbeat_at
    with session_scope(factory) as session:
        heartbeat.beat(session, None)  # unchanged state within BEAT_SECONDS: no write
    with session_scope(factory) as session:
        again = session.get(WorkerHeartbeatRecord, heartbeat.WORKER_ID)
        assert again is not None and again.heartbeat_at == stamp
    with session_scope(factory) as session:
        heartbeat.beat(session, "job_x")  # state changed: written at once
    with session_scope(factory) as session:
        changed = session.get(WorkerHeartbeatRecord, heartbeat.WORKER_ID)
        assert changed is not None and changed.current_job_id == "job_x"

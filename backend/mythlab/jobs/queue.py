# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Job queue operations on the ``jobs`` table.

State machine::

    queued ──claim──▶ running ──▶ completed
      │                 ├──────▶ failed        ─┐
      │                 ├──────▶ cancelled      ├─resume─▶ queued
      │                 └──────▶ interrupted   ─┘
      └──cancel─────────────────▶ cancelled

``interrupted`` covers every stop that was not the job's fault and not the
user's decision to abandon it: a graceful worker shutdown, the memory ceiling,
or a heartbeat that went stale because the worker process died. The reason is
recorded in ``status_reason``.

Claiming is a conditional UPDATE (``WHERE status = 'queued'``) with a row-count
check, so two workers could never take the same job even if the single-worker
lock were bypassed.
"""

from __future__ import annotations

import json
import secrets
import time
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.engine import CursorResult
from sqlalchemy.orm import Session

from mythlab.database.models import JobRecord

STALE_AFTER_SECONDS = 30
RESUMABLE = frozenset({"interrupted", "cancelled", "failed"})
ACTIVE = frozenset({"queued", "running"})


class JobStateError(ValueError):
    pass


def new_id(prefix: str) -> str:
    """Time-ordered and collision-resistant, e.g. ``job_019a2c4f1e3b7d0c9a52e1``.

    The first 12 hex digits are the creation time in milliseconds, so IDs sort
    by age; 40 random bits make collisions within one millisecond negligible.
    """
    return f"{prefix}_{int(time.time() * 1000):012x}{secrets.token_hex(5)}"


def now() -> datetime:
    return datetime.now(UTC)


def aware(value: datetime | None) -> datetime | None:
    """SQLite returns naive datetimes; every stored time is UTC."""
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def enqueue(session: Session, job_type: str, payload: dict[str, Any]) -> JobRecord:
    job = JobRecord(
        id=new_id("job"),
        type=job_type,
        payload_json=json.dumps(payload, sort_keys=True),
        status="queued",
        progress_done=0,
        cancel_requested=False,
        attempt=0,
        created_at=now(),
    )
    session.add(job)
    session.flush()
    return job


def get_job(session: Session, job_id: str) -> JobRecord | None:
    return session.get(JobRecord, job_id)


def list_jobs(session: Session, limit: int = 50) -> list[JobRecord]:
    return list(
        session.scalars(select(JobRecord).order_by(JobRecord.created_at.desc()).limit(limit))
    )


def request_cancel(session: Session, job_id: str) -> JobRecord:
    job = _require(session, job_id)
    if job.status == "queued":
        job.status = "cancelled"
        job.status_reason = "Cancelled before it started."
        job.finished_at = now()
    elif job.status == "running":
        job.cancel_requested = True  # honoured by the worker at the next unit boundary
    else:
        raise JobStateError(
            f"Job {job_id} is {job.status}; only queued or running jobs can be cancelled."
        )
    return job


def request_resume(session: Session, job_id: str) -> JobRecord:
    job = _require(session, job_id)
    if job.status not in RESUMABLE:
        raise JobStateError(
            f"Job {job_id} is {job.status}; only {', '.join(sorted(RESUMABLE))} jobs can be resumed."
        )
    job.status = "queued"
    job.cancel_requested = False
    job.status_reason = None
    job.finished_at = None
    return job


def claim(session: Session, job_id: str | None = None) -> JobRecord | None:
    """Claim a specific queued job, or the oldest one. Commits on success."""
    stmt = select(JobRecord.id).where(JobRecord.status == "queued")
    stmt = stmt.where(JobRecord.id == job_id) if job_id else stmt.order_by(JobRecord.created_at)
    for candidate in session.scalars(stmt).all():
        result = session.execute(
            update(JobRecord)
            .where(JobRecord.id == candidate, JobRecord.status == "queued")
            .values(
                status="running",
                attempt=JobRecord.attempt + 1,
                started_at=now(),
                heartbeat_at=now(),
            )
        )
        if isinstance(result, CursorResult) and result.rowcount == 1:
            session.commit()
            return session.get(JobRecord, candidate)
    return None


def mark_stale_jobs(session: Session, stale_after: int = STALE_AFTER_SECONDS) -> int:
    """Mark running jobs whose heartbeat is older than ``stale_after`` seconds as interrupted.

    Called when a worker starts. A job left "running" by a worker that was
    killed would otherwise look busy forever.
    """
    cutoff = now() - timedelta(seconds=stale_after)
    count = 0
    for job in session.scalars(select(JobRecord).where(JobRecord.status == "running")):
        beat = aware(job.heartbeat_at)
        if beat is None or beat < cutoff:
            job.status = "interrupted"
            job.status_reason = "The worker stopped responding while this job was running."
            job.finished_at = now()
            count += 1
    return count


def job_to_dict(job: JobRecord) -> dict[str, Any]:
    def iso(value: datetime | None) -> str | None:
        found = aware(value)
        return found.isoformat(timespec="seconds") if found else None

    percent = None
    if job.progress_total:
        percent = round(min(100.0, 100.0 * job.progress_done / job.progress_total), 1)
    return {
        "id": job.id,
        "type": job.type,
        "payload": json.loads(job.payload_json),
        "status": job.status,
        "status_reason": job.status_reason,
        "progress_done": job.progress_done,
        "progress_total": job.progress_total,
        "progress_unit": job.progress_unit,
        "progress_percent": percent,
        "progress_note": job.progress_note,
        "cancel_requested": job.cancel_requested,
        "attempt": job.attempt,
        "result": json.loads(job.result_json) if job.result_json else None,
        "peak_rss_mb": job.peak_rss_mb,
        "created_at": iso(job.created_at),
        "started_at": iso(job.started_at),
        "heartbeat_at": iso(job.heartbeat_at),
        "finished_at": iso(job.finished_at),
    }


def _require(session: Session, job_id: str) -> JobRecord:
    job = session.get(JobRecord, job_id)
    if job is None:
        raise JobStateError(f"Job {job_id} does not exist.")
    return job

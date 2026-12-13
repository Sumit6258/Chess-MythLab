# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Background jobs for experiments: locking and verification.

Both redraw every unit of an experiment, which runs the constructed-position
checks on each variant and can take a while for large samples. As jobs they
report progress, stop at a candidate boundary when cancelled or when the
worker shuts down, and respect the public-mode run time limit.

Neither job writes anything until its draw is complete, and locking writes the
positions and the locked status in one transaction. An interrupted or
cancelled lock therefore leaves the draft exactly as it was; resuming starts
the draw again and produces the same units, because the draw depends only on
the stored spec and the datasets.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from mythlab.access.principal import Tier
from mythlab.compiler import population, service
from mythlab.config import Settings
from mythlab.database import session_scope
from mythlab.database.models import ExperimentRecord, JobRecord
from mythlab.engines.publishing import visible_profile_ids
from mythlab.jobs.queue import ACTIVE, enqueue
from mythlab.jobs.worker import JobContext, register

LOCK_JOB = "experiment.lock"
VERIFY_JOB = "experiment.verify"


def _active_job(session: Session, experiment_id: str) -> str | None:
    for job in session.scalars(
        select(JobRecord).where(
            JobRecord.type.in_((LOCK_JOB, VERIFY_JOB)), JobRecord.status.in_(ACTIVE)
        )
    ):
        if f'"experiment_id": "{experiment_id}"' in job.payload_json:
            return job.id
    return None


def enqueue_lock(
    session: Session,
    settings: Settings,
    record: ExperimentRecord,
    *,
    owner_id: str,
    owners: list[str] | None,
    tier: Tier,
    max_units: int | None,
) -> JobRecord:
    """Check everything that can be checked now, then queue the draw."""
    if (running := _active_job(session, record.id)) is not None:
        raise service.ExperimentError(f"{record.id} already has a job in progress ({running}).")
    plan = service.prepare_lock(
        session,
        settings,
        record,
        owners,
        visible_profile_ids(session, tier),
        max_units=max_units,
    )
    payload = {
        "experiment_id": record.id,
        "spec_sha256": plan.spec_sha256,
        "owners": owners,
        "tier": tier,
        "max_units": max_units,
        "label": f"Lock {record.id} ({plan.spec.sample.n_units:,} units)",
    }
    return enqueue(session, LOCK_JOB, payload, owner_id=owner_id)


def enqueue_verify(
    session: Session, record: ExperimentRecord, *, owner_id: str, owners: list[str] | None
) -> JobRecord:
    if record.status != "locked":
        raise service.ExperimentError("Only a locked experiment can be verified.")
    if (running := _active_job(session, record.id)) is not None:
        raise service.ExperimentError(f"{record.id} already has a job in progress ({running}).")
    payload = {
        "experiment_id": record.id,
        "owners": owners,
        "label": f"Verify {record.id} ({record.unit_count:,} units)",
    }
    return enqueue(session, VERIFY_JOB, payload, owner_id=owner_id)


def _stepper(ctx: JobContext) -> Any:
    def step(done: int, wanted: int) -> None:
        ctx.progress(done, wanted, unit="units")
        ctx.check_stop()

    return step


def _record(session: Session, experiment_id: str) -> ExperimentRecord:
    record = session.get(ExperimentRecord, experiment_id)
    if record is None:
        raise RuntimeError(f"Experiment {experiment_id} no longer exists.")
    return record


@register(LOCK_JOB)
def run_lock(ctx: JobContext, payload: dict[str, Any], settings: Settings) -> dict[str, Any]:
    ctx.progress(0, None, unit="units", note="checking the draft", force=True)
    experiment_id = payload["experiment_id"]
    with session_scope(ctx.factory) as session:
        record = _record(session, experiment_id)
        if record.status == "locked":
            # A resumed job whose first run had already committed.
            return {"experiment_id": record.id, "locked": True, "already_locked": True}
        try:
            plan = service.prepare_lock(
                session,
                settings,
                record,
                payload["owners"],
                visible_profile_ids(session, payload["tier"]),
                max_units=payload["max_units"],
            )
            if plan.spec_sha256 != payload["spec_sha256"]:
                raise service.ExperimentError(
                    "The draft changed after the lock was requested. Lock it again."
                )
            drawn = population.draw(plan.dirs, plan.spec, on_step=_stepper(ctx))
            ctx.check_stop()
            service.finish_lock(session, record, plan, drawn)
        except service.ExperimentError as exc:
            # An expected outcome (too few valid units, a changed draft), not a
            # server fault: the job completes and its result explains why.
            session.rollback()
            return {"experiment_id": experiment_id, "locked": False, "message": str(exc)}
        units = record.unit_count
        result: dict[str, Any] = {
            "experiment_id": record.id,
            "locked": True,
            "spec_sha256": record.spec_sha256,
            "unit_count": units,
        }
    ctx.progress(units, units, unit="units", force=True)
    return result


@register(VERIFY_JOB)
def run_verify(ctx: JobContext, payload: dict[str, Any], settings: Settings) -> dict[str, Any]:
    ctx.progress(0, None, unit="units", note="redrawing the units", force=True)
    with session_scope(ctx.factory) as session:
        record = _record(session, payload["experiment_id"])
        report = service.verify_experiment(
            session, settings, record, payload["owners"], on_step=_stepper(ctx)
        )
    ctx.progress(report["units_redrawn"], report["units_redrawn"], unit="units", force=True)
    return report

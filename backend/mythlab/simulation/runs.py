# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Runs of a locked experiment: readiness, creation, progress and estimates.

A run evaluates every unit and arm of a locked experiment with one engine
profile. Two purposes exist:

* ``primary``: the profile the experiment locked (``evaluator.engine_profile_id``).
* ``sensitivity_budget``: the methodology's sensitivity analysis (section 7),
  the same engine with the same options at four times the node limit.

Each experiment has at most one run of each purpose. Starting a run that
already exists and is unfinished resumes it; a finished run is never redone
(``mythlab experiment reproduce`` re-checks a sample of its evaluations).

Before a run starts, and again when its job starts, the profile must still be
usable: its engine active, the binary unchanged (SHA-256), the profile
reproducible and a passed determinism check on this machine (methodology 9.1).
"""

from __future__ import annotations

import json
from typing import Any, Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from mythlab.compiler.service import evaluator_status
from mythlab.compiler.spec import ExperimentSpec
from mythlab.database.models import (
    EngineCheckRecord,
    EngineProfileRecord,
    EngineRecord,
    ExperimentPositionRecord,
    ExperimentRecord,
    JobRecord,
    RunRecord,
    TrialRecord,
)
from mythlab.engines.profiles import profile_to_dict
from mythlab.engines.registry import iso
from mythlab.jobs.queue import ACTIVE, RESUMABLE, enqueue, new_id, now, request_resume
from mythlab.provenance.fingerprint import run_fingerprint

RUN_JOB = "experiment.run"
Purpose = Literal["primary", "sensitivity_budget"]
PURPOSES: tuple[str, ...] = ("primary", "sensitivity_budget")
BUDGET_FACTOR = 4


class RunError(ValueError):
    """A run cannot be started, with a message fit for the lab owner."""


def spec_of(experiment: ExperimentRecord) -> ExperimentSpec:
    return ExperimentSpec.model_validate_json(experiment.spec_json)


def _profile_pair(session: Session, profile_id: str) -> tuple[EngineProfileRecord, EngineRecord]:
    profile = session.get(EngineProfileRecord, profile_id)
    if profile is None:
        raise RunError(f"Engine profile {profile_id} does not exist.")
    engine = session.get(EngineRecord, profile.engine_id)
    if engine is None:
        raise RunError(f"The engine of profile {profile_id} does not exist.")
    return profile, engine


def check_budget_profile(
    primary: EngineProfileRecord, candidate: EngineProfileRecord
) -> str | None:
    """Why ``candidate`` is not the primary profile at four times the node limit, or None."""
    if primary.limit_type != "nodes":
        return "The budget sensitivity run needs a node-limited primary profile."
    if candidate.engine_id != primary.engine_id:
        return "The sensitivity profile must use the same engine binary as the primary profile."
    if (
        candidate.limit_type != "nodes"
        or candidate.limit_value != BUDGET_FACTOR * primary.limit_value
    ):
        return (
            f"The sensitivity profile must have a node limit of exactly {BUDGET_FACTOR} times "
            f"{primary.limit_value:,}, that is {BUDGET_FACTOR * primary.limit_value:,} nodes."
        )
    same = (
        candidate.threads == primary.threads
        and candidate.hash_mb == primary.hash_mb
        and candidate.multipv == primary.multipv
        and json.loads(candidate.extra_options_json) == json.loads(primary.extra_options_json)
    )
    if not same:
        return "The sensitivity profile must match the primary profile in every other setting."
    return None


def readiness(
    session: Session,
    experiment: ExperimentRecord,
    purpose: Purpose = "primary",
    profile_id: str | None = None,
) -> dict[str, Any]:
    """Whether a run of this purpose can start now, and with which profile."""
    if experiment.status != "locked":
        return {"ready": False, "reason": "Only locked experiments are evaluated."}
    spec = spec_of(experiment)
    primary_id = spec.evaluator.engine_profile_id
    if purpose == "primary":
        profile_id = primary_id
    elif profile_id is None:
        return {"ready": False, "reason": "Choose the profile for the budget sensitivity run."}
    status = evaluator_status(session, profile_id, None)
    if not status["usable"]:
        return {"ready": False, "reason": status["reason"], "profile_id": profile_id}
    profile, engine = _profile_pair(session, profile_id)
    if purpose == "sensitivity_budget":
        primary, _ = _profile_pair(session, primary_id)
        problem = check_budget_profile(primary, profile)
        if problem:
            return {"ready": False, "reason": problem, "profile_id": profile_id}
    return {
        "ready": True,
        "reason": None,
        "profile_id": profile_id,
        "profile": profile_to_dict(profile, engine),
        "engine": {"id": engine.id, "uci_id_name": engine.uci_id_name},
        "estimate_seconds": estimate_seconds(session, profile, experiment),
    }


def budget_candidates(session: Session, experiment: ExperimentRecord) -> list[dict[str, Any]]:
    """Profiles that qualify for the budget sensitivity run, with their readiness."""
    primary_id = spec_of(experiment).evaluator.engine_profile_id
    primary = session.get(EngineProfileRecord, primary_id)
    if primary is None or primary.limit_type != "nodes":
        return []
    out = []
    for profile in session.scalars(
        select(EngineProfileRecord).where(EngineProfileRecord.engine_id == primary.engine_id)
    ):
        if profile.id == primary.id or check_budget_profile(primary, profile) is not None:
            continue
        status = evaluator_status(session, profile.id, None)
        out.append(
            {
                "profile_id": profile.id,
                "name": profile.name,
                "limit_value": profile.limit_value,
                "usable": bool(status["usable"]),
                "reason": status["reason"],
            }
        )
    return out


def estimate_seconds(
    session: Session, profile: EngineProfileRecord, experiment: ExperimentRecord
) -> float | None:
    """Rough duration from the engine's latest benchmark (node-limited profiles only)."""
    if profile.limit_type != "nodes":
        return None
    bench = session.scalars(
        select(EngineCheckRecord)
        .where(EngineCheckRecord.engine_id == profile.engine_id, EngineCheckRecord.kind == "bench")
        .order_by(EngineCheckRecord.created_at.desc())
    ).first()
    if bench is None:
        return None
    nps = json.loads(bench.result_json).get("nodes_per_second") or 0
    if not nps:
        return None
    evaluations = experiment.unit_count * len(spec_of(experiment).arms)
    # A small per-search overhead (new game, hash clear, answer parsing).
    return round(evaluations * (profile.limit_value / nps + 0.02), 1)


def _expected_trials(session: Session, experiment_id: str) -> int:
    return int(
        session.scalar(
            select(func.count())
            .select_from(ExperimentPositionRecord)
            .where(ExperimentPositionRecord.experiment_id == experiment_id)
        )
        or 0
    )


def trial_count(session: Session, run_id: str) -> int:
    return int(
        session.scalar(
            select(func.count()).select_from(TrialRecord).where(TrialRecord.run_id == run_id)
        )
        or 0
    )


def runs_for(session: Session, experiment_id: str) -> list[RunRecord]:
    return list(
        session.scalars(
            select(RunRecord)
            .where(RunRecord.experiment_id == experiment_id)
            .order_by(RunRecord.created_at)
        )
    )


def run_of(session: Session, experiment_id: str, purpose: str) -> RunRecord | None:
    return session.scalars(
        select(RunRecord).where(
            RunRecord.experiment_id == experiment_id, RunRecord.purpose == purpose
        )
    ).first()


def start_run(
    session: Session,
    experiment: ExperimentRecord,
    *,
    purpose: Purpose = "primary",
    profile_id: str | None = None,
    owner_id: str = "local",
) -> tuple[RunRecord, JobRecord]:
    """Queue a run, or resume the unfinished run of this purpose."""
    existing = run_of(session, experiment.id, purpose)
    if existing is not None and existing.status == "complete":
        raise RunError(f"{experiment.id} already has a complete {purpose} run ({existing.id}).")
    if existing is not None and existing.job_id:
        job = session.get(JobRecord, existing.job_id)
        if job is not None and job.status in ACTIVE:
            raise RunError(f"Run {existing.id} is already in progress (job {job.id}).")
        if job is not None and job.status in RESUMABLE:
            check = readiness(session, experiment, purpose, existing.engine_profile_id)
            if not check["ready"]:
                raise RunError(check["reason"])
            return existing, request_resume(session, job.id)
    check = readiness(session, experiment, purpose, profile_id)
    if not check["ready"]:
        raise RunError(check["reason"])
    if existing is None:
        existing = RunRecord(
            id=new_id("run"),
            experiment_id=experiment.id,
            purpose=purpose,
            evaluator_kind="engine",
            engine_profile_id=check["profile_id"],
            owner_id=owner_id,
            status="in_progress",
            expected_trials=_expected_trials(session, experiment.id),
            fingerprint_json=json.dumps(run_fingerprint(), sort_keys=True),
            created_at=now(),
        )
        session.add(existing)
        session.flush()
    job = enqueue(
        session,
        RUN_JOB,
        {
            "run_id": existing.id,
            "experiment_id": experiment.id,
            "label": f"{experiment.id} {purpose} run",
        },
        owner_id=owner_id,
    )
    existing.job_id = job.id
    return existing, job


def run_to_dict(session: Session, run: RunRecord) -> dict[str, Any]:
    job = session.get(JobRecord, run.job_id) if run.job_id else None
    fingerprint = json.loads(run.fingerprint_json)
    return {
        "id": run.id,
        "experiment_id": run.experiment_id,
        "purpose": run.purpose,
        "evaluator_kind": run.evaluator_kind,
        "engine_profile_id": run.engine_profile_id,
        "status": run.status,
        "trials": trial_count(session, run.id),
        "expected_trials": run.expected_trials,
        "job_id": run.job_id,
        "job_status": job.status if job else None,
        "engine": fingerprint.get("engine"),
        "created_at": iso(run.created_at),
        "finished_at": iso(run.finished_at),
    }

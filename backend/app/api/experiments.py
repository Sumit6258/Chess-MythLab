# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Experiment builder and Myth Compiler routes (Phase 4).

Templates, the vocabulary and the question parser are read-only and open to
every caller. Experiments follow the same ownership rules as datasets:

* Local mode: every experiment is visible and changeable.
* Public mode: visitors see curated experiments (created by the administrator
  on the server) and, when signed in, their own. Another account's experiment
  answers 404, exactly like a missing one. Creating, editing and locking need a
  GitHub sign-in and are bounded by per-account limits.

Locking and verification redraw every unit, so they run as background jobs and
answer 202 with a job ID. Counts and previews scan datasets and run the
position checks, so in public mode they need a sign-in too; a locked
experiment's stored positions can be browsed by anyone who can see it. A
locked experiment is never changed: edits answer 409, and the way forward is a
new version.
"""

from __future__ import annotations

import json
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from starlette.concurrency import run_in_threadpool

from app.deps import SessionDep, SettingsDep
from app.redaction import strip_paths
from app.security import PrincipalDep, SignedInDep
from mythlab.access import Principal, can_modify, can_view, visible_owners
from mythlab.access.quotas import QuotaExceededError, consume, job_run_limits
from mythlab.compiler import jobs as experiment_jobs
from mythlab.compiler.extract import parse_question
from mythlab.compiler.service import (
    MAX_PREVIEW,
    ExperimentError,
    count_experiment,
    create_experiment,
    evaluator_status,
    experiment_to_dict,
    list_experiments,
    new_version,
    preview_experiment,
    remove_draft,
    update_draft,
)
from mythlab.compiler.templates import TemplateError, get_template, list_templates
from mythlab.compiler.vocabulary import load_vocabulary
from mythlab.config import Settings
from mythlab.database.models import (
    DatasetRecord,
    EngineProfileRecord,
    ExperimentPositionRecord,
    ExperimentRecord,
    JobRecord,
)
from mythlab.engines.publishing import visible_profile_ids
from mythlab.jobs.queue import ACTIVE

router = APIRouter(tags=["experiments"])

MAX_POSITION_PAGE = 200


# ------------------------------------------------------------------ request bodies


class ParseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1, max_length=1_000)


class CreateExperimentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    template_id: str = Field(min_length=1, max_length=80)
    template_version: int | None = Field(default=None, ge=1)
    parameters: dict[str, Any] = Field(default_factory=dict)
    title: str | None = Field(default=None, min_length=1, max_length=200)
    question: str = Field(min_length=1, max_length=1_000)
    datasets: list[str] = Field(min_length=1, max_length=10)
    origins: list[str] = Field(default_factory=lambda: ["game_derived"], min_length=1)
    engine_profile_id: str = Field(min_length=4, max_length=40)
    n_units: int = Field(ge=10, le=20_000)
    seed: int = Field(default=0, ge=0, le=2**63 - 1)
    max_units_per_group: int = Field(default=2, ge=1, le=50)


class UpdateExperimentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    spec: dict[str, Any]


class ConfirmRequest(BaseModel):
    """Locking and removal are deliberate: the experiment ID must be typed."""

    model_config = ConfigDict(extra="forbid")

    confirm_id: str = Field(min_length=1, max_length=40)


# ------------------------------------------------------------------ helpers


def _not_found(what: str = "Experiment") -> HTTPException:
    return HTTPException(
        status_code=404, detail={"type": "not_found", "message": f"{what} not found."}
    )


def _require(session: SessionDep, experiment_id: str, principal: Principal) -> ExperimentRecord:
    record = session.get(ExperimentRecord, experiment_id)
    if record is None or not can_view(principal, record.owner_id):
        raise _not_found()
    return record


def _require_modifiable(
    session: SessionDep, experiment_id: str, principal: Principal
) -> ExperimentRecord:
    record = _require(session, experiment_id, principal)
    if not can_modify(principal, record.owner_id):
        raise HTTPException(
            status_code=403,
            detail={"type": "read_only", "message": "Curated experiments cannot be changed."},
        )
    return record


def _confirm(record: ExperimentRecord, body: ConfirmRequest) -> None:
    if body.confirm_id != record.id:
        raise ExperimentError(f"Type the experiment ID ({record.id}) to confirm.")


def _out(settings: Settings, body: dict[str, Any]) -> dict[str, Any]:
    return strip_paths(body) if settings.is_public else body


def _active_jobs(session: SessionDep, owner_id: str) -> int:
    return int(
        session.scalar(
            select(func.count())
            .select_from(JobRecord)
            .where(JobRecord.owner_id == owner_id, JobRecord.status.in_(ACTIVE))
        )
        or 0
    )


def _job_limits(session: SessionDep, settings: Settings, principal: Principal) -> None:
    """Visitors' jobs share the dataset job limits: queued jobs and runs per day."""
    if principal.is_local:
        return
    owner = principal.owner_id
    assert owner is not None
    allowed = settings.user_queued_jobs + 1
    if _active_jobs(session, owner) >= allowed:
        raise QuotaExceededError(
            f"At most {allowed} jobs per account can be queued or running.", 60
        )
    consume(session, principal.quota_subject, job_run_limits(settings, principal))


# ------------------------------------------------------------------ compiler


@router.get("/templates")
def templates() -> list[dict[str, Any]]:
    return [t.public() for t in list_templates()]


@router.get("/templates/{template_id}/{version}")
def template(template_id: str, version: int) -> dict[str, Any]:
    try:
        return get_template(template_id, version).public()
    except TemplateError:
        raise _not_found("Template") from None


@router.get("/vocabulary")
def vocabulary() -> dict[str, Any]:
    return load_vocabulary().model_dump(mode="json")


@router.post("/compiler/parse")
def parse(body: ParseRequest) -> dict[str, Any]:
    return parse_question(body.text).public()


@router.get("/compiler/evaluators")
def evaluators(session: SessionDep, principal: PrincipalDep) -> list[dict[str, Any]]:
    """Engine profiles this caller can see, and whether each may evaluate a locked experiment."""
    allowed = visible_profile_ids(session, principal.tier)
    rows = session.scalars(select(EngineProfileRecord).order_by(EngineProfileRecord.name))
    out = []
    for profile in rows:
        if allowed is not None and profile.id not in allowed:
            continue
        status = evaluator_status(session, profile.id, allowed)
        out.append(
            {
                "profile_id": profile.id,
                "name": profile.name,
                "engine": status.get("engine"),
                "limit": f"{profile.limit_value:,} {profile.limit_type}",
                "usable": status["usable"],
                "reason": status["reason"],
            }
        )
    return out


# ------------------------------------------------------------------ experiments


@router.get("/experiments")
def experiments(session: SessionDep, principal: PrincipalDep) -> list[dict[str, Any]]:
    found = list_experiments(session, visible_owners(principal))
    return [experiment_to_dict(r, with_spec=False) for r in found]


@router.post("/experiments", status_code=201)
def create(
    body: CreateExperimentRequest,
    session: SessionDep,
    settings: SettingsDep,
    principal: SignedInDep,
) -> dict[str, Any]:
    owner = principal.owner_id
    assert owner is not None
    if not principal.is_local:
        mine = session.scalar(
            select(func.count(func.distinct(ExperimentRecord.hypothesis_id))).where(
                ExperimentRecord.owner_id == owner
            )
        )
        if int(mine or 0) >= settings.user_max_experiments:
            raise ExperimentError(
                f"The limit is {settings.user_max_experiments} experiments per account."
            )
        if body.n_units > settings.user_max_experiment_units:
            raise ExperimentError(
                f"At most {settings.user_max_experiment_units:,} units per experiment are allowed here."
            )
    # Every dataset must be visible to the caller before it can be named in a spec.
    owners = visible_owners(principal)
    for dataset_id in body.datasets:
        dataset = session.get(DatasetRecord, dataset_id)
        if dataset is None or (owners is not None and dataset.owner_id not in owners):
            raise ExperimentError(f"Dataset {dataset_id} does not exist.")
    record = create_experiment(
        session,
        owner_id=owner,
        template_id=body.template_id,
        template_version=body.template_version,
        parameters=body.parameters,
        title=body.title,
        question=body.question,
        datasets=body.datasets,
        engine_profile_id=body.engine_profile_id,
        n_units=body.n_units,
        seed=body.seed,
        max_units_per_group=body.max_units_per_group,
        origins=body.origins,
    )
    return {"experiment": experiment_to_dict(record)}


@router.get("/experiments/{experiment_id}")
def detail(experiment_id: str, session: SessionDep, principal: PrincipalDep) -> dict[str, Any]:
    return experiment_to_dict(_require(session, experiment_id, principal))


@router.put("/experiments/{experiment_id}")
def update(
    experiment_id: str,
    body: UpdateExperimentRequest,
    session: SessionDep,
    settings: SettingsDep,
    principal: SignedInDep,
) -> dict[str, Any]:
    record = _require_modifiable(session, experiment_id, principal)
    if not principal.is_local:
        n_units = body.spec.get("sample", {}).get("n_units")
        if isinstance(n_units, int) and n_units > settings.user_max_experiment_units:
            raise ExperimentError(
                f"At most {settings.user_max_experiment_units:,} units per experiment are allowed here."
            )
    return experiment_to_dict(update_draft(session, record, body.spec))


@router.get("/experiments/{experiment_id}/history")
def history(
    experiment_id: str, session: SessionDep, principal: PrincipalDep
) -> list[dict[str, Any]]:
    record = _require(session, experiment_id, principal)
    versions = session.scalars(
        select(ExperimentRecord)
        .where(ExperimentRecord.hypothesis_id == record.hypothesis_id)
        .order_by(ExperimentRecord.version)
    )
    return [
        experiment_to_dict(v, with_spec=False) for v in versions if can_view(principal, v.owner_id)
    ]


@router.get("/experiments/{experiment_id}/count")
async def count(
    experiment_id: str, session: SessionDep, settings: SettingsDep, principal: SignedInDep
) -> dict[str, Any]:
    record = _require(session, experiment_id, principal)
    owners = visible_owners(principal)
    return _out(
        settings, await run_in_threadpool(count_experiment, session, settings, record, owners)
    )


@router.get("/experiments/{experiment_id}/preview")
async def preview(
    experiment_id: str,
    session: SessionDep,
    settings: SettingsDep,
    principal: SignedInDep,
    n: Annotated[int, Query(ge=1, le=MAX_PREVIEW)] = 6,
) -> dict[str, Any]:
    record = _require(session, experiment_id, principal)
    owners = visible_owners(principal)
    return _out(
        settings,
        await run_in_threadpool(preview_experiment, session, settings, record, owners, n),
    )


@router.post("/experiments/{experiment_id}/lock", status_code=202)
def lock(
    experiment_id: str,
    body: ConfirmRequest,
    session: SessionDep,
    settings: SettingsDep,
    principal: SignedInDep,
) -> dict[str, str]:
    record = _require_modifiable(session, experiment_id, principal)
    _confirm(record, body)
    owner = principal.owner_id
    assert owner is not None
    _job_limits(session, settings, principal)
    job = experiment_jobs.enqueue_lock(
        session,
        settings,
        record,
        owner_id=owner,
        owners=visible_owners(principal),
        tier=principal.tier,
        max_units=None if principal.is_local else settings.user_max_experiment_units,
    )
    return {"job_id": job.id}


@router.post("/experiments/{experiment_id}/verify", status_code=202)
def verify(
    experiment_id: str, session: SessionDep, settings: SettingsDep, principal: SignedInDep
) -> dict[str, str]:
    record = _require(session, experiment_id, principal)
    owner = principal.owner_id
    assert owner is not None
    _job_limits(session, settings, principal)
    job = experiment_jobs.enqueue_verify(
        session, record, owner_id=owner, owners=visible_owners(principal)
    )
    return {"job_id": job.id}


@router.post("/experiments/{experiment_id}/versions", status_code=201)
def versions(experiment_id: str, session: SessionDep, principal: SignedInDep) -> dict[str, Any]:
    record = _require_modifiable(session, experiment_id, principal)
    return {"experiment": experiment_to_dict(new_version(session, record))}


@router.post("/experiments/{experiment_id}/remove")
def remove(
    experiment_id: str, body: ConfirmRequest, session: SessionDep, principal: SignedInDep
) -> dict[str, str]:
    record = _require_modifiable(session, experiment_id, principal)
    _confirm(record, body)
    remove_draft(session, record)
    return {"removed": experiment_id}


@router.get("/experiments/{experiment_id}/spec")
def spec_file(experiment_id: str, session: SessionDep, principal: PrincipalDep) -> Response:
    """The canonical spec exactly as stored (and, once locked, as hashed)."""
    record = _require(session, experiment_id, principal)
    return Response(
        content=record.spec_json,
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="{record.id}.spec.json"'},
    )


@router.get("/experiments/{experiment_id}/positions")
def positions(
    experiment_id: str,
    session: SessionDep,
    principal: PrincipalDep,
    after: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=MAX_POSITION_PAGE)] = 60,
) -> dict[str, Any]:
    """The stored arms of a locked experiment, in storage order, paged by row ID."""
    record = _require(session, experiment_id, principal)
    rows = list(
        session.scalars(
            select(ExperimentPositionRecord)
            .where(
                ExperimentPositionRecord.experiment_id == record.id,
                ExperimentPositionRecord.id > after,
            )
            .order_by(ExperimentPositionRecord.id)
            .limit(limit)
        )
    )
    return {
        "rows": [
            {
                "pair_id": r.pair_id,
                "arm": r.arm,
                "position_id": r.position_id,
                "fen": r.fen,
                "group_id": r.group_id,
                "origin": r.origin,
                "features": json.loads(r.features_json),
            }
            for r in rows
        ],
        "next_after": rows[-1].id if len(rows) == limit else None,
    }

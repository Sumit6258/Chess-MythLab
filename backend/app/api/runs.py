# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Experiment runs and analyses in the local research lab.

Runs use the local engine for a long time, so these routes exist only in
local mode (404 in public mode) and the run and analysis jobs refuse to start
there. Published results reach the public site only through
``mythlab publish``.
"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app.api.experiments import _require
from app.deps import SessionDep
from app.security import PrincipalDep, local_only
from mythlab.evidence import service as evidence
from mythlab.simulation import runs as run_service

router = APIRouter(tags=["runs"], dependencies=[Depends(local_only)])


class StartRun(BaseModel):
    model_config = ConfigDict(extra="forbid")

    purpose: Literal["primary", "sensitivity_budget"] = "primary"
    profile_id: str | None = Field(default=None, min_length=4, max_length=40)


def _conflict(exc: Exception) -> HTTPException:
    return HTTPException(status_code=409, detail={"type": "run_refused", "message": str(exc)})


@router.get("/experiments/{experiment_id}/runs")
def runs(experiment_id: str, session: SessionDep, principal: PrincipalDep) -> dict[str, Any]:
    record = _require(session, experiment_id, principal)
    found = run_service.runs_for(session, record.id)
    by_purpose = {run.purpose: run for run in found}
    primary = by_purpose.get("primary")
    readiness: dict[str, Any] = {}
    if record.status == "locked" and (primary is None or primary.status != "complete"):
        readiness = run_service.readiness(session, record, "primary")
    latest = evidence.latest_analysis(session, record.id)
    return {
        "experiment_id": record.id,
        "runs": [run_service.run_to_dict(session, run) for run in found],
        "analysis": {
            "id": latest.id,
            "classification": latest.classification,
            "created_at": latest.created_at.isoformat(timespec="seconds"),
            "run_id": latest.run_id,
            "sensitivity_run_id": latest.sensitivity_run_id,
        }
        if latest
        else None,
        "primary_readiness": readiness or None,
        "budget_candidates": run_service.budget_candidates(session, record)
        if record.status == "locked"
        else [],
    }


@router.post("/experiments/{experiment_id}/runs", status_code=202)
def start(
    experiment_id: str, body: StartRun, session: SessionDep, principal: PrincipalDep
) -> dict[str, Any]:
    record = _require(session, experiment_id, principal)
    try:
        run, job = run_service.start_run(
            session, record, purpose=body.purpose, profile_id=body.profile_id
        )
    except run_service.RunError as exc:
        raise _conflict(exc) from None
    return {"run": run_service.run_to_dict(session, run), "job_id": job.id}


@router.post("/experiments/{experiment_id}/analyses", status_code=202)
def analyse(experiment_id: str, session: SessionDep, principal: PrincipalDep) -> dict[str, str]:
    record = _require(session, experiment_id, principal)
    try:
        job_id = evidence.enqueue_analysis(session, record)
    except evidence.AnalysisError as exc:
        raise _conflict(exc) from None
    return {"job_id": job_id}


@router.get("/experiments/{experiment_id}/analysis")
def analysis(experiment_id: str, session: SessionDep, principal: PrincipalDep) -> dict[str, Any]:
    record = _require(session, experiment_id, principal)
    latest = evidence.latest_analysis(session, record.id)
    if latest is None:
        raise HTTPException(
            status_code=404,
            detail={"type": "not_found", "message": f"{record.id} has not been analysed yet."},
        )
    return evidence.analysis_to_dict(latest)

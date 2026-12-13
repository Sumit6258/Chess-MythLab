# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Job routes: status, cancel, resume, and worker liveness.

Public mode: visitors see and control only their own jobs; anything else
answers 404. Anonymous visitors have no jobs. Failure details stay in the
server log and are replaced by a reference in public responses.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request

from app.deps import SessionDep, SettingsDep
from app.redaction import job_for_public
from app.security import PrincipalDep
from mythlab.access import Principal
from mythlab.access.quotas import consume, job_run_limits
from mythlab.config import Settings
from mythlab.database.models import JobRecord
from mythlab.jobs import (
    get_job,
    job_to_dict,
    list_jobs,
    request_cancel,
    request_resume,
    worker_status,
)

router = APIRouter(prefix="/jobs", tags=["jobs"])


def _owners(principal: Principal) -> list[str] | None:
    if principal.is_local:
        return None
    return [principal.user_id] if principal.user_id else []


def _out(settings: Settings, job: JobRecord) -> dict[str, Any]:
    body = job_to_dict(job)
    return job_for_public(body) if settings.is_public else body


def _require(session: SessionDep, job_id: str, principal: Principal) -> JobRecord:
    found = get_job(session, job_id)
    owners = _owners(principal)
    if found is None or (owners is not None and found.owner_id not in owners):
        raise HTTPException(
            status_code=404, detail={"type": "not_found", "message": "Job not found."}
        )
    return found


@router.get("")
def jobs(
    request: Request, session: SessionDep, settings: SettingsDep, principal: PrincipalDep
) -> dict[str, Any]:
    owners = _owners(principal)
    found = [] if owners == [] else list_jobs(session, owners=owners)
    worker = worker_status(settings, request.app.state.session_factory)
    if settings.is_public:
        worker = {"alive": worker["alive"], "pid": None, "current_job": None}
    return {"worker": worker, "jobs": [_out(settings, j) for j in found]}


@router.get("/{job_id}")
def job(
    job_id: str, session: SessionDep, settings: SettingsDep, principal: PrincipalDep
) -> dict[str, Any]:
    return _out(settings, _require(session, job_id, principal))


@router.post("/{job_id}/cancel")
def cancel(
    job_id: str, session: SessionDep, settings: SettingsDep, principal: PrincipalDep
) -> dict[str, Any]:
    _require(session, job_id, principal)
    return _out(settings, request_cancel(session, job_id))


@router.post("/{job_id}/resume")
def resume(
    job_id: str, session: SessionDep, settings: SettingsDep, principal: PrincipalDep
) -> dict[str, Any]:
    _require(session, job_id, principal)
    consume(session, principal.quota_subject, job_run_limits(settings, principal))
    return _out(settings, request_resume(session, job_id))

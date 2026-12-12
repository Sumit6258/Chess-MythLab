# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Job routes: status, cancel, resume, and worker liveness."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException

from app.deps import SessionDep, SettingsDep
from mythlab.jobs import (
    get_job,
    job_to_dict,
    list_jobs,
    request_cancel,
    request_resume,
    worker_status,
)

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.get("")
def jobs(session: SessionDep, settings: SettingsDep) -> dict[str, Any]:
    return {"worker": worker_status(settings), "jobs": [job_to_dict(j) for j in list_jobs(session)]}


@router.get("/{job_id}")
def job(job_id: str, session: SessionDep) -> dict[str, Any]:
    found = get_job(session, job_id)
    if found is None:
        raise HTTPException(
            status_code=404, detail={"type": "not_found", "message": "Job not found."}
        )
    return job_to_dict(found)


@router.post("/{job_id}/cancel")
def cancel(job_id: str, session: SessionDep) -> dict[str, Any]:
    return job_to_dict(request_cancel(session, job_id))


@router.post("/{job_id}/resume")
def resume(job_id: str, session: SessionDep) -> dict[str, Any]:
    return job_to_dict(request_resume(session, job_id))

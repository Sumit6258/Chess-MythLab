# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Chess.com imports for the local research lab.

These routes exist only in local mode (404 in public mode). Listing a
player's archive months makes one request to the Chess.com Published-Data
API; an import runs as a background job with progress and cancellation.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import ValidationError

from app.deps import SessionDep, SettingsDep
from app.security import local_only
from mythlab.jobs.queue import enqueue
from mythlab.sources.chesscom import ChessComClient, ChessComError
from mythlab.sources.jobs import JOB_TYPE, MAX_GAMES, MAX_MONTHS, ChessComImportParams
from mythlab.sources.provenance import SOURCE_NAME
from mythlab.storage.datadir import require_ready

router = APIRouter(prefix="/sources/chesscom", tags=["sources"], dependencies=[Depends(local_only)])

_STATUS = {"invalid": 422, "not_found": 404, "rate_limited": 429, "too_large": 502}


def _error(exc: ChessComError) -> HTTPException:
    return HTTPException(
        status_code=_STATUS.get(exc.code, 502),
        detail={"type": f"chesscom_{exc.code}", "message": str(exc)},
    )


@router.get("")
def describe(settings: SettingsDep) -> dict[str, Any]:
    """What an import does, for the interface to show before anything is fetched."""
    return {
        "source_name": SOURCE_NAME,
        "contact_configured": bool(settings.chesscom_contact),
        "max_months": MAX_MONTHS,
        "max_games": MAX_GAMES,
        "time_classes": ["bullet", "blitz", "rapid", "daily"],
        "redistribution": "not cleared",
    }


@router.get("/archives")
def archives(
    settings: SettingsDep, username: Annotated[str, Query(min_length=1, max_length=40)]
) -> dict[str, Any]:
    """The months in which a player has games, newest first. One request to Chess.com."""
    status = require_ready(settings)
    assert status.path is not None
    client = ChessComClient(
        cache_dir=status.path / "cache" / "chesscom",
        contact=settings.chesscom_contact,
        retries=1,
        timeout=15.0,
    )
    try:
        months = client.archives(username)
    except ChessComError as exc:
        raise _error(exc) from None
    return {"username": username.strip().lower(), "months": [str(m) for m in reversed(months)]}


@router.post("/imports", status_code=202)
def start_import(
    body: dict[str, Any], session: SessionDep, settings: SettingsDep
) -> dict[str, Any]:
    """Queue an import job. The body is validated as ChessComImportParams."""
    require_ready(settings)
    try:
        params = ChessComImportParams.model_validate(body)
    except ValidationError as exc:
        first = exc.errors()[0]
        message = str(first.get("msg", "Invalid import settings.")).removeprefix("Value error, ")
        raise HTTPException(
            status_code=422, detail={"type": "invalid", "message": message}
        ) from None
    job = enqueue(session, JOB_TYPE, params.model_dump(mode="json"))
    return {"job_id": job.id, "params": params.model_dump(mode="json")}

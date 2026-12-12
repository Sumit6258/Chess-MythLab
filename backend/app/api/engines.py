# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Engine registry, profiles, checks and capped analysis."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session, sessionmaker

from app.deps import SessionDep, SettingsDep
from mythlab.engines.analysis import AnalysisRequest, analyse
from mythlab.engines.checks import CheckRequest, queue_check
from mythlab.engines.logs import log_path, tail
from mythlab.engines.profiles import ProfileSpec, create_profile, profile_to_dict
from mythlab.engines.registry import (
    candidates,
    engine_to_dict,
    get_engine,
    list_engines,
    register_engine,
    retire_engine,
)

router = APIRouter(prefix="/engines", tags=["engines"])


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str = Field(min_length=1, max_length=1000)
    display_name: str | None = Field(default=None, max_length=120)


@router.get("")
def engines(
    session: SessionDep, *, include_retired: Annotated[bool, Query()] = False
) -> list[dict[str, Any]]:
    return [
        engine_to_dict(session, e) for e in list_engines(session, include_retired=include_retired)
    ]


@router.get("/candidates")
def engine_candidates(settings: SettingsDep) -> list[dict[str, Any]]:
    """Existing engine programs that could be registered. Nothing is started or downloaded."""
    return candidates(settings)


@router.post("", status_code=201)
def register(body: RegisterRequest, session: SessionDep, settings: SettingsDep) -> dict[str, Any]:
    engine, created = register_engine(session, settings, body.path, display_name=body.display_name)
    return {"engine": engine_to_dict(session, engine, details=True), "created": created}


@router.get("/{engine_id}")
def detail(engine_id: str, session: SessionDep) -> dict[str, Any]:
    return engine_to_dict(session, get_engine(session, engine_id), details=True)


@router.post("/{engine_id}/retire")
def retire(engine_id: str, session: SessionDep) -> dict[str, Any]:
    return engine_to_dict(session, retire_engine(session, engine_id))


@router.post("/{engine_id}/profiles", status_code=201)
def new_profile(
    engine_id: str, spec: ProfileSpec, session: SessionDep, settings: SettingsDep
) -> dict[str, Any]:
    engine = get_engine(session, engine_id)
    return profile_to_dict(create_profile(session, settings, engine, spec), engine)


@router.post("/{engine_id}/checks", status_code=202)
def new_check(engine_id: str, body: CheckRequest, session: SessionDep) -> dict[str, str]:
    return {"job_id": queue_check(session, engine_id, body)}


@router.post("/{engine_id}/analyse")
def analyse_position(
    engine_id: str, body: AnalysisRequest, request: Request, settings: SettingsDep
) -> dict[str, Any]:
    # No request-scoped session: a search can take up to the time cap, and a
    # database transaction should not stay open that long.
    factory: sessionmaker[Session] = request.app.state.session_factory
    return analyse(factory, settings, engine_id, body)


@router.get("/{engine_id}/log")
def engine_log(
    engine_id: str,
    session: SessionDep,
    settings: SettingsDep,
    *,
    lines: Annotated[int, Query(ge=1, le=1000)] = 200,
) -> dict[str, Any]:
    get_engine(session, engine_id)
    return {"lines": tail(log_path(settings, engine_id), lines)}

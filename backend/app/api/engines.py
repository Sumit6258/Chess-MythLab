# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Engine registry, profiles, checks and capped analysis.

Public mode: visitors see active engines with the profiles published for their
tier, and may analyse with those profiles only, within their tier's node, line
and rate limits. Registration, profile creation, checks and logs are
administrator functions on the server's command line and answer 404 here.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session, sessionmaker

from app.deps import SessionDep, SettingsDep
from app.redaction import engine_for_public, strip_paths
from app.security import PrincipalDep, local_only, not_found
from mythlab.access import Principal
from mythlab.access.quotas import analysis_limits, consume
from mythlab.config import Settings
from mythlab.database import session_scope
from mythlab.engines.analysis import AnalysisError, AnalysisRequest, analyse
from mythlab.engines.checks import CheckRequest, queue_check
from mythlab.engines.logs import log_path, tail
from mythlab.engines.profiles import ProfileSpec, create_profile, profile_to_dict
from mythlab.engines.publishing import visible_profile_ids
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


def _public_engine(session: Session, engine_id: str, principal: Principal) -> dict[str, Any]:
    """An engine as a visitor sees it, or 404 if it has nothing published for them."""
    allowed = visible_profile_ids(session, principal.tier) or set()
    try:
        engine = get_engine(session, engine_id)
    except Exception:
        raise not_found("Engine not found.") from None
    full = engine_to_dict(session, engine)
    profiles = [strip_paths(p) for p in full["profiles"] if p["id"] in allowed]
    if engine.status != "active" or not profiles:
        raise not_found("Engine not found.")
    return engine_for_public(full, profiles)


@router.get("")
def engines(
    session: SessionDep,
    settings: SettingsDep,
    principal: PrincipalDep,
    *,
    include_retired: Annotated[bool, Query()] = False,
) -> list[dict[str, Any]]:
    if not settings.is_public:
        return [
            engine_to_dict(session, e)
            for e in list_engines(session, include_retired=include_retired)
        ]
    out = []
    for engine in list_engines(session):
        try:
            out.append(_public_engine(session, engine.id, principal))
        except Exception:  # noqa: S112 - engines with nothing published are simply not listed
            continue
    return out


@router.get("/candidates", dependencies=[Depends(local_only)])
def engine_candidates(settings: SettingsDep) -> list[dict[str, Any]]:
    """Existing engine programs that could be registered. Nothing is started or downloaded."""
    return candidates(settings)


@router.post("", status_code=201, dependencies=[Depends(local_only)])
def register(body: RegisterRequest, session: SessionDep, settings: SettingsDep) -> dict[str, Any]:
    engine, created = register_engine(session, settings, body.path, display_name=body.display_name)
    return {"engine": engine_to_dict(session, engine, details=True), "created": created}


@router.get("/{engine_id}")
def detail(
    engine_id: str, session: SessionDep, settings: SettingsDep, principal: PrincipalDep
) -> dict[str, Any]:
    if settings.is_public:
        return _public_engine(session, engine_id, principal)
    return engine_to_dict(session, get_engine(session, engine_id), details=True)


@router.post("/{engine_id}/retire", dependencies=[Depends(local_only)])
def retire(engine_id: str, session: SessionDep) -> dict[str, Any]:
    return engine_to_dict(session, retire_engine(session, engine_id))


@router.post("/{engine_id}/profiles", status_code=201, dependencies=[Depends(local_only)])
def new_profile(
    engine_id: str, spec: ProfileSpec, session: SessionDep, settings: SettingsDep
) -> dict[str, Any]:
    engine = get_engine(session, engine_id)
    return profile_to_dict(create_profile(session, settings, engine, spec), engine)


@router.post("/{engine_id}/checks", status_code=202, dependencies=[Depends(local_only)])
def new_check(engine_id: str, body: CheckRequest, session: SessionDep) -> dict[str, str]:
    return {"job_id": queue_check(session, engine_id, body)}


def public_analysis_settings(settings: Settings, principal: Principal) -> tuple[Settings, int]:
    """The caps for one visitor tier, as a settings copy. Returns (settings, max lines)."""
    if principal.signed_in:
        nodes, lines = settings.analysis_user_max_nodes, settings.analysis_user_max_multipv
    else:
        nodes, lines = (
            settings.analysis_anonymous_max_nodes,
            settings.analysis_anonymous_max_multipv,
        )
    capped = settings.model_copy(
        update={
            "engine_analyse_max_nodes": min(nodes, settings.engine_analyse_max_nodes),
            "engine_analyse_timeout_seconds": min(
                settings.analysis_public_timeout_seconds, settings.engine_analyse_timeout_seconds
            ),
        }
    )
    return capped, lines


@router.post("/{engine_id}/analyse")
def analyse_position(
    engine_id: str,
    body: AnalysisRequest,
    request: Request,
    settings: SettingsDep,
    principal: PrincipalDep,
) -> dict[str, Any]:
    # No request-scoped session: a search can take up to the time cap, and a
    # database transaction should not stay open that long.
    factory: sessionmaker[Session] = request.app.state.session_factory
    if not settings.is_public:
        return analyse(factory, settings, engine_id, body)

    if body.nodes is not None:
        raise AnalysisError(
            "Custom node limits are not available here; choose a published profile."
        )
    if body.profile_id is None:
        raise AnalysisError("Choose one of the published profiles.")
    with session_scope(factory) as session:
        engine = _public_engine(session, engine_id, principal)
        profile = next((p for p in engine["profiles"] if p["id"] == body.profile_id), None)
        if profile is None:
            raise not_found("Profile not found.")
        # Counted before the search: a refused or failed search still used the slot.
        consume(session, principal.quota_subject, analysis_limits(settings, principal))
    capped, max_lines = public_analysis_settings(settings, principal)
    notes: list[str] = []
    wanted = body.multipv or int(profile["multipv"])
    effective = min(wanted, max_lines)
    if effective < wanted:
        notes.append(
            f"Lines reduced from {wanted} to {effective}, the limit for this account type."
        )
    # Only an actual change is sent as an override, so an unchanged request
    # still belongs to the published profile.
    override = None if effective == int(profile["multipv"]) else effective
    raw = analyse(factory, capped, engine_id, body.model_copy(update={"multipv": override}))
    result: dict[str, Any] = strip_paths(raw)
    if notes:
        result["notes"] = [*notes, *result.get("notes", [])]
    return result


@router.get("/{engine_id}/log", dependencies=[Depends(local_only)])
def engine_log(
    engine_id: str,
    session: SessionDep,
    settings: SettingsDep,
    *,
    lines: Annotated[int, Query(ge=1, le=1000)] = 200,
) -> dict[str, Any]:
    get_engine(session, engine_id)
    return {"lines": tail(log_path(settings, engine_id), lines)}

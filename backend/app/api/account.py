# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Session, GitHub sign-in, account, and PGN upload routes.

``GET /api/session`` works in both modes and tells the frontend which mode the
server runs in, so it can hide what does not exist there. Everything else in
this module is part of public mode, except uploads, which also work locally.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select

from app.deps import SessionDep, SettingsDep
from app.security import (
    BINDING_COOKIE,
    SESSION_COOKIE,
    PrincipalDep,
    SignedInDep,
    not_found,
)
from mythlab.access import deletion
from mythlab.access.identity import (
    GitHubClient,
    SignInError,
    begin_sign_in,
    complete_sign_in,
    create_session,
    end_session,
)
from mythlab.access.quotas import usage
from mythlab.config import Settings
from mythlab.database.models import DatasetRecord, UploadRecord, UserRecord
from mythlab.jobs.queue import aware, now
from mythlab.position_foundry.uploads import (
    list_uploads,
    store_upload,
    upload_path,
    upload_source,
    upload_to_dict,
)

router = APIRouter(tags=["account"])
ClientFactory = Callable[[Settings], GitHubClient]


def _public_only(settings: SettingsDep) -> None:
    if not settings.is_public:
        raise not_found()


PublicOnly = Depends(_public_only)


def _limits(settings: Settings, signed_in: bool) -> dict[str, Any]:
    if signed_in:
        return {
            "requests_per_minute": settings.rate_user_per_minute,
            "analyses_per_minute": settings.analysis_user_per_minute,
            "analyses_per_day": settings.analysis_user_per_day,
            "analysis_max_nodes": settings.analysis_user_max_nodes,
            "analysis_max_lines": settings.analysis_user_max_multipv,
            "datasets": settings.user_max_datasets,
            "positions_per_dataset": settings.user_max_dataset_positions,
            "experiments": settings.user_max_experiments,
            "units_per_experiment": settings.user_max_experiment_units,
            "storage_bytes": settings.user_storage_bytes,
            "upload_bytes": settings.user_upload_bytes,
            "queued_jobs": settings.user_queued_jobs,
            "job_runs_per_day": settings.user_job_runs_per_day,
            "job_max_minutes": round(settings.public_job_max_seconds / 60),
        }
    return {
        "requests_per_minute": settings.rate_anonymous_per_minute,
        "analyses_per_minute": settings.analysis_anonymous_per_minute,
        "analyses_per_day": settings.analysis_anonymous_per_day,
        "analysis_max_nodes": settings.analysis_anonymous_max_nodes,
        "analysis_max_lines": settings.analysis_anonymous_max_multipv,
        "datasets": 0,
        "positions_per_dataset": 0,
        "experiments": 0,
        "units_per_experiment": 0,
        "storage_bytes": 0,
        "upload_bytes": 0,
        "queued_jobs": 0,
        "job_runs_per_day": 0,
        "job_max_minutes": 0,
    }


def _user_dict(settings: Settings, user: UserRecord) -> dict[str, Any]:
    requested = aware(user.deletion_requested_at)
    return {
        "login": user.login,
        "status": user.status,
        "created_at": user.created_at.isoformat(timespec="seconds"),
        "deletion_requested_at": requested.isoformat(timespec="seconds") if requested else None,
        "permanent_deletion_at": (
            (requested + timedelta(days=settings.deletion_grace_days)).isoformat(timespec="seconds")
            if requested
            else None
        ),
    }


@router.get("/session")
def current_session(
    session: SessionDep, settings: SettingsDep, principal: PrincipalDep
) -> dict[str, Any]:
    if not settings.is_public:
        return {
            "mode": "local",
            "signed_in": False,
            "user": None,
            "sign_in_available": False,
            "limits": None,
            "privacy": None,
        }
    user = session.get(UserRecord, principal.user_id) if principal.user_id else None
    return {
        "mode": "public",
        "signed_in": user is not None,
        "user": _user_dict(settings, user) if user is not None else None,
        "sign_in_available": settings.github_configured,
        "limits": _limits(settings, user is not None),
        "privacy": {
            "deletion_grace_days": settings.deletion_grace_days,
            "backup_retention_days": settings.backup_retention_days,
            "session_days": settings.session_days,
        },
    }


# ------------------------------------------------------------------ GitHub sign-in


def _cookie(response: Response, name: str, value: str, max_age: int, path: str = "/") -> None:
    response.set_cookie(
        name, value, max_age=max_age, path=path, secure=True, httponly=True, samesite="lax"
    )


def _frontend(settings: Settings, return_to: str) -> str:
    return settings.frontend_url.rstrip("/") + return_to


@router.get("/auth/github/start", dependencies=[PublicOnly])
def github_start(
    session: SessionDep,
    settings: SettingsDep,
    return_to: Annotated[str | None, Query(max_length=300)] = None,
) -> RedirectResponse:
    try:
        start = begin_sign_in(session, settings, return_to)
    except SignInError:
        return RedirectResponse(
            _frontend(settings, "/#/account?signin=unavailable"), status_code=303
        )
    response = RedirectResponse(start.authorize_url, status_code=303)
    _cookie(response, BINDING_COOKIE, start.binding, 600, path="/api/auth/github")
    return response


@router.get("/auth/github/callback", dependencies=[PublicOnly])
def github_callback(
    request: Request,
    session: SessionDep,
    settings: SettingsDep,
    *,
    code: Annotated[str | None, Query(max_length=200)] = None,
    state: Annotated[str | None, Query(max_length=200)] = None,
    error: Annotated[str | None, Query(max_length=100)] = None,
) -> RedirectResponse:
    def fail(reason: str) -> RedirectResponse:
        response = RedirectResponse(
            _frontend(settings, f"/#/account?signin={reason}"), status_code=303
        )
        response.delete_cookie(
            BINDING_COOKIE, path="/api/auth/github", secure=True, httponly=True, samesite="lax"
        )
        return response

    if error or not code or not state:
        return fail("cancelled" if error == "access_denied" else "failed")
    factory: ClientFactory = request.app.state.github_client_factory
    try:
        user, return_to = complete_sign_in(
            session,
            settings,
            factory(settings),
            code=code,
            state=state,
            binding=request.cookies.get(BINDING_COOKIE),
        )
    except SignInError:
        # Returning normally commits the request's transaction, so the used
        # state stays deleted even though sign-in failed.
        return fail("failed")
    raw = create_session(session, settings, user.id)
    response = RedirectResponse(_frontend(settings, return_to), status_code=303)
    _cookie(response, SESSION_COOKIE, raw, settings.session_days * 86400)
    response.delete_cookie(
        BINDING_COOKIE, path="/api/auth/github", secure=True, httponly=True, samesite="lax"
    )
    return response


@router.post("/auth/logout", status_code=204, dependencies=[PublicOnly])
def logout(request: Request, session: SessionDep) -> Response:
    end_session(session, request.cookies.get(SESSION_COOKIE))
    response = Response(status_code=204)
    response.delete_cookie(SESSION_COOKIE, path="/", secure=True, httponly=True, samesite="lax")
    return response


# ------------------------------------------------------------------ account


def _signed_in_user(session: SessionDep, principal: SignedInDep) -> UserRecord:
    if principal.user_id is None:  # local mode has no account
        raise not_found()
    user = session.get(UserRecord, principal.user_id)
    if user is None:
        raise not_found()
    return user


UserDep = Annotated[UserRecord, Depends(_signed_in_user)]


@router.get("/account", dependencies=[PublicOnly])
def account(session: SessionDep, settings: SettingsDep, user: UserDep) -> dict[str, Any]:
    subject = f"user:{user.id}"
    datasets = session.scalar(
        select(func.count())
        .select_from(DatasetRecord)
        .where(DatasetRecord.owner_id == user.id, DatasetRecord.status != "removed")
    )
    return {
        "user": _user_dict(settings, user),
        "limits": _limits(settings, True),
        "usage": {
            "datasets": int(datasets or 0),
            "storage_bytes": deletion.owner_storage_bytes(session, user.id),
            "analyses_today": usage(session, subject, "analysis", "day"),
            "job_runs_today": usage(session, subject, "job_run", "day"),
        },
        "uploads": [upload_to_dict(u) for u in list_uploads(session, user.id)],
    }


class DeleteAccountRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confirm_login: str = Field(min_length=1, max_length=100)


@router.post("/account/delete", dependencies=[PublicOnly])
def delete_account(
    body: DeleteAccountRequest, session: SessionDep, settings: SettingsDep, user: UserDep
) -> Response:
    if body.confirm_login != user.login:
        raise HTTPException(
            status_code=422,
            detail={
                "type": "validation_error",
                "message": "Type the GitHub login exactly to confirm.",
            },
        )
    entry = deletion.request_account_deletion(session, settings, user)
    purge = aware(entry.purge_after)
    assert purge is not None
    response = JSONResponse(
        {"status": "pending_deletion", "permanent_deletion_at": purge.isoformat(timespec="seconds")}
    )
    response.delete_cookie(SESSION_COOKIE, path="/", secure=True, httponly=True, samesite="lax")
    return response


@router.post("/account/cancel-deletion", dependencies=[PublicOnly])
def cancel_deletion(session: SessionDep, settings: SettingsDep, user: UserDep) -> dict[str, Any]:
    if not deletion.cancel_account_deletion(session, settings, user):
        raise HTTPException(
            status_code=409,
            detail={"type": "not_pending", "message": "No account deletion is pending."},
        )
    return {"user": _user_dict(settings, user)}


# ------------------------------------------------------------------ uploads


@router.get("/uploads")
def uploads(
    session: SessionDep, settings: SettingsDep, principal: SignedInDep
) -> list[dict[str, Any]]:
    found = list_uploads(session, principal.owner_id)
    if settings.is_public:
        return [upload_to_dict(u) for u in found]
    # Local lab: files the lab imported say where their games came from.
    return [upload_to_dict(u, upload_source(settings, u)) for u in found]


@router.post("/uploads", status_code=201)
async def upload(
    request: Request,
    session: SessionDep,
    settings: SettingsDep,
    principal: SignedInDep,
    filename: Annotated[str, Query(min_length=1, max_length=255)],
) -> dict[str, Any]:
    """Store a .pgn or .pgn.zst file sent as the raw request body."""
    owner = principal.owner_id
    assert owner is not None
    quota_left = None
    max_bytes = settings.user_upload_bytes
    if settings.is_public:
        quota_left = max(
            0, settings.user_storage_bytes - deletion.owner_storage_bytes(session, owner)
        )
    record = await store_upload(
        session,
        settings,
        owner_id=owner,
        filename=filename,
        chunks=request.stream(),
        max_bytes=max_bytes,
        quota_left=quota_left,
    )
    return upload_to_dict(record)


@router.post("/uploads/{upload_id}/remove")
def remove_upload(
    upload_id: str, session: SessionDep, settings: SettingsDep, principal: SignedInDep
) -> dict[str, Any]:
    record = session.get(UploadRecord, upload_id)
    owners = None if principal.is_local else [principal.owner_id]
    if (
        record is None
        or record.status != "available"
        or (owners is not None and record.owner_id not in owners)
    ):
        raise not_found("Upload not found.")
    if settings.is_public:
        record.status = "removed"
        deletion.schedule(session, settings, "upload", record.id, record.owner_id)
        return {"removed": upload_id, "permanent_deletion_in_days": settings.deletion_grace_days}
    # Local mode never deletes: the file moves to the trash folder like datasets do.
    source = upload_path(settings, record)
    trash = source.parents[2] / "trash"
    trash.mkdir(exist_ok=True)
    target = trash / f"{record.id}-{now().strftime('%Y%m%dT%H%M%SZ')}{''.join(source.suffixes)}"
    if source.exists():
        source.rename(target)
    record.status = "removed"
    return {"removed": upload_id, "moved_to": str(target)}

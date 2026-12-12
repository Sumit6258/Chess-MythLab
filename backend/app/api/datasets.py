# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Position Foundry routes: create, list, inspect, browse, export and remove datasets.

Local mode: every dataset is visible and changeable, as before.
Public mode: visitors see curated datasets and, when signed in, their own.
Another account's dataset answers 404, exactly like a missing one. Creating
datasets needs a GitHub sign-in and is bounded by per-account limits.
"""

from __future__ import annotations

import json
from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from app.deps import SessionDep, SettingsDep
from app.redaction import dataset_for_public, strip_paths
from app.security import PrincipalDep, SignedInDep
from mythlab.access import Principal, can_modify, can_view, visible_owners
from mythlab.access.quotas import consume, job_run_limits
from mythlab.config import Settings
from mythlab.database.models import DatasetRecord
from mythlab.position_foundry.params import FilterSpec, GenerationParams
from mythlab.position_foundry.reader import (
    MAX_EXPORT_ROWS,
    MAX_PAGE,
    dataset_stats,
    export_lines,
    get_position,
    query_positions,
)
from mythlab.position_foundry.service import (
    DatasetError,
    OwnerLimits,
    availability,
    create_dataset,
    dataset_dir_or_raise,
    dataset_to_dict,
    list_datasets,
    remove_dataset,
)

router = APIRouter(prefix="/datasets", tags=["datasets"])


class FilterQuery(FilterSpec):
    """Filters read from the query string.

    ``FilterSpec`` forbids unknown fields (a stored filter must never silently
    drop a misspelt key). In a query string the same model shares the URL with
    pagination and format parameters, so those are ignored here instead.
    """

    model_config = ConfigDict(extra="ignore")


Filters = Annotated[FilterQuery, Query()]
_FILTER_KEYS = frozenset(FilterSpec.model_fields)


def _reject_unknown_keys(request: Request, allowed: set[str]) -> None:
    """A misspelt filter must fail loudly, never silently widen the selection."""
    unknown = set(request.query_params) - _FILTER_KEYS - allowed
    if unknown:
        raise HTTPException(
            status_code=422,
            detail={
                "type": "validation_error",
                "message": f"Unknown query parameter(s): {', '.join(sorted(unknown))}.",
            },
        )


class CreateDatasetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=200)
    params: GenerationParams


class RemoveDatasetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confirm_name: str = Field(min_length=1, max_length=200)


def _require(
    session: SessionDep, dataset_id: str, principal: Principal | None = None
) -> DatasetRecord:
    dataset = session.get(DatasetRecord, dataset_id)
    if dataset is None or (principal is not None and not can_view(principal, dataset.owner_id)):
        raise HTTPException(
            status_code=404, detail={"type": "not_found", "message": "Dataset not found."}
        )
    return dataset


def _require_modifiable(
    session: SessionDep, dataset_id: str, principal: Principal
) -> DatasetRecord:
    dataset = _require(session, dataset_id, principal)
    if not can_modify(principal, dataset.owner_id):
        raise HTTPException(
            status_code=403,
            detail={"type": "read_only", "message": "Curated datasets cannot be changed."},
        )
    return dataset


def _out(settings: Settings, body: dict[str, Any]) -> dict[str, Any]:
    return dataset_for_public(body) if settings.is_public else body


@router.get("")
def datasets(
    session: SessionDep, settings: SettingsDep, principal: PrincipalDep
) -> list[dict[str, Any]]:
    found = list_datasets(session, owners=visible_owners(principal))
    return [_out(settings, dataset_to_dict(d, availability(settings, d))) for d in found]


@router.post("", status_code=201)
def create(
    body: CreateDatasetRequest, session: SessionDep, settings: SettingsDep, principal: SignedInDep
) -> dict[str, Any]:
    owner = principal.owner_id
    assert owner is not None
    public = settings.is_public
    consume(session, principal.quota_subject, job_run_limits(settings, principal))
    dataset, job_id = create_dataset(
        session,
        settings,
        body.name,
        body.params,
        owner_id=owner,
        visible_owners=visible_owners(principal),
        limits=OwnerLimits.from_settings(settings) if public else None,
        allow_paths=not public,
    )
    out = dataset_to_dict(dataset, availability(settings, dataset))
    return {"dataset": _out(settings, out), "job_id": job_id}


@router.get("/{dataset_id}")
def detail(
    dataset_id: str, session: SessionDep, settings: SettingsDep, principal: PrincipalDep
) -> dict[str, Any]:
    dataset = _require(session, dataset_id, principal)
    avail = availability(settings, dataset)
    body = dataset_to_dict(dataset, avail)
    body["manifest"] = None
    if avail.available and avail.path is not None and (avail.path / "manifest.json").is_file():
        manifest = json.loads((avail.path / "manifest.json").read_text(encoding="utf-8"))
        body["manifest"] = strip_paths(manifest) if settings.is_public else manifest
    return _out(settings, body)


@router.get("/{dataset_id}/stats")
async def stats(
    dataset_id: str, session: SessionDep, settings: SettingsDep, principal: PrincipalDep
) -> dict[str, Any]:
    folder = dataset_dir_or_raise(settings, _require(session, dataset_id, principal))
    return await run_in_threadpool(dataset_stats, folder)


@router.get("/{dataset_id}/positions")
async def positions(
    request: Request,
    dataset_id: str,
    *,
    filters: Filters,
    session: SessionDep,
    settings: SettingsDep,
    principal: PrincipalDep,
    after: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE)] = 50,
) -> dict[str, Any]:
    _reject_unknown_keys(request, {"after", "limit"})
    folder = dataset_dir_or_raise(settings, _require(session, dataset_id, principal))
    page = await run_in_threadpool(
        query_positions, folder, filters.to_filter(), after=after, limit=limit
    )
    return {"rows": page.rows, "next_after": page.next_after, "matching": page.matching}


@router.get("/{dataset_id}/positions/{position_id}")
async def position(
    dataset_id: str,
    position_id: str,
    session: SessionDep,
    settings: SettingsDep,
    principal: PrincipalDep,
) -> dict[str, Any]:
    folder = dataset_dir_or_raise(settings, _require(session, dataset_id, principal))
    found = await run_in_threadpool(get_position, folder, position_id)
    if found is None:
        raise HTTPException(
            status_code=404, detail={"type": "not_found", "message": "Position not found."}
        )
    return found


@router.get("/{dataset_id}/export")
def export(
    request: Request,
    dataset_id: str,
    *,
    filters: Filters,
    session: SessionDep,
    settings: SettingsDep,
    principal: PrincipalDep,
    fmt: Annotated[Literal["fen", "csv"], Query(alias="format")] = "fen",
    limit: Annotated[int, Query(ge=1, le=MAX_EXPORT_ROWS)] = 100_000,
) -> StreamingResponse:
    """Stream a filtered subset as a FEN list or CSV, batch by batch."""
    _reject_unknown_keys(request, {"format", "limit"})
    folder = dataset_dir_or_raise(settings, _require(session, dataset_id, principal))
    media = "text/csv" if fmt == "csv" else "text/plain"
    return StreamingResponse(
        export_lines(folder, filters.to_filter(), fmt, limit),
        media_type=f"{media}; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{dataset_id}-positions.{fmt}"'},
    )


@router.post("/{dataset_id}/remove")
def remove(
    dataset_id: str,
    body: RemoveDatasetRequest,
    session: SessionDep,
    settings: SettingsDep,
    principal: PrincipalDep,
) -> dict[str, Any]:
    """Move a dataset to the trash folder. The exact name must be typed to confirm.

    Public mode: the dataset disappears at once and is deleted permanently
    after the grace period.
    """
    dataset = _require_modifiable(session, dataset_id, principal)
    if body.confirm_name != dataset.name:
        raise DatasetError("The confirmation does not match the dataset name.")
    target = remove_dataset(session, settings, dataset_id)
    if settings.is_public:
        return {
            "removed": dataset_id,
            "permanent_deletion_in_days": settings.deletion_grace_days,
        }
    return {"removed": dataset_id, "moved_to": str(target)}

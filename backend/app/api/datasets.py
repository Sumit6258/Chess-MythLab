# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Position Foundry routes: create, list, inspect, browse, export and remove datasets."""

from __future__ import annotations

import json
from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from app.deps import SessionDep, SettingsDep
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
    name: str = Field(min_length=1, max_length=200)
    params: GenerationParams


class RemoveDatasetRequest(BaseModel):
    confirm_name: str = Field(min_length=1, max_length=200)


def _require(session: SessionDep, dataset_id: str) -> DatasetRecord:
    dataset = session.get(DatasetRecord, dataset_id)
    if dataset is None:
        raise HTTPException(
            status_code=404, detail={"type": "not_found", "message": "Dataset not found."}
        )
    return dataset


@router.get("")
def datasets(session: SessionDep, settings: SettingsDep) -> list[dict[str, Any]]:
    return [dataset_to_dict(d, availability(settings, d)) for d in list_datasets(session)]


@router.post("", status_code=201)
def create(
    body: CreateDatasetRequest, session: SessionDep, settings: SettingsDep
) -> dict[str, Any]:
    dataset, job_id = create_dataset(session, settings, body.name, body.params)
    return {"dataset": dataset_to_dict(dataset, availability(settings, dataset)), "job_id": job_id}


@router.get("/{dataset_id}")
def detail(dataset_id: str, session: SessionDep, settings: SettingsDep) -> dict[str, Any]:
    dataset = _require(session, dataset_id)
    avail = availability(settings, dataset)
    body = dataset_to_dict(dataset, avail)
    body["manifest"] = None
    if avail.available and avail.path is not None and (avail.path / "manifest.json").is_file():
        body["manifest"] = json.loads((avail.path / "manifest.json").read_text(encoding="utf-8"))
    return body


@router.get("/{dataset_id}/stats")
async def stats(dataset_id: str, session: SessionDep, settings: SettingsDep) -> dict[str, Any]:
    folder = dataset_dir_or_raise(settings, _require(session, dataset_id))
    return await run_in_threadpool(dataset_stats, folder)


@router.get("/{dataset_id}/positions")
async def positions(
    request: Request,
    dataset_id: str,
    *,
    filters: Filters,
    session: SessionDep,
    settings: SettingsDep,
    after: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE)] = 50,
) -> dict[str, Any]:
    _reject_unknown_keys(request, {"after", "limit"})
    folder = dataset_dir_or_raise(settings, _require(session, dataset_id))
    page = await run_in_threadpool(
        query_positions, folder, filters.to_filter(), after=after, limit=limit
    )
    return {"rows": page.rows, "next_after": page.next_after, "matching": page.matching}


@router.get("/{dataset_id}/positions/{position_id}")
async def position(
    dataset_id: str, position_id: str, session: SessionDep, settings: SettingsDep
) -> dict[str, Any]:
    folder = dataset_dir_or_raise(settings, _require(session, dataset_id))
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
    fmt: Annotated[Literal["fen", "csv"], Query(alias="format")] = "fen",
    limit: Annotated[int, Query(ge=1, le=MAX_EXPORT_ROWS)] = 100_000,
) -> StreamingResponse:
    """Stream a filtered subset as a FEN list or CSV, batch by batch."""
    _reject_unknown_keys(request, {"format", "limit"})
    folder = dataset_dir_or_raise(settings, _require(session, dataset_id))
    media = "text/csv" if fmt == "csv" else "text/plain"
    return StreamingResponse(
        export_lines(folder, filters.to_filter(), fmt, limit),
        media_type=f"{media}; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{dataset_id}-positions.{fmt}"'},
    )


@router.post("/{dataset_id}/remove")
def remove(
    dataset_id: str, body: RemoveDatasetRequest, session: SessionDep, settings: SettingsDep
) -> dict[str, Any]:
    """Move a dataset to the trash folder. The exact name must be typed to confirm."""
    dataset = _require(session, dataset_id)
    if body.confirm_name != dataset.name:
        raise DatasetError("The confirmation does not match the dataset name.")
    target = remove_dataset(session, settings, dataset_id)
    return {"removed": dataset_id, "moved_to": str(target)}

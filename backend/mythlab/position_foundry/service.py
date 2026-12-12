# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Dataset lifecycle: creation, availability, listing and removal.

Creating a dataset never generates positions inside the request. It validates
parameters, reserves a dataset folder on the external drive and queues a job,
so the API stays responsive however large the input is.

Nothing here deletes data. "Removing" a dataset is an explicit user action
that moves its folder into ``trash/`` on the same drive; emptying the trash is
left to the user.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import TypeAdapter
from sqlalchemy import select
from sqlalchemy.orm import Session

from mythlab.config import Settings
from mythlab.database.models import DatasetRecord, JobRecord
from mythlab.database.registry import record_data_dir
from mythlab.jobs.queue import ACTIVE, enqueue, new_id, now
from mythlab.position_foundry.params import (
    AnyParams,
    FenListParams,
    GenerationParams,
    PgnParams,
    RandomParams,
    TransformParams,
)
from mythlab.position_foundry.sources import SourceError, check_source_path, count_fen_lines
from mythlab.storage.atomic import write_text_atomic
from mythlab.storage.datadir import DataDirError, require_ready
from mythlab.storage.guard import ensure_path_headroom

JOB_TYPE = "foundry.generate"
FEN_INPUT_NAME = "input.fen"
# Planning figure for one stored position, used only for the free-space check
# before a job starts (measured: about 75 bytes; the margin is deliberate).
BYTES_PER_POSITION = 400
_ADAPTER: TypeAdapter[AnyParams] = TypeAdapter(GenerationParams)


class DatasetError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class Availability:
    available: bool
    reason: str | None
    path: Path | None


def parse_params(raw: dict[str, Any]) -> AnyParams:
    return _ADAPTER.validate_python(raw)


def stored_params(dataset: DatasetRecord) -> AnyParams:
    raw = json.loads(dataset.params_json)
    if raw.get("kind") == "fen_list":
        raw["text"] = "-"  # the real text is input.fen inside the dataset folder
    return parse_params(raw)


def _estimated_rows(session: Session, params: AnyParams) -> int:
    match params:
        case RandomParams():
            return params.games * params.max_per_game
        case PgnParams():
            return (params.max_games or 250_000) * params.max_per_game
        case FenListParams():
            return count_fen_lines(params.text)
        case TransformParams():
            source = session.get(DatasetRecord, params.source_dataset_id)
            return source.row_count if source else 0


def _validate(session: Session, settings: Settings, params: AnyParams) -> AnyParams:
    if isinstance(params, PgnParams):
        source = Path(params.path).expanduser()
        try:
            check_source_path(source)
        except SourceError as exc:
            raise DatasetError(str(exc)) from None
        return params.model_copy(update={"path": str(source.resolve())})
    if isinstance(params, TransformParams):
        parent = session.get(DatasetRecord, params.source_dataset_id)
        if parent is None:
            raise DatasetError(f"Source dataset {params.source_dataset_id} does not exist.")
        if parent.status != "available":
            raise DatasetError(
                f"Source dataset {parent.id} is {parent.status}; it must be available."
            )
        found = availability(settings, parent)
        if not found.available:
            raise DatasetError(found.reason or "The source dataset is not available.")
    return params


def create_dataset(
    session: Session, settings: Settings, name: str, params: AnyParams
) -> tuple[DatasetRecord, str]:
    """Validate, reserve the folder and queue generation. Returns (dataset, job_id)."""
    status = require_ready(settings)
    assert status.path is not None and status.marker is not None
    if not name.strip():
        raise DatasetError("A dataset needs a name.")
    params = _validate(session, settings, params)
    ensure_path_headroom(status.path, _estimated_rows(session, params) * BYTES_PER_POSITION)
    record_data_dir(session, status.marker, status.path)

    dataset_id = new_id("ds")
    relpath = f"datasets/{dataset_id}"
    folder = status.path / relpath
    folder.mkdir(parents=True, exist_ok=False)
    if isinstance(params, FenListParams):
        write_text_atomic(folder / FEN_INPUT_NAME, params.text)

    job = enqueue(session, JOB_TYPE, {"dataset_id": dataset_id})
    dataset = DatasetRecord(
        id=dataset_id,
        name=name.strip()[:200],
        kind=params.kind,
        status="building",
        data_dir_id=status.marker.datadir_id,
        relpath=relpath,
        params_json=params.model_dump_json(),
        seed=params.seed,
        parent_dataset_id=params.source_dataset_id if isinstance(params, TransformParams) else None,
        row_count=0,
        size_bytes=0,
        job_id=job.id,
        created_at=now(),
        updated_at=now(),
    )
    session.add(dataset)
    session.flush()
    return dataset, job.id


def availability(settings: Settings, dataset: DatasetRecord) -> Availability:
    """A dataset is readable only on the data directory it was created on."""
    if dataset.status == "removed":
        return Availability(False, "This dataset was removed (moved to the trash folder).", None)
    try:
        status = require_ready(settings)
    except DataDirError as exc:
        return Availability(False, str(exc), None)
    assert status.path is not None and status.marker is not None
    if status.marker.datadir_id != dataset.data_dir_id:
        return Availability(
            False,
            "This dataset belongs to a different data directory, which is not connected.",
            None,
        )
    folder = status.path / dataset.relpath
    if not folder.is_dir():
        return Availability(False, f"The dataset folder {folder} is missing.", None)
    return Availability(True, None, folder)


def dataset_dir_or_raise(settings: Settings, dataset: DatasetRecord) -> Path:
    found = availability(settings, dataset)
    if not found.available or found.path is None:
        raise DatasetError(found.reason or "The dataset is not available.")
    return found.path


def list_datasets(session: Session, *, include_removed: bool = False) -> list[DatasetRecord]:
    stmt = select(DatasetRecord).order_by(DatasetRecord.created_at.desc())
    if not include_removed:
        stmt = stmt.where(DatasetRecord.status != "removed")
    return list(session.scalars(stmt))


def folder_size(folder: Path) -> int:
    return sum(p.stat().st_size for p in folder.iterdir() if p.is_file())


def remove_dataset(session: Session, settings: Settings, dataset_id: str) -> Path:
    """Move a dataset folder to ``trash/`` on the same drive and mark it removed."""
    dataset = session.get(DatasetRecord, dataset_id)
    if dataset is None:
        raise DatasetError(f"Dataset {dataset_id} does not exist.")
    if dataset.job_id:
        job = session.get(JobRecord, dataset.job_id)
        if job is not None and job.status in ACTIVE:
            raise DatasetError("The dataset's job is still queued or running; cancel it first.")
    folder = dataset_dir_or_raise(settings, dataset)
    status = require_ready(settings)
    assert status.path is not None
    trash = status.path / "trash"
    trash.mkdir(exist_ok=True)
    target = trash / f"{dataset.id}-{now().strftime('%Y%m%dT%H%M%SZ')}"
    folder.rename(target)  # same filesystem, so this is an atomic move, not a copy
    dataset.status = "removed"
    dataset.updated_at = now()
    return target


def dataset_to_dict(dataset: DatasetRecord, avail: Availability) -> dict[str, Any]:
    return {
        "id": dataset.id,
        "name": dataset.name,
        "kind": dataset.kind,
        "status": dataset.status,
        "available": avail.available,
        "unavailable_reason": avail.reason,
        "row_count": dataset.row_count,
        "size_bytes": dataset.size_bytes,
        "seed": dataset.seed,
        "params": json.loads(dataset.params_json),
        "parent_dataset_id": dataset.parent_dataset_id,
        "job_id": dataset.job_id,
        "created_at": dataset.created_at.isoformat(timespec="seconds"),
        "updated_at": dataset.updated_at.isoformat(timespec="seconds"),
    }

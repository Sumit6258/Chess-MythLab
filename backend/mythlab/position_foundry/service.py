# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Dataset lifecycle: creation, availability, listing and removal.

Creating a dataset never generates positions inside the request. It validates
parameters, reserves a dataset folder on the external drive and queues a job,
so the API stays responsive however large the input is.

Nothing here deletes data. "Removing" a dataset is an explicit user action
that moves its folder into ``trash/`` on the same drive; emptying the trash is
left to the user. In public mode the removal is also recorded in the deletion
ledger, and the folder is deleted permanently after the grace period (see
mythlab/access/deletion.py); local mode never deletes.

Ownership and limits. Every dataset has an ``owner_id``. Local mode uses the
local owner and no limits. Public mode passes the signed-in user's ID and an
``OwnerLimits`` value, which bounds how many datasets, positions and bytes
one person can create, so no single account can fill the server.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from mythlab.access.principal import LOCAL_OWNER
from mythlab.access.quotas import QuotaExceededError
from mythlab.config import Settings
from mythlab.database.models import DatasetRecord, JobRecord, UploadRecord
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
from mythlab.position_foundry.uploads import UploadError, upload_path, upload_source
from mythlab.storage.atomic import write_json_atomic, write_text_atomic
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


class DatasetProvenance(BaseModel):
    """Where a dataset's input came from. Mandatory for curated public datasets.

    Stored in the database and as ``provenance.json`` in the dataset folder, so
    the record travels with the data. The PGN file's SHA-256 and the exact
    generation parameters are recorded separately in ``manifest.json``.
    """

    model_config = ConfigDict(extra="forbid")

    source_name: str = Field(min_length=1, max_length=200)
    source_url: str | None = Field(default=None, max_length=500)
    licence: str = Field(min_length=1, max_length=100)
    source_date: str | None = Field(default=None, max_length=40)
    retrieved_at: str | None = Field(default=None, max_length=40)
    processing: str | None = Field(default=None, max_length=2000)
    notes: str | None = Field(default=None, max_length=2000)


@dataclass(frozen=True, slots=True)
class OwnerLimits:
    """Per-account limits applied in public mode."""

    max_datasets: int
    max_positions: int
    storage_bytes: int
    active_jobs: int  # running plus queued

    @classmethod
    def from_settings(cls, settings: Settings) -> OwnerLimits:
        return cls(
            max_datasets=settings.user_max_datasets,
            max_positions=settings.user_max_dataset_positions,
            storage_bytes=settings.user_storage_bytes,
            active_jobs=settings.user_queued_jobs + 1,
        )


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


def _validate(
    session: Session,
    settings: Settings,
    params: AnyParams,
    *,
    owner_id: str,
    visible: list[str] | None,
    allow_paths: bool,
) -> AnyParams:
    if isinstance(params, PgnParams):
        if params.upload_id is not None:
            if params.path is not None:
                raise DatasetError("Give either a file path or an uploaded file, not both.")
            return _resolve_upload(session, settings, params, owner_id)
        if not allow_paths:
            raise DatasetError(
                "Server file paths are not available here. Upload a .pgn or .pgn.zst file instead."
            )
        assert params.path is not None
        source = Path(params.path).expanduser()
        try:
            check_source_path(source)
        except SourceError as exc:
            raise DatasetError(str(exc)) from None
        return params.model_copy(update={"path": str(source.resolve())})
    if isinstance(params, TransformParams):
        parent = session.get(DatasetRecord, params.source_dataset_id)
        if parent is None or (visible is not None and parent.owner_id not in visible):
            raise DatasetError(f"Source dataset {params.source_dataset_id} does not exist.")
        if parent.status != "available":
            raise DatasetError(
                f"Source dataset {parent.id} is {parent.status}; it must be available."
            )
        found = availability(settings, parent)
        if not found.available:
            raise DatasetError(found.reason or "The source dataset is not available.")
    return params


def _resolve_upload(
    session: Session, settings: Settings, params: PgnParams, owner_id: str
) -> PgnParams:
    upload = session.get(UploadRecord, params.upload_id)
    if upload is None or upload.owner_id != owner_id or upload.status != "available":
        raise DatasetError(f"Uploaded file {params.upload_id} does not exist.")
    try:
        path = upload_path(settings, upload)
    except UploadError as exc:
        raise DatasetError(str(exc)) from None
    if not path.is_file():
        raise DatasetError("The uploaded file is missing on the server.")
    return params.model_copy(update={"path": str(path.resolve())})


def _upload_provenance(
    session: Session, settings: Settings, params: AnyParams
) -> DatasetProvenance | None:
    """Provenance a dataset must carry because of where its uploaded file came from.

    A file the lab imported (from Chess.com, for example) records its source
    beside it. That source always wins over anything given by hand, so its
    redistribution status cannot be lost on the way to a dataset.
    """
    if not isinstance(params, PgnParams) or params.upload_id is None:
        return None
    upload = session.get(UploadRecord, params.upload_id)
    if upload is None:
        return None
    source = upload_source(settings, upload)
    if source is None or source.get("kind") != "chesscom":
        return None
    from mythlab.sources.provenance import provenance_from_source  # noqa: PLC0415

    return DatasetProvenance(**provenance_from_source(source))


def _enforce_limits(session: Session, params: AnyParams, owner_id: str, limits: OwnerLimits) -> int:
    """Check one account's limits before anything is created. Returns the row bound."""
    active = session.scalar(
        select(func.count())
        .select_from(DatasetRecord)
        .where(DatasetRecord.owner_id == owner_id, DatasetRecord.status != "removed")
    )
    if int(active or 0) >= limits.max_datasets:
        raise DatasetError(
            f"The limit is {limits.max_datasets} datasets per account. Remove one to make room."
        )
    jobs = session.scalar(
        select(func.count())
        .select_from(JobRecord)
        .where(JobRecord.owner_id == owner_id, JobRecord.status.in_(ACTIVE))
    )
    if int(jobs or 0) >= limits.active_jobs:
        raise QuotaExceededError(
            f"At most {limits.active_jobs} jobs per account can be queued or running.", 60
        )
    if isinstance(params, PgnParams) and params.max_games is None:
        raise DatasetError("Set 'max games' so the size of the dataset is known in advance.")
    rows = _estimated_rows(session, params)
    if rows > limits.max_positions:
        raise DatasetError(
            f"This would create up to {rows:,} positions; the limit is "
            f"{limits.max_positions:,} per dataset. Reduce the number of games or positions per game."
        )
    from mythlab.access.deletion import owner_storage_bytes  # noqa: PLC0415 - avoids an import cycle

    used = owner_storage_bytes(session, owner_id)
    if used + rows * BYTES_PER_POSITION > limits.storage_bytes:
        left = max(0, limits.storage_bytes - used) // (1024 * 1024)
        raise DatasetError(
            f"Not enough storage quota: about {left} MB left of {limits.storage_bytes // (1024 * 1024)} MB."
        )
    return rows


def create_dataset(
    session: Session,
    settings: Settings,
    name: str,
    params: AnyParams,
    *,
    owner_id: str = LOCAL_OWNER,
    visible_owners: list[str] | None = None,
    limits: OwnerLimits | None = None,
    allow_paths: bool = True,
    provenance: DatasetProvenance | None = None,
) -> tuple[DatasetRecord, str]:
    """Validate, reserve the folder and queue generation. Returns (dataset, job_id)."""
    status = require_ready(settings)
    assert status.path is not None and status.marker is not None
    if not name.strip():
        raise DatasetError("A dataset needs a name.")
    params = _validate(
        session,
        settings,
        params,
        owner_id=owner_id,
        visible=visible_owners,
        allow_paths=allow_paths,
    )
    if limits is not None:
        _enforce_limits(session, params, owner_id, limits)
    inherited = _upload_provenance(session, settings, params)
    if inherited is not None:
        provenance = inherited
    ensure_path_headroom(status.path, _estimated_rows(session, params) * BYTES_PER_POSITION)
    record_data_dir(session, status.marker, status.path)

    dataset_id = new_id("ds")
    relpath = f"datasets/{dataset_id}"
    folder = status.path / relpath
    folder.mkdir(parents=True, exist_ok=False)
    if isinstance(params, FenListParams):
        write_text_atomic(folder / FEN_INPUT_NAME, params.text)
    if provenance is not None:
        write_json_atomic(folder / "provenance.json", provenance.model_dump(mode="json"))

    job = enqueue(session, JOB_TYPE, {"dataset_id": dataset_id}, owner_id=owner_id)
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
        owner_id=owner_id,
        provenance_json=provenance.model_dump_json() if provenance is not None else None,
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


def list_datasets(
    session: Session, *, include_removed: bool = False, owners: list[str] | None = None
) -> list[DatasetRecord]:
    """All datasets, or only those of ``owners`` when given."""
    stmt = select(DatasetRecord).order_by(DatasetRecord.created_at.desc())
    if not include_removed:
        stmt = stmt.where(DatasetRecord.status != "removed")
    if owners is not None:
        stmt = stmt.where(DatasetRecord.owner_id.in_(owners))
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
    from mythlab.compiler.service import locked_experiments_using  # noqa: PLC0415 - import cycle

    if users := locked_experiments_using(session, dataset.id):
        raise DatasetError(
            f"Locked experiment(s) {', '.join(users)} use this dataset and need it to be verified. "
            "Locked experiments are a permanent record, so the dataset stays."
        )
    folder = dataset_dir_or_raise(settings, dataset)
    status = require_ready(settings)
    assert status.path is not None
    trash = status.path / "trash"
    trash.mkdir(exist_ok=True)
    target = trash / f"{dataset.id}-{now().strftime('%Y%m%dT%H%M%SZ')}"
    folder.rename(target)  # same filesystem, so this is an atomic move, not a copy
    dataset.status = "removed"
    dataset.updated_at = now()
    if settings.is_public:
        from mythlab.access.deletion import schedule  # noqa: PLC0415 - avoids an import cycle

        schedule(session, settings, "dataset", dataset.id, dataset.owner_id)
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
        # "local", "public" (curated) or "user"; account IDs are never shown.
        "owner": dataset.owner_id if dataset.owner_id in {LOCAL_OWNER, "public"} else "user",
        "provenance": json.loads(dataset.provenance_json) if dataset.provenance_json else None,
    }

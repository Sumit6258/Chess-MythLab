# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""ORM models.

Tables: the data-directory registry (migration 0001), datasets and jobs
(migration 0002). Later phases add engines, experiments, runs, trials and
models, each through a new Alembic migration (see
docs/architecture/DATA_MODEL.md).
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from mythlab.database.base import Base


class DataDirRecord(Base):
    """A data directory that has been initialised on some drive.

    The primary key is the ID stored in the marker file, not the path. Paths
    change (a drive renamed in Finder, a different mount point); the marker ID
    does not. ``path_last_seen`` is only informational.
    """

    __tablename__ = "data_dirs"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    path_last_seen: Mapped[str] = mapped_column(String(1024))
    layout_version: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class DatasetRecord(Base):
    """A position dataset stored under the external data directory.

    Part files and their hashes are listed in the dataset's ``manifest.json``.
    The database keeps what is needed to list and locate datasets even while
    the drive is disconnected. Availability is computed, never stored.
    """

    __tablename__ = "datasets"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(20))  # pgn | random | fen_list | transform
    status: Mapped[str] = mapped_column(
        String(20), index=True
    )  # building available interrupted cancelled failed removed
    data_dir_id: Mapped[str] = mapped_column(String(40), ForeignKey("data_dirs.id"))
    relpath: Mapped[str] = mapped_column(String(300))
    params_json: Mapped[str] = mapped_column(Text)
    seed: Mapped[int] = mapped_column(Integer)
    parent_dataset_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    row_count: Mapped[int] = mapped_column(Integer, default=0)
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    job_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class JobRecord(Base):
    """A unit of background work, executed by the single worker process.

    The table is the queue. The worker claims queued rows, reports progress and
    ``heartbeat_at``, checks ``cancel_requested`` between units of work, and
    stores in ``checkpoint_json`` whatever a resumed run needs to continue
    without repeating or skipping work.
    """

    __tablename__ = "jobs"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    type: Mapped[str] = mapped_column(String(40))
    payload_json: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), index=True)
    progress_done: Mapped[int] = mapped_column(Integer, default=0)
    progress_total: Mapped[int | None] = mapped_column(Integer, nullable=True)
    progress_unit: Mapped[str | None] = mapped_column(String(20), nullable=True)
    progress_note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False)
    attempt: Mapped[int] = mapped_column(Integer, default=0)
    checkpoint_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    result_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    status_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    peak_rss_mb: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""ORM models.

Phase 1 needs one table: the registry of data directories. Later phases add
datasets, engines, experiments, runs, trials, jobs and models, each through a
new Alembic migration (see docs/architecture/DATA_MODEL.md).
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Integer, String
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

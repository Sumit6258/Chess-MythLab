# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Persistence helpers for the data-directory registry."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.orm import Session

from mythlab.database.models import DataDirRecord
from mythlab.storage.datadir import DataDirMarker


def record_data_dir(session: Session, marker: DataDirMarker, path: Path) -> DataDirRecord:
    """Insert or refresh the registry row for an initialised data directory."""
    now = datetime.now(UTC)
    record = session.get(DataDirRecord, marker.datadir_id)
    if record is None:
        record = DataDirRecord(
            id=marker.datadir_id,
            path_last_seen=str(path),
            layout_version=marker.layout_version,
            created_at=datetime.fromisoformat(marker.created_at),
            last_seen_at=now,
        )
        session.add(record)
    else:
        record.path_last_seen = str(path)
        record.last_seen_at = now
    return record

# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Metadata database (SQLite on internal storage)."""

from mythlab.database.base import (
    Base,
    make_engine,
    make_session_factory,
    session_scope,
    upgrade_database,
)
from mythlab.database.models import DataDirRecord
from mythlab.database.registry import record_data_dir

__all__ = [
    "Base",
    "DataDirRecord",
    "make_engine",
    "make_session_factory",
    "record_data_dir",
    "session_scope",
    "upgrade_database",
]

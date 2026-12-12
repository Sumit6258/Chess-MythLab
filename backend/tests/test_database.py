# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Migrations, SQLite pragmas and the data-directory registry."""

from __future__ import annotations

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import inspect, text

from mythlab.config import Settings
from mythlab.database import (
    Base,
    DataDirRecord,
    make_engine,
    make_session_factory,
    record_data_dir,
    session_scope,
    upgrade_database,
)
from mythlab.storage import DataDirMarker


def test_upgrade_creates_schema_and_is_repeatable(settings: Settings) -> None:
    upgrade_database(settings)
    upgrade_database(settings)  # second run is a no-op
    engine = make_engine(settings)
    tables = set(inspect(engine).get_table_names())
    assert {"data_dirs", "alembic_version"} <= tables


def test_models_match_migrations(settings: Settings) -> None:
    """Fails if someone edits a model without writing a migration."""
    upgrade_database(settings)
    with make_engine(settings).connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    assert diff == []


def test_pragmas(settings: Settings) -> None:
    upgrade_database(settings)
    with make_engine(settings).connect() as conn:
        assert conn.execute(text("PRAGMA journal_mode")).scalar() == "wal"
        assert conn.execute(text("PRAGMA foreign_keys")).scalar() == 1


def test_registry_insert_then_refresh(settings: Settings) -> None:
    upgrade_database(settings)
    factory = make_session_factory(make_engine(settings))
    marker = DataDirMarker("dd_abc", "2026-12-12T00:00:00+00:00", 1)
    assert settings.data_dir is not None
    with session_scope(factory) as session:
        record_data_dir(session, marker, settings.data_dir)
    with session_scope(factory) as session:
        record_data_dir(session, marker, settings.data_dir / "renamed")
    with session_scope(factory) as session:
        rows = session.query(DataDirRecord).all()
        assert len(rows) == 1
        assert rows[0].path_last_seen.endswith("renamed")

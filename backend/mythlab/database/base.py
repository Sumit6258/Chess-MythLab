# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""SQLite engine, sessions and migrations.

SQLite settings applied on every connection:

* ``journal_mode=WAL``: readers do not block the writer and vice versa, which
  matters once the API reads while the worker writes (Phase 2 onwards).
* ``foreign_keys=ON``: SQLite ignores foreign keys unless asked, per connection.
* ``busy_timeout``: wait briefly for a lock instead of failing immediately.
* ``synchronous=NORMAL``: safe with WAL (a power cut can lose the last
  transactions, never corrupt the file) and much faster than FULL.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from mythlab.config import BACKEND_DIR, Settings
from mythlab.storage.guard import ensure_internal_headroom

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows has no fcntl
    fcntl = None  # type: ignore[assignment]

MIGRATIONS_DIR = BACKEND_DIR / "migrations"
# Creating or migrating the database writes to internal storage; ask for a
# small, explicit amount of headroom first.
_DB_SETUP_BYTES = 50 * 1024 * 1024


class Base(DeclarativeBase):
    pass


def _apply_pragmas(dbapi_connection: Any, _record: Any) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA busy_timeout=5000")
    cursor.execute("PRAGMA synchronous=NORMAL")
    cursor.close()


def make_engine(settings: Settings) -> Engine:
    settings.db_path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(settings.database_url, future=True)
    event.listen(engine, "connect", _apply_pragmas)
    return engine


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, expire_on_commit=False)


@contextmanager
def session_scope(factory: sessionmaker[Session]) -> Iterator[Session]:
    """One transaction: commit on success, roll back on any exception."""
    session = factory()
    try:
        yield session
        session.commit()
    except BaseException:
        session.rollback()
        raise
    finally:
        session.close()


def alembic_config(settings: Settings) -> Config:
    cfg = Config()
    cfg.set_main_option("script_location", str(MIGRATIONS_DIR))
    cfg.set_main_option("sqlalchemy.url", settings.database_url)
    return cfg


def upgrade_database(settings: Settings) -> None:
    """Bring the database schema to the latest migration.

    Local single-user app: migrating automatically at start-up is simpler and
    safer than asking the user to remember a separate command.
    """
    settings.db_path.parent.mkdir(parents=True, exist_ok=True)
    with _migration_lock(settings):
        is_new = not Path(settings.db_path).exists()
        if is_new:
            ensure_internal_headroom(settings, _DB_SETUP_BYTES)
        command.upgrade(alembic_config(settings), "head")


@contextmanager
def _migration_lock(settings: Settings) -> Iterator[None]:
    """Let one process at a time migrate.

    ``mythlab serve --worker`` starts the API and the worker together, and both
    upgrade the schema at start-up. On a fresh database two concurrent upgrades
    would both try to create the same tables; the loser would crash. The
    second process waits here, then finds the schema already current.
    """
    lock_path = settings.db_path.parent / "migrate.lock"
    with lock_path.open("w") as handle:
        if fcntl is not None:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)  # blocking; released when the file closes
        yield

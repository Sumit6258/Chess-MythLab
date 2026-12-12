# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Alembic environment.

The database URL comes from the Alembic config set by
``mythlab.database.upgrade_database`` (which reads application settings), so
there is no alembic.ini to keep in sync.
"""

from __future__ import annotations

from alembic import context
from sqlalchemy import engine_from_config, pool

import mythlab.database.models  # noqa: F401 - registers tables on Base.metadata
from mythlab.database.base import Base, _apply_pragmas

config = context.config
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        render_as_batch=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    from sqlalchemy import event  # noqa: PLC0415

    event.listen(connectable, "connect", _apply_pragmas)
    with connectable.connect() as connection:
        # render_as_batch: SQLite cannot ALTER most columns in place; batch mode
        # rebuilds the table instead, so future migrations work on SQLite.
        context.configure(
            connection=connection, target_metadata=target_metadata, render_as_batch=True
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()

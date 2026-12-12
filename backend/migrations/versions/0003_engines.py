# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Engines, engine profiles and engine checks.

Revision ID: 0003_engines
Revises: 0002_datasets_jobs
Create Date: 2026-12-12
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_engines"
down_revision: str | None = "0002_datasets_jobs"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "engines",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("display_name", sa.String(length=120), nullable=False),
        sa.Column("uci_id_name", sa.String(length=200), nullable=False),
        sa.Column("uci_id_author", sa.String(length=300), nullable=False),
        sa.Column("binary_path", sa.String(length=1000), nullable=False),
        sa.Column("binary_sha256", sa.String(length=64), nullable=False),
        sa.Column("binary_size", sa.BigInteger(), nullable=False),
        sa.Column("binary_mtime_ns", sa.BigInteger(), nullable=False),
        sa.Column("detected_options_json", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("registered_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_ok_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("engines") as batch:
        batch.create_index("ix_engines_binary_sha256", ["binary_sha256"])
        batch.create_index("ix_engines_status", ["status"])

    op.create_table(
        "engine_profiles",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("engine_id", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("threads", sa.Integer(), nullable=False),
        sa.Column("hash_mb", sa.Integer(), nullable=False),
        sa.Column("limit_type", sa.String(length=10), nullable=False),
        sa.Column("limit_value", sa.BigInteger(), nullable=False),
        sa.Column("multipv", sa.Integer(), nullable=False),
        sa.Column("extra_options_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["engine_id"], ["engines.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("engine_id", "name", name="uq_engine_profiles_engine_name"),
    )
    with op.batch_alter_table("engine_profiles") as batch:
        batch.create_index("ix_engine_profiles_engine_id", ["engine_id"])

    op.create_table(
        "engine_checks",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("engine_id", sa.String(length=40), nullable=False),
        sa.Column("profile_id", sa.String(length=40), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("job_id", sa.String(length=40), nullable=True),
        sa.Column("passed", sa.Boolean(), nullable=True),
        sa.Column("summary", sa.String(length=300), nullable=False),
        sa.Column("result_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["engine_id"], ["engines.id"]),
        sa.ForeignKeyConstraint(["profile_id"], ["engine_profiles.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("engine_checks") as batch:
        batch.create_index("ix_engine_checks_engine_id", ["engine_id"])


def downgrade() -> None:
    op.drop_table("engine_checks")
    op.drop_table("engine_profiles")
    op.drop_table("engines")

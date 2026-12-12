# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Baseline: data directory registry.

Revision ID: 0001_baseline
Revises:
Create Date: 2026-12-12
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001_baseline"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "data_dirs",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("path_last_seen", sa.String(length=1024), nullable=False),
        sa.Column("layout_version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    op.drop_table("data_dirs")

# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Experiments and their stored positions (Phase 4).

Locked experiments are immutable twice over: the ORM refuses the change, and
SQLite triggers refuse it even for raw SQL. Deleting is allowed (account
deletion in public mode removes a user's experiments); stored positions go
with their experiment.

Revision ID: 0006_experiments
Revises: 0005_worker_heartbeat
Create Date: 2026-12-13
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006_experiments"
down_revision: str | None = "0005_worker_heartbeat"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "experiments",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("hypothesis_id", sa.String(length=20), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("owner_id", sa.String(length=40), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("template_id", sa.String(length=80), nullable=False),
        sa.Column("template_version", sa.Integer(), nullable=False),
        sa.Column("question_text", sa.Text(), nullable=False),
        sa.Column("spec_json", sa.Text(), nullable=False),
        sa.Column("spec_sha256", sa.String(length=64), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("unit_count", sa.Integer(), nullable=False),
        sa.Column("lock_report_json", sa.Text(), nullable=True),
        sa.Column("parent_version_id", sa.String(length=40), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["parent_version_id"], ["experiments.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("hypothesis_id", "version", name="uq_experiment_version"),
    )
    with op.batch_alter_table("experiments") as batch:
        batch.create_index("ix_experiments_hypothesis_id", ["hypothesis_id"])
        batch.create_index("ix_experiments_owner_id", ["owner_id"])
        batch.create_index("ix_experiments_status", ["status"])

    op.create_table(
        "experiment_positions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("experiment_id", sa.String(length=40), nullable=False),
        sa.Column("pair_id", sa.String(length=20), nullable=False),
        sa.Column("arm", sa.String(length=16), nullable=False),
        sa.Column("position_id", sa.String(length=40), nullable=False),
        sa.Column("fen", sa.String(length=120), nullable=False),
        sa.Column("group_id", sa.String(length=80), nullable=False),
        sa.Column("origin", sa.String(length=20), nullable=False),
        sa.Column("features_json", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(["experiment_id"], ["experiments.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("experiment_id", "pair_id", "arm", name="uq_experiment_unit_arm"),
    )
    with op.batch_alter_table("experiment_positions") as batch:
        batch.create_index("ix_experiment_positions_experiment_id", ["experiment_id"])

    op.execute(
        """
        CREATE TRIGGER experiments_locked_are_immutable
        BEFORE UPDATE ON experiments
        WHEN OLD.status = 'locked'
        BEGIN
            SELECT RAISE(ABORT, 'locked experiments cannot be changed');
        END
        """
    )
    op.execute(
        """
        CREATE TRIGGER experiment_positions_are_immutable
        BEFORE UPDATE ON experiment_positions
        BEGIN
            SELECT RAISE(ABORT, 'stored experiment positions cannot be changed');
        END
        """
    )
    op.execute(
        """
        CREATE TRIGGER experiment_positions_only_while_draft
        BEFORE INSERT ON experiment_positions
        WHEN (SELECT status FROM experiments WHERE id = NEW.experiment_id) = 'locked'
        BEGIN
            SELECT RAISE(ABORT, 'positions cannot be added to a locked experiment');
        END
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS experiment_positions_only_while_draft")
    op.execute("DROP TRIGGER IF EXISTS experiment_positions_are_immutable")
    op.execute("DROP TRIGGER IF EXISTS experiments_locked_are_immutable")
    op.drop_table("experiment_positions")
    op.drop_table("experiments")

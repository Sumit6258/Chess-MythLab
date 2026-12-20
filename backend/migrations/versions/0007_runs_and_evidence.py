# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Runs, trials and analyses (Simulation Arena and Evidence Engine).

Trials are written once: the ORM refuses a change and a SQLite trigger refuses
it for raw SQL too. The unique (run_id, item_key) index lets a resumed run
insert with INSERT OR IGNORE and add only what is missing. Everything goes
with its experiment when the experiment is deleted.

Revision ID: 0007_runs_and_evidence
Revises: 0006_experiments
Create Date: 2026-12-20
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007_runs_and_evidence"
down_revision: str | None = "0006_experiments"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "runs",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("experiment_id", sa.String(length=40), nullable=False),
        sa.Column("purpose", sa.String(length=30), nullable=False),
        sa.Column("evaluator_kind", sa.String(length=20), nullable=False),
        sa.Column("engine_profile_id", sa.String(length=40), nullable=False),
        sa.Column("owner_id", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("expected_trials", sa.Integer(), nullable=False),
        sa.Column("job_id", sa.String(length=40), nullable=True),
        sa.Column("fingerprint_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["experiment_id"], ["experiments.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["engine_profile_id"], ["engine_profiles.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("runs") as batch:
        batch.create_index("ix_runs_experiment_id", ["experiment_id"])
        batch.create_index("ix_runs_owner_id", ["owner_id"])
        batch.create_index("ix_runs_status", ["status"])

    op.create_table(
        "trials",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("run_id", sa.String(length=40), nullable=False),
        sa.Column("item_key", sa.String(length=40), nullable=False),
        sa.Column("pair_id", sa.String(length=20), nullable=False),
        sa.Column("arm", sa.String(length=16), nullable=False),
        sa.Column("position_id", sa.String(length=40), nullable=False),
        sa.Column("fen", sa.String(length=120), nullable=False),
        sa.Column("colour_perspective", sa.String(length=1), nullable=False),
        sa.Column("score_cp", sa.Integer(), nullable=True),
        sa.Column("score_mate", sa.Integer(), nullable=True),
        sa.Column("wdl_w", sa.Integer(), nullable=False),
        sa.Column("wdl_d", sa.Integer(), nullable=False),
        sa.Column("wdl_l", sa.Integer(), nullable=False),
        sa.Column("wdl_source", sa.String(length=20), nullable=False),
        sa.Column("expected_score", sa.Float(), nullable=False),
        sa.Column("depth", sa.Integer(), nullable=True),
        sa.Column("nodes", sa.BigInteger(), nullable=True),
        sa.Column("time_ms", sa.Integer(), nullable=True),
        sa.Column("best_move_uci", sa.String(length=10), nullable=True),
        sa.Column("pv_uci", sa.Text(), nullable=False),
        sa.Column("stopped_by", sa.String(length=20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["run_id"], ["runs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("run_id", "item_key", name="uq_trials_run_item"),
    )
    with op.batch_alter_table("trials") as batch:
        batch.create_index("ix_trials_run_id", ["run_id"])
    op.execute(
        """
        CREATE TRIGGER trials_are_immutable
        BEFORE UPDATE ON trials
        BEGIN
            SELECT RAISE(ABORT, 'stored trials cannot be changed');
        END
        """
    )

    op.create_table(
        "analyses",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("run_id", sa.String(length=40), nullable=False),
        sa.Column("sensitivity_run_id", sa.String(length=40), nullable=True),
        sa.Column("experiment_id", sa.String(length=40), nullable=False),
        sa.Column("classification", sa.String(length=40), nullable=False),
        sa.Column("method_json", sa.Text(), nullable=False),
        sa.Column("results_json", sa.Text(), nullable=False),
        sa.Column("code_version", sa.String(length=40), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["run_id"], ["runs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["sensitivity_run_id"], ["runs.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("analyses") as batch:
        batch.create_index("ix_analyses_run_id", ["run_id"])
        batch.create_index("ix_analyses_experiment_id", ["experiment_id"])


def downgrade() -> None:
    op.drop_table("analyses")
    op.execute("DROP TRIGGER IF EXISTS trials_are_immutable")
    op.drop_table("trials")
    op.drop_table("runs")

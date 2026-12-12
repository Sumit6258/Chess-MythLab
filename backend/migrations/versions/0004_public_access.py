# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Identity, ownership, quotas, uploads, published profiles and the deletion ledger.

Existing rows are assigned to the local owner, so a local database upgrades
with no change in behaviour.

Revision ID: 0004_public_access
Revises: 0003_engines
Create Date: 2026-12-12
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_public_access"
down_revision: str | None = "0003_engines"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    for table in ("datasets", "jobs"):
        with op.batch_alter_table(table) as batch:
            batch.add_column(
                sa.Column("owner_id", sa.String(length=40), nullable=False, server_default="local")
            )
            batch.create_index(f"ix_{table}_owner_id", ["owner_id"])
    with op.batch_alter_table("datasets") as batch:
        batch.add_column(sa.Column("provenance_json", sa.Text(), nullable=True))

    op.create_table(
        "users",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("github_id", sa.BigInteger(), nullable=False),
        sa.Column("login", sa.String(length=100), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deletion_requested_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("github_id", name="uq_users_github_id"),
    )
    with op.batch_alter_table("users") as batch:
        batch.create_index("ix_users_status", ["status"])

    op.create_table(
        "sessions",
        sa.Column("id_hash", sa.String(length=64), nullable=False),
        sa.Column("user_id", sa.String(length=40), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id_hash"),
    )
    with op.batch_alter_table("sessions") as batch:
        batch.create_index("ix_sessions_user_id", ["user_id"])
        batch.create_index("ix_sessions_expires_at", ["expires_at"])

    op.create_table(
        "oauth_states",
        sa.Column("state_hash", sa.String(length=64), nullable=False),
        sa.Column("binding_hash", sa.String(length=64), nullable=False),
        sa.Column("code_verifier", sa.String(length=128), nullable=False),
        sa.Column("return_to", sa.String(length=300), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("state_hash"),
    )
    with op.batch_alter_table("oauth_states") as batch:
        batch.create_index("ix_oauth_states_created_at", ["created_at"])

    op.create_table(
        "quota_usage",
        sa.Column("subject", sa.String(length=80), nullable=False),
        sa.Column("metric", sa.String(length=40), nullable=False),
        sa.Column("window_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("count", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("subject", "metric", "window_start"),
    )
    with op.batch_alter_table("quota_usage") as batch:
        batch.create_index("ix_quota_usage_window_start", ["window_start"])

    op.create_table(
        "uploads",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("owner_id", sa.String(length=40), nullable=False),
        sa.Column("filename", sa.String(length=200), nullable=False),
        sa.Column("data_dir_id", sa.String(length=40), nullable=False),
        sa.Column("relpath", sa.String(length=300), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["data_dir_id"], ["data_dirs.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("uploads") as batch:
        batch.create_index("ix_uploads_owner_id", ["owner_id"])
        batch.create_index("ix_uploads_status", ["status"])

    op.create_table(
        "published_profiles",
        sa.Column("profile_id", sa.String(length=40), nullable=False),
        sa.Column("min_tier", sa.String(length=20), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["profile_id"], ["engine_profiles.id"]),
        sa.PrimaryKeyConstraint("profile_id"),
    )

    op.create_table(
        "deletion_ledger",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("object_type", sa.String(length=20), nullable=False),
        sa.Column("object_id", sa.String(length=40), nullable=False),
        sa.Column("owner_id", sa.String(length=40), nullable=False),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("purge_after", sa.DateTime(timezone=True), nullable=False),
        sa.Column("purged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("object_type", "object_id", name="uq_deletion_object"),
    )
    with op.batch_alter_table("deletion_ledger") as batch:
        batch.create_index("ix_deletion_ledger_owner_id", ["owner_id"])
        batch.create_index("ix_deletion_ledger_purge_after", ["purge_after"])


def downgrade() -> None:
    op.drop_table("deletion_ledger")
    op.drop_table("published_profiles")
    op.drop_table("uploads")
    op.drop_table("quota_usage")
    op.drop_table("oauth_states")
    op.drop_table("sessions")
    op.drop_table("users")
    with op.batch_alter_table("datasets") as batch:
        batch.drop_column("provenance_json")
    for table in ("datasets", "jobs"):
        with op.batch_alter_table(table) as batch:
            batch.drop_index(f"ix_{table}_owner_id")
            batch.drop_column("owner_id")

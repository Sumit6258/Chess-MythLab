# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""ORM models.

Tables: the data-directory registry (migration 0001), datasets and jobs
(migration 0002), engines, engine profiles and engine checks (migration 0003),
and identity, ownership, quotas, uploads, published profiles and the deletion
ledger used by public mode (migration 0004). Later phases add experiments,
runs, trials and models, each through a new Alembic migration (see
docs/architecture/DATA_MODEL.md).

The worker's liveness row (migration 0005) lets any process, in any
container, tell whether the background worker is running.

Ownership: ``owner_id`` on user-owned rows is ``"local"`` for everything made
in local mode, ``"public"`` for curated content made by the administrator in
public mode, or a ``users.id`` value for content made by a signed-in user.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    event,
    inspect,
)
from sqlalchemy.orm import Mapped, mapped_column

from mythlab.database.base import Base


class DataDirRecord(Base):
    """A data directory that has been initialised on some drive.

    The primary key is the ID stored in the marker file, not the path. Paths
    change (a drive renamed in Finder, a different mount point); the marker ID
    does not. ``path_last_seen`` is only informational.
    """

    __tablename__ = "data_dirs"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    path_last_seen: Mapped[str] = mapped_column(String(1024))
    layout_version: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class DatasetRecord(Base):
    """A position dataset stored under the external data directory.

    Part files and their hashes are listed in the dataset's ``manifest.json``.
    The database keeps what is needed to list and locate datasets even while
    the drive is disconnected. Availability is computed, never stored.
    """

    __tablename__ = "datasets"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(20))  # pgn | random | fen_list | transform
    status: Mapped[str] = mapped_column(
        String(20), index=True
    )  # building available interrupted cancelled failed removed
    data_dir_id: Mapped[str] = mapped_column(String(40), ForeignKey("data_dirs.id"))
    relpath: Mapped[str] = mapped_column(String(300))
    params_json: Mapped[str] = mapped_column(Text)
    seed: Mapped[int] = mapped_column(Integer)
    parent_dataset_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    row_count: Mapped[int] = mapped_column(Integer, default=0)
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    job_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    owner_id: Mapped[str] = mapped_column(String(40), index=True, default="local")
    # Where the input came from (name, URL, licence, date, processing notes).
    # Required for curated public datasets; optional locally.
    provenance_json: Mapped[str | None] = mapped_column(Text, nullable=True)


class JobRecord(Base):
    """A unit of background work, executed by the single worker process.

    The table is the queue. The worker claims queued rows, reports progress and
    ``heartbeat_at``, checks ``cancel_requested`` between units of work, and
    stores in ``checkpoint_json`` whatever a resumed run needs to continue
    without repeating or skipping work.
    """

    __tablename__ = "jobs"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    type: Mapped[str] = mapped_column(String(40))
    payload_json: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), index=True)
    progress_done: Mapped[int] = mapped_column(Integer, default=0)
    progress_total: Mapped[int | None] = mapped_column(Integer, nullable=True)
    progress_unit: Mapped[str | None] = mapped_column(String(20), nullable=True)
    progress_note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False)
    attempt: Mapped[int] = mapped_column(Integer, default=0)
    checkpoint_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    result_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    status_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    peak_rss_mb: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    owner_id: Mapped[str] = mapped_column(String(40), index=True, default="local")


class EngineRecord(Base):
    """A registered UCI engine: one specific binary, identified by its SHA-256.

    Upgrading the program (for example ``brew upgrade stockfish``) changes the
    hash. The old record then refuses to run, and registering the path again
    creates a new engine, so every stored result stays tied to the exact
    binary that produced it.
    """

    __tablename__ = "engines"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    display_name: Mapped[str] = mapped_column(String(120))
    uci_id_name: Mapped[str] = mapped_column(String(200))
    uci_id_author: Mapped[str] = mapped_column(String(300))
    binary_path: Mapped[str] = mapped_column(String(1000))
    binary_sha256: Mapped[str] = mapped_column(String(64), index=True)
    binary_size: Mapped[int] = mapped_column(BigInteger)
    binary_mtime_ns: Mapped[int] = mapped_column(BigInteger)
    detected_options_json: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), index=True)  # active | retired
    registered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_ok_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)


class EngineProfileRecord(Base):
    """An engine configuration. Never edited: a change is a new profile.

    The ``before_update`` listener below enforces this in code. Only
    ``used_at``, which records when the profile was last used, may change.
    """

    __tablename__ = "engine_profiles"
    __table_args__ = (UniqueConstraint("engine_id", "name", name="uq_engine_profiles_engine_name"),)

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    engine_id: Mapped[str] = mapped_column(String(40), ForeignKey("engines.id"), index=True)
    name: Mapped[str] = mapped_column(String(80))
    threads: Mapped[int] = mapped_column(Integer)
    hash_mb: Mapped[int] = mapped_column(Integer)
    limit_type: Mapped[str] = mapped_column(String(10))  # nodes | depth | time
    limit_value: Mapped[int] = mapped_column(BigInteger)  # nodes, plies or milliseconds
    multipv: Mapped[int] = mapped_column(Integer)
    extra_options_json: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ProfileImmutableError(RuntimeError):
    """An engine profile was modified after creation."""


MUTABLE_PROFILE_COLUMNS = frozenset({"used_at"})


@event.listens_for(EngineProfileRecord, "before_update")
def _forbid_profile_changes(_mapper: Any, _connection: Any, target: EngineProfileRecord) -> None:
    state = inspect(target)
    changed = [
        attr.key
        for attr in state.attrs
        if attr.key not in MUTABLE_PROFILE_COLUMNS and attr.history.has_changes()
    ]
    if changed:
        raise ProfileImmutableError(
            f"Engine profiles cannot be changed (attempted: {', '.join(sorted(changed))}). "
            "Create a new profile instead."
        )


class EngineCheckRecord(Base):
    """A completed benchmark or determinism check, with its full result."""

    __tablename__ = "engine_checks"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    engine_id: Mapped[str] = mapped_column(String(40), ForeignKey("engines.id"), index=True)
    profile_id: Mapped[str] = mapped_column(String(40), ForeignKey("engine_profiles.id"))
    kind: Mapped[str] = mapped_column(String(20))  # bench | determinism
    job_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    passed: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    summary: Mapped[str] = mapped_column(String(300))
    result_json: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


# ---------------------------------------------------------------- public mode (0004)


class UserRecord(Base):
    """A person signed in with GitHub. Only what sign-in needs is stored."""

    __tablename__ = "users"
    __table_args__ = (UniqueConstraint("github_id", name="uq_users_github_id"),)

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    github_id: Mapped[int] = mapped_column(BigInteger)
    login: Mapped[str] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(20), index=True)  # active | pending_deletion
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_login_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    deletion_requested_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class SessionRecord(Base):
    """A sign-in session. Only the SHA-256 of the cookie value is stored."""

    __tablename__ = "sessions"

    id_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(
        String(40), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class OAuthStateRecord(Base):
    """A pending sign-in: single use, short-lived, bound to the starting browser."""

    __tablename__ = "oauth_states"

    state_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    binding_hash: Mapped[str] = mapped_column(String(64))
    code_verifier: Mapped[str] = mapped_column(String(128))
    return_to: Mapped[str] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class QuotaUsageRecord(Base):
    """A counter for one subject, metric and time window (minute or UTC day)."""

    __tablename__ = "quota_usage"

    subject: Mapped[str] = mapped_column(String(80), primary_key=True)
    metric: Mapped[str] = mapped_column(String(40), primary_key=True)
    window_start: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), primary_key=True, index=True
    )
    count: Mapped[int] = mapped_column(Integer, default=0)


class UploadRecord(Base):
    """A PGN file uploaded by a user, stored under the data directory."""

    __tablename__ = "uploads"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    owner_id: Mapped[str] = mapped_column(String(40), index=True)
    filename: Mapped[str] = mapped_column(String(200))
    data_dir_id: Mapped[str] = mapped_column(String(40), ForeignKey("data_dirs.id"))
    relpath: Mapped[str] = mapped_column(String(300))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    sha256: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(20), index=True)  # available | removed
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class PublishedProfileRecord(Base):
    """An engine profile the administrator made available to public visitors.

    Kept in its own table so that engine profiles themselves stay immutable.
    """

    __tablename__ = "published_profiles"

    profile_id: Mapped[str] = mapped_column(
        String(40), ForeignKey("engine_profiles.id"), primary_key=True
    )
    min_tier: Mapped[str] = mapped_column(String(20))  # anonymous | signed_in
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class DeletionLedgerRecord(Base):
    """One permanent-deletion request. Entries are never removed.

    The ledger holds identifiers and times only, no content. It is what keeps
    deleted data deleted after a backup is restored: see mythlab/access/deletion.py.
    """

    __tablename__ = "deletion_ledger"
    __table_args__ = (UniqueConstraint("object_type", "object_id", name="uq_deletion_object"),)

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    object_type: Mapped[str] = mapped_column(String(20))  # dataset | upload | user
    object_id: Mapped[str] = mapped_column(String(40))
    owner_id: Mapped[str] = mapped_column(String(40), index=True)
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    purge_after: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    purged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class WorkerHeartbeatRecord(Base):
    """Liveness of the single background worker (migration 0005)."""

    __tablename__ = "worker_heartbeats"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    hostname: Mapped[str] = mapped_column(String(255), default="")
    pid: Mapped[int | None] = mapped_column(Integer, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    current_job_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    stopped: Mapped[bool] = mapped_column(Boolean, default=False)
    version: Mapped[str] = mapped_column(String(40), default="")


# ---------------------------------------------------------------- experiments (0006)


class ExperimentLockedError(RuntimeError):
    """A locked experiment, or its stored positions, were about to be changed."""


class ExperimentRecord(Base):
    """One version of an experiment. Drafts are editable; locked versions are frozen.

    ``id`` is ``<hypothesis_id>.v<version>``, for example ``MYTH-0001.v2``.
    Changing a locked experiment means a new version with ``parent_version_id``.
    """

    __tablename__ = "experiments"
    __table_args__ = (UniqueConstraint("hypothesis_id", "version", name="uq_experiment_version"),)

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    hypothesis_id: Mapped[str] = mapped_column(String(20), index=True)
    version: Mapped[int] = mapped_column(Integer)
    owner_id: Mapped[str] = mapped_column(String(40), index=True)
    title: Mapped[str] = mapped_column(String(200))
    template_id: Mapped[str] = mapped_column(String(80))
    template_version: Mapped[int] = mapped_column(Integer)
    question_text: Mapped[str] = mapped_column(Text, default="")
    spec_json: Mapped[str] = mapped_column(Text)
    spec_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(20), index=True)  # draft | locked
    unit_count: Mapped[int] = mapped_column(Integer, default=0)
    lock_report_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    parent_version_id: Mapped[str | None] = mapped_column(
        String(40), ForeignKey("experiments.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ExperimentPositionRecord(Base):
    """The exact positions of a locked experiment: every unit and every arm.

    A copy, so the experiment stays inspectable and verifiable even when the
    data directory is disconnected. Rows are written once, at lock time.
    """

    __tablename__ = "experiment_positions"
    __table_args__ = (
        UniqueConstraint("experiment_id", "pair_id", "arm", name="uq_experiment_unit_arm"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    experiment_id: Mapped[str] = mapped_column(
        String(40), ForeignKey("experiments.id", ondelete="CASCADE"), index=True
    )
    pair_id: Mapped[str] = mapped_column(String(20))
    arm: Mapped[str] = mapped_column(String(16))
    position_id: Mapped[str] = mapped_column(String(40))
    fen: Mapped[str] = mapped_column(String(120))
    group_id: Mapped[str] = mapped_column(String(80))
    origin: Mapped[str] = mapped_column(String(20))  # game_derived | constructed
    features_json: Mapped[str] = mapped_column(Text)


def _was_locked(target: ExperimentRecord) -> bool:
    history = inspect(target).attrs.status.history
    previous = [*history.deleted, *history.unchanged]
    return "locked" in previous


@event.listens_for(ExperimentRecord, "before_update")
def _forbid_locked_changes(_mapper: Any, _connection: Any, target: ExperimentRecord) -> None:
    if _was_locked(target):
        raise ExperimentLockedError(
            f"{target.id} is locked and cannot be changed. Create a new version instead."
        )


@event.listens_for(ExperimentPositionRecord, "before_update")
def _forbid_position_changes(
    _mapper: Any, _connection: Any, target: ExperimentPositionRecord
) -> None:
    raise ExperimentLockedError("Stored experiment positions are never changed.")


# ---------------------------------------------------------------- runs and evidence (0007)


class TrialImmutableError(RuntimeError):
    """A stored trial was about to be changed."""


class RunRecord(Base):
    """One evaluation of a locked experiment's positions with one engine profile.

    ``purpose`` is ``primary`` (the experiment's own profile) or
    ``sensitivity_budget`` (the same engine and options at four times the node
    limit, for the methodology's sensitivity analysis). Progress lives in the
    trials table: a run is complete when every unit and arm has a trial.
    """

    __tablename__ = "runs"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    experiment_id: Mapped[str] = mapped_column(
        String(40), ForeignKey("experiments.id", ondelete="CASCADE"), index=True
    )
    purpose: Mapped[str] = mapped_column(String(30))  # primary | sensitivity_budget
    evaluator_kind: Mapped[str] = mapped_column(String(20))  # engine
    engine_profile_id: Mapped[str] = mapped_column(String(40), ForeignKey("engine_profiles.id"))
    owner_id: Mapped[str] = mapped_column(String(40), index=True)
    status: Mapped[str] = mapped_column(String(20), index=True)  # in_progress | complete
    expected_trials: Mapped[int] = mapped_column(Integer)
    job_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    fingerprint_json: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class TrialRecord(Base):
    """One engine evaluation of one arm of one unit. Written once, never changed.

    Scores are from the side that owns the pieces under study
    (``colour_perspective``), so arms compare directly. ``item_key`` is
    unique within a run; the worker inserts with INSERT OR IGNORE, which makes
    a resumed run add only what is missing.
    """

    __tablename__ = "trials"
    __table_args__ = (UniqueConstraint("run_id", "item_key", name="uq_trials_run_item"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(
        String(40), ForeignKey("runs.id", ondelete="CASCADE"), index=True
    )
    item_key: Mapped[str] = mapped_column(String(40))
    pair_id: Mapped[str] = mapped_column(String(20))
    arm: Mapped[str] = mapped_column(String(16))
    position_id: Mapped[str] = mapped_column(String(40))
    fen: Mapped[str] = mapped_column(String(120))
    colour_perspective: Mapped[str] = mapped_column(String(1))  # w | b
    score_cp: Mapped[int | None] = mapped_column(Integer, nullable=True)
    score_mate: Mapped[int | None] = mapped_column(Integer, nullable=True)
    wdl_w: Mapped[int] = mapped_column(Integer)
    wdl_d: Mapped[int] = mapped_column(Integer)
    wdl_l: Mapped[int] = mapped_column(Integer)
    wdl_source: Mapped[str] = mapped_column(String(20))  # engine | model_sf
    expected_score: Mapped[float] = mapped_column(Float)
    depth: Mapped[int | None] = mapped_column(Integer, nullable=True)
    nodes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    time_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    best_move_uci: Mapped[str | None] = mapped_column(String(10), nullable=True)
    pv_uci: Mapped[str] = mapped_column(Text, default="")
    stopped_by: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


@event.listens_for(TrialRecord, "before_update")
def _forbid_trial_changes(_mapper: Any, _connection: Any, target: TrialRecord) -> None:
    raise TrialImmutableError("Stored trials are never changed.")


class AnalysisRecord(Base):
    """The Evidence Engine's result for a run: method, numbers and classification."""

    __tablename__ = "analyses"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    run_id: Mapped[str] = mapped_column(
        String(40), ForeignKey("runs.id", ondelete="CASCADE"), index=True
    )
    sensitivity_run_id: Mapped[str | None] = mapped_column(
        String(40), ForeignKey("runs.id", ondelete="SET NULL"), nullable=True
    )
    experiment_id: Mapped[str] = mapped_column(String(40), index=True)
    classification: Mapped[str] = mapped_column(String(40))
    method_json: Mapped[str] = mapped_column(Text)
    results_json: Mapped[str] = mapped_column(Text)
    code_version: Mapped[str] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""The Chess.com import job: one player's games over a range of months.

The job is local-lab only. It walks the chosen months newest first, so a game
cap keeps the most recent games, and appends each kept game's PGN to a partial
file on the data directory. After every month it flushes the file and saves a
checkpoint with the month index and the file length, so a cancelled,
interrupted or crashed run resumes from the last finished month: the partial
file is cut back to the checkpointed length and the next month is fetched.

The finished file becomes an ordinary upload with a source record beside it,
and optionally queues a dataset build from it. Games from the PubAPI carry no
licence for redistribution, so the dataset's provenance marks them as not
cleared and ``mythlab publish`` refuses them.
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from mythlab.config import Settings
from mythlab.database import session_scope
from mythlab.jobs.worker import JobContext, register
from mythlab.sources.chesscom import (
    ChessComClient,
    ChessComError,
    Month,
    months_between,
    validate_username,
)
from mythlab.sources.provenance import provenance_from_source, source_record
from mythlab.storage.datadir import require_ready

JOB_TYPE = "chesscom_import"
MAX_MONTHS = 24
# Seconds between two requests to Chess.com (serial access, never a burst).
REQUEST_INTERVAL = 1.0
MAX_GAMES = 20_000
TimeClass = Literal["daily", "rapid", "blitz", "bullet"]


class DatasetRequest(BaseModel):
    """Optional dataset build queued once the import has finished."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=200)
    skip_opening_plies: int = Field(default=10, ge=0, le=200)
    max_per_game: int = Field(default=4, ge=1, le=50)
    min_gap_plies: int = Field(default=4, ge=1, le=100)
    seed: int = Field(default=0, ge=0, le=2**31 - 1)


class ChessComImportParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str
    first_month: str
    last_month: str
    time_classes: list[TimeClass] | None = None
    rated_only: bool = False
    max_games: int = Field(default=2_000, ge=1, le=MAX_GAMES)
    dataset: DatasetRequest | None = None

    @field_validator("username")
    @classmethod
    def _username(cls, value: str) -> str:
        try:
            return validate_username(value)
        except ChessComError as exc:
            raise ValueError(str(exc)) from None

    @field_validator("first_month", "last_month")
    @classmethod
    def _month(cls, value: str) -> str:
        try:
            return str(Month.parse(value))
        except ChessComError as exc:
            raise ValueError(str(exc)) from None

    @field_validator("time_classes")
    @classmethod
    def _classes(cls, value: list[TimeClass] | None) -> list[TimeClass] | None:
        return sorted(set(value)) if value else None

    @model_validator(mode="after")
    def _range(self) -> ChessComImportParams:
        try:
            span = months_between(Month.parse(self.first_month), Month.parse(self.last_month))
        except ChessComError as exc:
            raise ValueError(str(exc)) from None
        if len(span) > MAX_MONTHS:
            raise ValueError(f"At most {MAX_MONTHS} months can be imported at once.")
        return self

    def months(self) -> list[Month]:
        return months_between(Month.parse(self.first_month), Month.parse(self.last_month))


def keep_game(game: dict[str, Any], params: ChessComImportParams) -> bool:
    """Standard chess only, then the optional time-class and rated filters."""
    if game.get("rules") != "chess":
        return False
    pgn = game.get("pgn")
    if not isinstance(pgn, str) or not pgn.strip():
        return False
    if params.time_classes and game.get("time_class") not in params.time_classes:
        return False
    return not (params.rated_only and game.get("rated") is not True)


def _partial_path(settings: Settings, owner_id: str, job_id: str) -> Path:
    status = require_ready(settings)
    assert status.path is not None
    folder = status.path / "uploads" / owner_id / ".imports"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / f"{job_id}.pgn.partial"


def _cache_dir(settings: Settings) -> Path:
    status = require_ready(settings)
    assert status.path is not None
    return status.path / "cache" / "chesscom"


def _job_owner(ctx: JobContext) -> str:
    from mythlab.database.models import JobRecord  # noqa: PLC0415

    with session_scope(ctx.factory) as session:
        job = session.get(JobRecord, ctx.job_id)
        assert job is not None
        return job.owner_id


@dataclass
class ImportRun:
    """One run of the import job; resumable from its checkpoint."""

    ctx: JobContext
    settings: Settings
    params: ChessComImportParams
    owner_id: str
    partial: Path
    client: ChessComClient = field(init=False)
    wanted: list[Month] = field(default_factory=list)
    month_index: int = 0
    games: int = 0
    length: int = 0
    kept_months: list[str] = field(default_factory=list)
    skipped: dict[str, int] = field(default_factory=lambda: {"variant": 0, "filtered": 0})
    note: str | None = None

    def __post_init__(self) -> None:
        self.client = ChessComClient(
            cache_dir=_cache_dir(self.settings),
            contact=self.settings.chesscom_contact,
            sleep=self._sleep,
            min_interval=REQUEST_INTERVAL,
        )
        saved = self.ctx.checkpoint or {}
        self.wanted = [Month.parse(m) for m in saved.get("wanted", [])]
        self.month_index = int(saved.get("month_index", 0))
        self.games = int(saved.get("games", 0))
        self.length = int(saved.get("bytes", 0))
        self.kept_months = list(saved.get("months", []))
        self.skipped = {"variant": 0, "filtered": 0, **saved.get("skipped", {})}

    # ------------------------------------------------------------ progress

    def _report(self, *, force: bool = False) -> None:
        total = len(self.wanted) or None
        self.ctx.progress(self.month_index, total, unit="months", note=self.note, force=force)

    def _sleep(self, seconds: float) -> None:
        """Waits between requests stay responsive to cancel and shutdown."""
        end = time.monotonic() + seconds
        while (left := end - time.monotonic()) > 0:
            self.ctx.stop.wait(min(1.0, left))
            self._report()
            self.ctx.check_stop()

    def _save(self) -> None:
        self.ctx.save_checkpoint(
            {
                "wanted": [str(m) for m in self.wanted],
                "month_index": self.month_index,
                "games": self.games,
                "months": self.kept_months,
                "skipped": self.skipped,
                "bytes": self.length,
            }
        )

    # ------------------------------------------------------------ steps

    def plan(self) -> None:
        """Fix the month list on the first run, so a resume walks the same months."""
        if self.wanted:
            return
        self.note = f"Reading the archive list of {self.params.username}"
        self._report(force=True)
        available = set(self.client.archives(self.params.username))
        self.wanted = [m for m in reversed(self.params.months()) if m in available]
        if not self.wanted:
            raise ChessComError(
                "not_found",
                f"Player {self.params.username} has no games between "
                f"{self.params.first_month} and {self.params.last_month}.",
            )
        self._save()

    def fetch_month(self, month: Month) -> None:
        # Refresh the cancel flag before announcing the next month, so a stopped
        # job never reports a month it did not fetch.
        self._report(force=True)
        self.ctx.check_stop()
        self.note = f"Fetching {month} ({self.games:,} games kept so far)"
        self._report(force=True)
        kept_here = 0
        month_games = self.client.month_games(self.params.username, month)
        with self.partial.open("ab") as handle:
            for game in month_games:
                if self.games >= self.params.max_games:
                    break
                if game.get("rules") != "chess":
                    self.skipped["variant"] += 1
                elif not keep_game(game, self.params):
                    self.skipped["filtered"] += 1
                else:
                    handle.write(game["pgn"].strip().encode("utf-8") + b"\n\n")
                    self.games += 1
                    kept_here += 1
            handle.flush()
            os.fsync(handle.fileno())
            self.length = handle.tell()
        if kept_here:
            self.kept_months.append(str(month))
        self.month_index += 1
        self.note = f"{month} done ({self.games:,} games kept so far)"
        self._save()

    def run(self) -> dict[str, Any]:
        # Resume: cut the partial file back to what the checkpoint covers.
        with self.partial.open("ab") as handle:
            handle.truncate(self.length)
        try:
            self.plan()
            while self.month_index < len(self.wanted) and self.games < self.params.max_games:
                self.fetch_month(self.wanted[self.month_index])
        except ChessComError:
            if self.month_index == 0:
                self.partial.unlink(missing_ok=True)
            raise
        # A cancel or shutdown during the last month is honoured too; the
        # checkpoint already covers that month, so a resume finishes at once.
        self._report(force=True)
        self.ctx.check_stop()
        self.month_index = len(self.wanted)
        self.note = f"{self.games:,} games kept"
        self._report(force=True)
        if self.games == 0:
            self.partial.unlink(missing_ok=True)
            raise ChessComError("not_found", "No games matched the filters in the chosen months.")
        return self.finish()

    def finish(self) -> dict[str, Any]:
        from mythlab.position_foundry.params import PgnParams  # noqa: PLC0415
        from mythlab.position_foundry.service import (  # noqa: PLC0415
            DatasetProvenance,
            create_dataset,
        )
        from mythlab.position_foundry.uploads import adopt_file  # noqa: PLC0415

        months = sorted(self.kept_months, reverse=True)
        retrieved_at = datetime.now(UTC).date().isoformat()
        source = source_record(
            self.params, months=months, games=self.games, retrieved_at=retrieved_at
        )
        span = months[0] if len(months) == 1 else f"{months[-1]}_{months[0]}"
        result: dict[str, Any] = {
            "username": self.params.username,
            "games": self.games,
            "months": months,
            "skipped_variants": self.skipped["variant"],
            "skipped_by_filters": self.skipped["filtered"],
            "requests": self.client.requests_made,
        }
        with session_scope(self.ctx.factory) as session:
            upload = adopt_file(
                session,
                self.settings,
                owner_id=self.owner_id,
                filename=f"chesscom-{self.params.username}-{span}.pgn",
                path=self.partial,
                source=source,
            )
            result |= {"upload_id": upload.id, "filename": upload.filename}
            request = self.params.dataset
            if request is not None:
                dataset, job_id = create_dataset(
                    session,
                    self.settings,
                    request.name,
                    PgnParams(
                        upload_id=upload.id,
                        max_games=self.games,
                        skip_opening_plies=request.skip_opening_plies,
                        max_per_game=request.max_per_game,
                        min_gap_plies=request.min_gap_plies,
                        seed=request.seed,
                    ),
                    owner_id=self.owner_id,
                    provenance=DatasetProvenance(**provenance_from_source(source)),
                )
                result |= {"dataset_id": dataset.id, "dataset_job_id": job_id}
        return result


@register(JOB_TYPE)
def run_import(ctx: JobContext, payload: dict[str, Any], settings: Settings) -> dict[str, Any]:
    if settings.is_public:
        raise RuntimeError("Chess.com imports run only in the local research lab.")
    params = ChessComImportParams.model_validate(payload)
    owner_id = _job_owner(ctx)
    run = ImportRun(ctx, settings, params, owner_id, _partial_path(settings, owner_id, ctx.job_id))
    return run.run()

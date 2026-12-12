# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Job queue, worker, generation, interruptions and recovery.

The interruption tests share one invariant: however a run is stopped and
resumed, the finished dataset must equal an uninterrupted run with the same
parameters, row for row.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import chess
import polars as pl
import pytest
from sqlalchemy.orm import Session, sessionmaker

import mythlab.jobs.worker as worker_module
from mythlab.config import Settings
from mythlab.database import (
    DatasetRecord,
    JobRecord,
    make_engine,
    make_session_factory,
    session_scope,
    upgrade_database,
)
from mythlab.jobs import (
    JobContext,
    JobStateError,
    WorkerAlreadyRunningError,
    claim,
    enqueue,
    mark_stale_jobs,
    request_cancel,
    request_resume,
    run_job_now,
    run_worker,
    worker_status,
)
from mythlab.jobs.worker import single_worker_lock
from mythlab.position_foundry.params import (
    FenListParams,
    FilterSpec,
    PgnParams,
    RandomParams,
    TransformParams,
)
from mythlab.position_foundry.service import DatasetError, create_dataset, remove_dataset
from mythlab.position_foundry.writer import list_parts
from mythlab.storage import init_data_dir
from tests.conftest import FIXTURES, make_settings

SMALL = {"games": 120, "min_plies": 6, "max_plies": 40, "max_per_game": 3, "part_rows": 100}
quiet: Callable[[str], None] = lambda _message: None  # noqa: E731


@pytest.fixture
def ready(tmp_path: Path) -> Settings:
    settings = make_settings(tmp_path)
    init_data_dir(settings, allow_same_device=True)
    return settings


def factory(settings: Settings) -> sessionmaker[Session]:
    upgrade_database(settings)
    return make_session_factory(make_engine(settings))


def new_dataset(settings: Settings, params: Any, name: str = "test") -> tuple[str, str]:
    with session_scope(factory(settings)) as session:
        dataset, job_id = create_dataset(session, settings, name, params)
        return dataset.id, job_id


def frame(settings: Settings, dataset_id: str) -> pl.DataFrame:
    assert settings.data_dir is not None
    return pl.read_parquet(list_parts(settings.data_dir / "datasets" / dataset_id))


def job(settings: Settings, job_id: str) -> JobRecord:
    with factory(settings)() as session:
        found = session.get(JobRecord, job_id)
        assert found is not None
        session.expunge(found)
        return found


def dataset_row(settings: Settings, dataset_id: str) -> DatasetRecord:
    with factory(settings)() as session:
        found = session.get(DatasetRecord, dataset_id)
        assert found is not None
        session.expunge(found)
        return found


def reference(settings: Settings, seed: int) -> pl.DataFrame:
    dataset_id, _ = new_dataset(settings, RandomParams(seed=seed, **SMALL), "reference")
    run_worker(settings, once=True, log=quiet)
    return frame(settings, dataset_id)


def assert_identical(actual: pl.DataFrame, expected: pl.DataFrame) -> None:
    assert actual["position_id"].to_list() == expected["position_id"].to_list()
    assert actual["row_id"].to_list() == list(range(1, actual.height + 1))


class TestQueue:
    def test_state_machine(self, ready: Settings) -> None:
        f = factory(ready)
        with session_scope(f) as s:
            first = enqueue(s, "noop", {}).id
            second = enqueue(s, "noop", {}).id
        with session_scope(f) as s:
            assert request_cancel(s, second).status == "cancelled"
            with pytest.raises(JobStateError):
                request_cancel(s, second)
        with f() as s:
            claimed = claim(s)
            assert claimed is not None and claimed.id == first and claimed.status == "running"
            assert claim(s) is None
        with session_scope(f) as s:
            assert request_cancel(s, first).cancel_requested
            with pytest.raises(JobStateError, match="only"):
                request_resume(s, first)
            with pytest.raises(JobStateError, match="does not exist"):
                request_resume(s, "job_missing")

    def test_stale_running_jobs_become_interrupted(self, ready: Settings) -> None:
        f = factory(ready)
        with session_scope(f) as s:
            job_id = enqueue(s, "noop", {}).id
        with f() as s:
            claim(s)
        with session_scope(f) as s:
            assert mark_stale_jobs(s, stale_after=3600) == 0
            assert mark_stale_jobs(s, stale_after=-1) == 1
        stale = job(ready, job_id)
        assert stale.status == "interrupted"
        assert "stopped responding" in (stale.status_reason or "")

    def test_unknown_job_type_fails_with_a_reason(self, ready: Settings) -> None:
        with session_scope(factory(ready)) as s:
            job_id = enqueue(s, "does.not.exist", {}).id
        run_worker(ready, once=True, log=quiet)
        failed = job(ready, job_id)
        assert failed.status == "failed"
        assert "No handler" in (failed.status_reason or "")

    @pytest.mark.skipif(worker_module.fcntl is None, reason="file locks need fcntl")
    def test_only_one_worker(self, ready: Settings) -> None:
        with single_worker_lock(ready), pytest.raises(WorkerAlreadyRunningError):
            run_worker(ready, once=True, log=quiet)

    def test_worker_reports_stopped_after_exit(self, ready: Settings) -> None:
        run_worker(ready, once=True, log=quiet)
        assert worker_status(ready)["alive"] is False

    def test_run_job_now_runs_only_that_job(self, ready: Settings) -> None:
        first, first_job = new_dataset(ready, RandomParams(seed=1, games=10), "first")
        _, second_job = new_dataset(ready, RandomParams(seed=2, games=10), "second")
        assert run_job_now(ready, second_job, log=quiet) == "completed"
        assert job(ready, first_job).status == "queued"
        with pytest.raises(RuntimeError, match="not queued"):
            run_job_now(ready, second_job, log=quiet)
        assert dataset_row(ready, first).status == "building"


class TestGeneration:
    def test_random_is_reproducible(self, ready: Settings) -> None:
        a, job_a = new_dataset(ready, RandomParams(seed=4, **SMALL), "a")
        b, _ = new_dataset(ready, RandomParams(seed=4, **SMALL), "b")
        run_worker(ready, once=True, log=quiet)
        done = job(ready, job_a)
        assert done.status == "completed"
        assert done.peak_rss_mb is not None and done.peak_rss_mb > 0
        assert done.progress_unit == "games"
        assert_identical(frame(ready, a), frame(ready, b))
        assert set(frame(ready, a)["origin"]) == {"random_legal"}
        row = dataset_row(ready, a)
        assert (row.status, row.row_count) == ("available", frame(ready, a).height)

    def test_pgn_records_provenance(self, ready: Settings) -> None:
        params = PgnParams(path=str(FIXTURES / "pgn" / "sample_games.pgn"), skip_opening_plies=2)
        dataset_id, job_id = new_dataset(ready, params)
        run_worker(ready, once=True, log=quiet)
        rows = frame(ready, dataset_id)
        assert set(rows["origin"]) == {"game_derived"}
        assert (rows["group_id"] == rows["source_game_id"]).all()
        assert ready.data_dir is not None
        manifest = json.loads(
            (ready.data_dir / "datasets" / dataset_id / "manifest.json").read_text()
        )
        assert manifest["rows"] == rows.height
        assert manifest["units_processed"] == 4
        assert manifest["stats"]["games_with_errors"] == 1
        assert len(manifest["stats"]["input"]["sha256"]) == 64
        assert all(len(p["sha256"]) == 64 for p in manifest["parts"])
        assert manifest["versions"]["quiet_test"] == 2
        assert manifest["ownership"]["owner"] == "Sumit Suman"
        finished = job(ready, job_id)
        assert finished.progress_unit == "bytes"
        assert finished.progress_done == finished.progress_total

    def test_fen_list_reports_rejected_lines(self, ready: Settings) -> None:
        text = f"{chess.STARTING_FEN}\nbad line\n8/8/8/8/8/8/8/K6k w - - 0 1\n"
        dataset_id, _ = new_dataset(ready, FenListParams(text=text))
        run_worker(ready, once=True, log=quiet)
        assert frame(ready, dataset_id).height == 2
        assert ready.data_dir is not None
        manifest = json.loads(
            (ready.data_dir / "datasets" / dataset_id / "manifest.json").read_text()
        )
        assert manifest["stats"]["rejected_count"] == 1
        assert manifest["stats"]["rejected_lines"][0].startswith("line 2:")

    def test_colour_swap_transform(self, ready: Settings) -> None:
        source, _ = new_dataset(ready, RandomParams(seed=8, **SMALL), "source")
        run_worker(ready, once=True, log=quiet)
        params = TransformParams(source_dataset_id=source, filters=FilterSpec(quiet_only=True))
        derived, _ = new_dataset(ready, params, "swapped")
        run_worker(ready, once=True, log=quiet)
        parents = frame(ready, source).filter(pl.col("is_quiet"))
        children = frame(ready, derived)
        assert children.height == parents.height
        assert children["parent_position_id"].to_list() == parents["position_id"].to_list()
        assert children["group_id"].to_list() == parents["group_id"].to_list()
        assert set(children["origin"]) == {"constructed"}
        assert (children["material_balance_cp"] == -parents["material_balance_cp"]).all()
        assert dataset_row(ready, derived).parent_dataset_id == source

    def test_validation_before_queueing(self, ready: Settings) -> None:
        with pytest.raises(DatasetError, match="does not exist"):
            new_dataset(ready, PgnParams(path="/nonexistent/games.pgn"))
        with pytest.raises(DatasetError, match="does not exist"):
            new_dataset(ready, TransformParams(source_dataset_id="ds_missing"))
        building, _ = new_dataset(ready, RandomParams(games=5))
        with pytest.raises(DatasetError, match="must be available"):
            new_dataset(ready, TransformParams(source_dataset_id=building))


class TestInterruptions:
    def _patch_progress(
        self, monkeypatch: pytest.MonkeyPatch, at: int, action: Callable[[JobContext], None]
    ) -> None:
        monkeypatch.setattr(worker_module, "HEARTBEAT_SECONDS", 0.0)
        original = JobContext.progress

        def patched(self: JobContext, done: int, *args: Any, **kwargs: Any) -> None:
            if done == at:
                action(self)
            original(self, done, *args, **kwargs)

        monkeypatch.setattr(JobContext, "progress", patched)

    def test_cancel_then_resume(self, ready: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
        expected = reference(ready, seed=11)
        target, job_id = new_dataset(ready, RandomParams(seed=11, **SMALL), "target")

        def request(ctx: JobContext) -> None:
            with session_scope(ctx.factory) as s:
                row = s.get(JobRecord, ctx.job_id)
                assert row is not None
                row.cancel_requested = True

        self._patch_progress(monkeypatch, 50, request)
        run_worker(ready, once=True, log=quiet)
        assert job(ready, job_id).status == "cancelled"
        assert dataset_row(ready, target).status == "cancelled"
        partial = frame(ready, target).height
        monkeypatch.undo()

        with session_scope(factory(ready)) as s:
            request_resume(s, job_id)
        run_worker(ready, once=True, log=quiet)
        assert job(ready, job_id).status == "completed"
        assert 0 < partial < expected.height
        assert_identical(frame(ready, target), expected)

    def test_graceful_shutdown_interrupts_and_resumes(
        self, ready: Settings, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        expected = reference(ready, seed=13)
        target, job_id = new_dataset(ready, RandomParams(seed=13, **SMALL), "target")
        self._patch_progress(monkeypatch, 40, lambda ctx: ctx.stop.set("Test shutdown."))
        run_worker(ready, once=True, log=quiet)
        stopped = job(ready, job_id)
        assert (stopped.status, stopped.status_reason) == ("interrupted", "Test shutdown.")
        assert dataset_row(ready, target).status == "interrupted"
        monkeypatch.undo()
        with session_scope(factory(ready)) as s:
            request_resume(s, job_id)
        run_worker(ready, once=True, log=quiet)
        assert_identical(frame(ready, target), expected)

    def test_memory_ceiling_interrupts_with_a_reason(
        self, ready: Settings, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        expected = reference(ready, seed=17)
        target, job_id = new_dataset(ready, RandomParams(seed=17, **SMALL), "target")

        def exceed(ctx: JobContext) -> None:
            ctx._over_ceiling = True

        self._patch_progress(monkeypatch, 30, exceed)
        run_worker(ready, once=True, log=quiet)
        stopped = job(ready, job_id)
        assert stopped.status == "interrupted"
        assert "memory ceiling" in (stopped.status_reason or "")
        monkeypatch.undo()
        with session_scope(factory(ready)) as s:
            request_resume(s, job_id)
        run_worker(ready, once=True, log=quiet)
        assert_identical(frame(ready, target), expected)

    def test_crash_between_flush_and_checkpoint(
        self, ready: Settings, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The process dies after writing a part file but before saving its checkpoint."""
        expected = reference(ready, seed=21)
        target, job_id = new_dataset(ready, RandomParams(seed=21, **SMALL), "target")
        original = JobContext.save_checkpoint
        calls = {"n": 0}

        def crash_on_second(self: JobContext, checkpoint: dict[str, Any]) -> None:
            calls["n"] += 1
            if calls["n"] == 2:
                raise KeyboardInterrupt  # not caught as a job error, like a killed process
            original(self, checkpoint)

        monkeypatch.setattr(JobContext, "save_checkpoint", crash_on_second)
        with pytest.raises(KeyboardInterrupt):
            run_worker(ready, once=True, log=quiet)
        assert job(ready, job_id).status == "running"  # left behind, exactly as after a real crash
        monkeypatch.undo()
        with session_scope(factory(ready)) as s:
            assert mark_stale_jobs(s, stale_after=-1) == 1
            request_resume(s, job_id)
        run_worker(ready, once=True, log=quiet)
        result = frame(ready, target)
        assert_identical(result, expected)
        assert result["position_id"].n_unique() == result.height


class TestRemoval:
    def test_remove_moves_to_trash_and_never_deletes(self, ready: Settings) -> None:
        dataset_id, _ = new_dataset(ready, RandomParams(seed=3, games=20), "to remove")
        run_worker(ready, once=True, log=quiet)
        with session_scope(factory(ready)) as s:
            target = remove_dataset(s, ready, dataset_id)
        assert target.parent.name == "trash" and any(target.glob("part-*.parquet"))
        assert dataset_row(ready, dataset_id).status == "removed"

    def test_cannot_remove_while_building(self, ready: Settings) -> None:
        dataset_id, _ = new_dataset(ready, RandomParams(games=5), "busy")
        with (
            session_scope(factory(ready)) as s,
            pytest.raises(DatasetError, match="cancel it first"),
        ):
            remove_dataset(s, ready, dataset_id)

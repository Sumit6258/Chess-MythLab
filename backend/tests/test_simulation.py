# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Simulation Arena: runs and trials of locked experiments, with the fake engine."""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import chess
import pytest
from sqlalchemy import func, select, text

from mythlab.database import make_engine, make_session_factory, session_scope, upgrade_database
from mythlab.database.models import (
    ExperimentPositionRecord,
    ExperimentRecord,
    JobRecord,
    RunRecord,
    TrialImmutableError,
    TrialRecord,
)
from mythlab.jobs import run_job_now
from mythlab.jobs.queue import mark_stale_jobs, request_cancel
from mythlab.simulation import jobs as run_jobs
from mythlab.simulation import runs as run_service
from mythlab.storage import init_data_dir
from tests.compiler_fixtures import bishop_pair_fens, build_fen_dataset, reproducible_profile
from tests.conftest import make_settings
from tests.test_compiler import locked

pytestmark = pytest.mark.skipif(
    sys.platform == "win32", reason="the fake engine wrapper is a shell script"
)


@pytest.fixture
def lab(tmp_path: Path, fake_engine: Callable[..., Path]) -> Iterator[dict[str, Any]]:
    settings = make_settings(tmp_path, stockfish_path=fake_engine())
    init_data_dir(settings, allow_same_device=True)
    upgrade_database(settings)
    factory = make_session_factory(make_engine(settings))
    lab = {"settings": settings, "factory": factory, "engine_path": fake_engine()}
    lab["profile"] = reproducible_profile(factory, settings, fake_engine())
    lab["dataset"] = build_fen_dataset(factory, settings, bishop_pair_fens(300))
    lab["experiment"] = locked(lab, lab["dataset"], n_units=20)
    yield lab


def quiet(_message: str) -> None:
    return None


def start(lab: dict[str, Any], **kw: Any) -> tuple[str, str]:
    with session_scope(lab["factory"]) as session:
        record = session.get(ExperimentRecord, lab["experiment"])
        assert record is not None
        run, job = run_service.start_run(session, record, **kw)
        return run.id, job.id


def trials(lab: dict[str, Any], run_id: str) -> list[TrialRecord]:
    with session_scope(lab["factory"]) as session:
        rows = list(session.scalars(select(TrialRecord).where(TrialRecord.run_id == run_id)))
        session.expunge_all()
        return rows


def positions(lab: dict[str, Any]) -> list[ExperimentPositionRecord]:
    with session_scope(lab["factory"]) as session:
        rows = list(
            session.scalars(
                select(ExperimentPositionRecord).where(
                    ExperimentPositionRecord.experiment_id == lab["experiment"]
                )
            )
        )
        session.expunge_all()
        return rows


def run_row(lab: dict[str, Any], run_id: str) -> RunRecord:
    with session_scope(lab["factory"]) as session:
        run = session.get(RunRecord, run_id)
        assert run is not None
        session.expunge(run)
        return run


# ---------------------------------------------------------------- scores


def test_owner_view_turns_scores_to_the_owner() -> None:
    line = {"wdl": [600, 300, 100], "score_cp": 120, "score_mate": None}
    same = run_jobs.owner_view(line, chess.WHITE, chess.WHITE)
    assert same == {
        "score_cp": 120,
        "score_mate": None,
        "wdl_w": 600,
        "wdl_d": 300,
        "wdl_l": 100,
        "expected_score": 0.75,
    }
    other = run_jobs.owner_view(line, chess.WHITE, chess.BLACK)
    assert other["score_cp"] == -120
    assert (other["wdl_w"], other["wdl_d"], other["wdl_l"]) == (100, 300, 600)
    assert other["expected_score"] == 0.25
    mate = run_jobs.owner_view({"wdl": [1000, 0, 0], "score_mate": 3}, chess.BLACK, chess.WHITE)
    assert mate["score_mate"] == -3 and mate["expected_score"] == 0.0
    with pytest.raises(run_jobs.RunJobError):
        run_jobs.owner_view({"wdl": None}, chess.WHITE, chess.WHITE)


# ---------------------------------------------------------------- a complete run


def test_run_evaluates_every_unit_and_arm_once(lab: dict[str, Any]) -> None:
    run_id, job_id = start(lab)
    assert run_job_now(lab["settings"], job_id, log=quiet) == "completed"
    stored = trials(lab, run_id)
    expected = positions(lab)
    assert len(stored) == len(expected) == 60
    assert {(t.pair_id, t.arm) for t in stored} == {(p.pair_id, p.arm) for p in expected}
    owners = {(p.pair_id, p.arm): json.loads(p.features_json)["owner"] for p in expected}
    for trial in stored:
        assert trial.colour_perspective == owners[(trial.pair_id, trial.arm)]
        assert trial.wdl_w + trial.wdl_d + trial.wdl_l == 1000
        assert trial.expected_score == pytest.approx((trial.wdl_w + 0.5 * trial.wdl_d) / 1000)
        assert trial.nodes == 50_000
        assert trial.stopped_by == "limit"
        assert trial.wdl_source == "engine"
    run = run_row(lab, run_id)
    assert run.status == "complete" and run.finished_at is not None
    fingerprint = json.loads(run.fingerprint_json)
    assert fingerprint["engine"]["uci_id_name"] == "FakeFish 1.0"
    assert len(fingerprint["engine"]["binary_sha256"]) == 64
    assert fingerprint["limit"] == {"kind": "nodes", "value": 50_000}
    assert fingerprint["options_sent"]["Threads"] == 1
    assert "path" not in json.dumps(fingerprint).lower().replace("pv", "")


def test_the_same_position_gets_the_same_score_on_another_run(
    lab: dict[str, Any], tmp_path: Path, fake_engine: Callable[..., Path]
) -> None:
    run_id, job_id = start(lab)
    run_job_now(lab["settings"], job_id, log=quiet)
    first = {t.item_key: t.expected_score for t in trials(lab, run_id)}
    # A second lab with the same experiment draws the same units and scores.
    (tmp_path / "again").mkdir()
    other = make_settings(tmp_path / "again", stockfish_path=fake_engine())
    init_data_dir(other, allow_same_device=True)
    upgrade_database(other)
    factory = make_session_factory(make_engine(other))
    lab2 = {"settings": other, "factory": factory}
    lab2["profile"] = reproducible_profile(factory, other, fake_engine())
    lab2["dataset"] = build_fen_dataset(factory, other, bishop_pair_fens(300))
    lab2["experiment"] = locked(lab2, lab2["dataset"], n_units=20)
    run2, job2 = start(lab2)
    run_job_now(other, job2, log=quiet)
    assert {t.item_key: t.expected_score for t in trials(lab2, run2)} == first


# ---------------------------------------------------------------- resume


def test_cancel_and_resume_add_only_the_missing_trials(
    lab: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    import mythlab.jobs.worker as worker

    monkeypatch.setattr(worker, "HEARTBEAT_SECONDS", 0.0)  # read the cancel flag at every step
    run_id, job_id = start(lab)
    original = run_jobs._store
    stored = {"n": 0}

    def store_then_cancel(*args: Any) -> None:
        original(*args)
        stored["n"] += 1
        if stored["n"] == 25:
            with session_scope(lab["factory"]) as session:
                request_cancel(session, job_id)

    monkeypatch.setattr(run_jobs, "_store", store_then_cancel)
    assert run_job_now(lab["settings"], job_id, log=quiet) == "cancelled"
    assert 25 <= len(trials(lab, run_id)) < 60
    assert run_row(lab, run_id).status == "in_progress"
    monkeypatch.setattr(run_jobs, "_store", original)

    # Starting again resumes the same run and job.
    again_run, again_job = start(lab)
    assert (again_run, again_job) == (run_id, job_id)
    assert run_job_now(lab["settings"], job_id, log=quiet) == "completed"
    keys = [t.item_key for t in trials(lab, run_id)]
    assert len(keys) == len(set(keys)) == 60


def test_a_stored_trial_is_never_written_twice(lab: dict[str, Any]) -> None:
    run_id, job_id = start(lab)
    run_job_now(lab["settings"], job_id, log=quiet)
    trial = trials(lab, run_id)[0]
    position = {
        "pair_id": trial.pair_id,
        "arm": trial.arm,
        "fen": trial.fen,
        "position_id": trial.position_id,
        "owner": trial.colour_perspective,
    }
    fake_result = {
        "lines": [{"wdl": [1000, 0, 0], "score_cp": 900, "score_mate": None, "pv_uci": []}],
        "stopped_by": "limit",
    }

    class Ctx:
        factory = lab["factory"]

    run_jobs._store(Ctx(), run_id, position, fake_result)  # type: ignore[arg-type]
    again = [t for t in trials(lab, run_id) if t.item_key == trial.item_key]
    assert len(again) == 1 and again[0].expected_score == trial.expected_score


def test_trials_cannot_be_changed(lab: dict[str, Any]) -> None:
    run_id, job_id = start(lab)
    run_job_now(lab["settings"], job_id, log=quiet)
    with pytest.raises(TrialImmutableError), session_scope(lab["factory"]) as session:
        row = session.scalars(select(TrialRecord).where(TrialRecord.run_id == run_id)).first()
        assert row is not None
        row.expected_score = 0.99
    with (
        pytest.raises(Exception, match="stored trials cannot be changed"),
        session_scope(lab["factory"]) as session,
    ):
        session.execute(text("UPDATE trials SET expected_score = 0.5"))


@pytest.mark.skipif(not hasattr(signal, "SIGKILL"), reason="needs SIGKILL")
def test_a_killed_worker_resumes_with_no_duplicate_or_missing_trials(
    tmp_path: Path, fake_engine: Callable[..., Path]
) -> None:
    """The roadmap's exit criterion for the Simulation Arena."""
    slow = fake_engine("slow")
    (tmp_path / "kill").mkdir()
    settings = make_settings(tmp_path / "kill", stockfish_path=slow)
    init_data_dir(settings, allow_same_device=True)
    upgrade_database(settings)
    factory = make_session_factory(make_engine(settings))
    lab = {"settings": settings, "factory": factory}
    lab["profile"] = reproducible_profile(factory, settings, slow)
    lab["dataset"] = build_fen_dataset(factory, settings, bishop_pair_fens(300))
    lab["experiment"] = locked(lab, lab["dataset"], n_units=30)
    run_id, job_id = start(lab)

    env = {
        **os.environ,
        "CHESSMYTHLAB_DATA_DIR": str(settings.data_dir),
        "CHESSMYTHLAB_DB_PATH": str(settings.db_path),
        "CHESSMYTHLAB_SCRATCH_DIR": str(settings.scratch_dir),
        "CHESSMYTHLAB_MIN_INTERNAL_FREE_GB": "0.5",
        "CHESSMYTHLAB_WARN_INTERNAL_FREE_GB": "0.5",
    }
    log = (tmp_path / "worker.log").open("wb")
    worker = subprocess.Popen(
        [sys.executable, "-m", "mythlab.cli", "worker"],
        env=env,
        cwd=Path(__file__).resolve().parents[1],
        stdout=log,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    try:
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline and len(trials(lab, run_id)) < 20:
            time.sleep(0.05)
        assert len(trials(lab, run_id)) >= 20, (tmp_path / "worker.log").read_text()
    finally:
        os.killpg(worker.pid, signal.SIGKILL)  # the worker and its engine, no clean-up
        worker.wait(10)
        log.close()
    partial = len(trials(lab, run_id))
    assert 20 <= partial < 90

    with session_scope(factory) as session:
        assert session.get(JobRecord, job_id).status == "running"  # type: ignore[union-attr]
        assert mark_stale_jobs(session, stale_after=0) == 1
    _, again = start(lab)
    assert again == job_id
    assert run_job_now(settings, job_id, log=quiet) == "completed"
    with session_scope(factory) as session:
        total = session.scalar(select(func.count()).select_from(TrialRecord))
        distinct = session.scalar(select(func.count(func.distinct(TrialRecord.item_key))))
    assert total == distinct == 90


# ---------------------------------------------------------------- readiness


def test_a_complete_run_is_not_redone_and_one_run_at_a_time(lab: dict[str, Any]) -> None:
    _, job_id = start(lab)
    with pytest.raises(run_service.RunError, match="already in progress"):
        start(lab)
    run_job_now(lab["settings"], job_id, log=quiet)
    with pytest.raises(run_service.RunError, match="already has a complete primary run"):
        start(lab)


def test_drafts_are_not_run(lab: dict[str, Any]) -> None:
    from tests.test_compiler import make_draft

    with session_scope(lab["factory"]) as session:
        draft = make_draft(session, lab, lab["dataset"])
        assert (
            run_service.readiness(session, draft)["reason"]
            == "Only locked experiments are evaluated."
        )
        with pytest.raises(run_service.RunError):
            run_service.start_run(session, draft)


def test_a_changed_engine_binary_stops_the_run(lab: dict[str, Any]) -> None:
    run_id, job_id = start(lab)
    engine = Path(lab["engine_path"])
    engine.write_text(engine.read_text() + "\n# changed\n")
    assert run_job_now(lab["settings"], job_id, log=quiet) == "failed"
    with session_scope(lab["factory"]) as session:
        reason = session.get(JobRecord, job_id).status_reason or ""  # type: ignore[union-attr]
    assert "changed" in reason.lower()
    assert trials(lab, run_id) == []


def test_a_profile_without_a_passed_check_is_refused(lab: dict[str, Any]) -> None:
    unchecked = reproducible_profile(
        lab["factory"], lab["settings"], lab["engine_path"], name="unchecked", determinism=None
    )
    with session_scope(lab["factory"]) as session:
        record = session.get(ExperimentRecord, lab["experiment"])
        assert record is not None
        status = run_service.readiness(session, record, "sensitivity_budget", unchecked)
    assert status["ready"] is False
    assert "determinism check" in status["reason"]


def test_budget_sensitivity_run_needs_four_times_the_nodes(lab: dict[str, Any]) -> None:
    wrong = reproducible_profile(
        lab["factory"], lab["settings"], lab["engine_path"], name="x2", limit_value=100_000
    )
    right = reproducible_profile(
        lab["factory"], lab["settings"], lab["engine_path"], name="x4", limit_value=200_000
    )
    with pytest.raises(run_service.RunError, match="exactly 4 times"):
        start(lab, purpose="sensitivity_budget", profile_id=wrong)
    with session_scope(lab["factory"]) as session:
        record = session.get(ExperimentRecord, lab["experiment"])
        assert record is not None
        candidates = run_service.budget_candidates(session, record)
    assert [c["profile_id"] for c in candidates] == [right]
    run_id, job_id = start(lab, purpose="sensitivity_budget", profile_id=right)
    assert run_job_now(lab["settings"], job_id, log=quiet) == "completed"
    assert {t.nodes for t in trials(lab, run_id)} == {200_000}
    assert run_row(lab, run_id).purpose == "sensitivity_budget"


def test_estimate_uses_the_latest_benchmark(lab: dict[str, Any]) -> None:
    from mythlab.database.models import EngineCheckRecord, EngineProfileRecord
    from mythlab.jobs.queue import new_id, now

    with session_scope(lab["factory"]) as session:
        record = session.get(ExperimentRecord, lab["experiment"])
        profile = session.get(EngineProfileRecord, lab["profile"])
        assert record is not None and profile is not None
        assert run_service.estimate_seconds(session, profile, record) is None
        session.add(
            EngineCheckRecord(
                id=new_id("chk"),
                engine_id=profile.engine_id,
                profile_id=profile.id,
                kind="bench",
                job_id=None,
                passed=None,
                summary="fixture",
                result_json=json.dumps({"nodes_per_second": 1_000_000}),
                created_at=now(),
            )
        )
        session.flush()
        # 60 evaluations of 50,000 nodes at 1 M nodes/s, plus 0.02 s each
        assert run_service.estimate_seconds(session, profile, record) == pytest.approx(4.2)


def test_public_mode_refuses_runs(tmp_path: Path) -> None:
    from tests.test_public_mode import public_settings

    with pytest.raises(run_jobs.RunJobError, match="local research lab"):
        run_jobs.run_experiment(None, {"run_id": "run_x"}, public_settings(tmp_path))  # type: ignore[arg-type]


# ---------------------------------------------------------------- API and CLI


def test_api_reports_readiness_and_starts_a_run(lab: dict[str, Any]) -> None:
    from fastapi.testclient import TestClient

    from app.main import create_app

    exp = lab["experiment"]
    with TestClient(create_app(lab["settings"])) as api:
        before = api.get(f"/api/experiments/{exp}/runs").json()
        assert before["runs"] == []
        assert before["primary_readiness"]["ready"] is True
        assert before["primary_readiness"]["profile"]["limit_value"] == 50_000
        res = api.post(f"/api/experiments/{exp}/runs", json={})
        assert res.status_code == 202
        job_id = res.json()["job_id"]
        again = api.post(f"/api/experiments/{exp}/runs", json={})
        assert again.status_code == 409
        assert "already in progress" in again.json()["detail"]["message"]
        bad = api.post(f"/api/experiments/{exp}/runs", json={"purpose": "other"})
        assert bad.status_code == 422
    run_job_now(lab["settings"], job_id, log=quiet)
    with TestClient(create_app(lab["settings"])) as api:
        after = api.get(f"/api/experiments/{exp}/runs").json()
        assert after["runs"][0]["status"] == "complete"
        assert after["runs"][0]["trials"] == 60
        assert after["primary_readiness"] is None
        assert api.get("/api/experiments/MYTH-9999.v1/runs").status_code == 404


def test_api_runs_do_not_exist_in_public_mode(tmp_path: Path) -> None:
    from fastapi.testclient import TestClient

    from app.main import create_app
    from tests.test_public_mode import API, ORIGIN, public_settings

    settings = public_settings(tmp_path)
    init_data_dir(settings, allow_same_device=True)
    write = {"Origin": ORIGIN, "X-MythLab-Client": "web"}
    with TestClient(create_app(settings), base_url=API) as api:
        assert api.get("/api/experiments/MYTH-0001.v1/runs").status_code == 404
        assert (
            api.post("/api/experiments/MYTH-0001.v1/runs", json={}, headers=write).status_code
            == 404
        )


def test_cli_runs_an_experiment(lab: dict[str, Any], capsys: pytest.CaptureFixture[str]) -> None:
    from mythlab.cli import main

    assert main(["experiment", "run", lab["experiment"], "--now"], lab["settings"]) == 0
    out = capsys.readouterr().out
    assert "60 evaluations" in out and "completed" in out
    assert main(["experiment", "runs", lab["experiment"]], lab["settings"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed[0]["trials"] == 60 and listed[0]["status"] == "complete"
    assert main(["experiment", "run", lab["experiment"]], lab["settings"]) == 1
    assert "already has a complete primary run" in capsys.readouterr().err

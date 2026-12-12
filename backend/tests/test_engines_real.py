# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Tests against a real engine, skipped when none is installed.

The engine is taken from ``CHESSMYTHLAB_TEST_ENGINE`` if set, otherwise from
the usual install locations (the same list ``mythlab engine detect`` uses).
Continuous integration runs without an engine, so these tests are skipped
there; the fake-engine tests cover the same code paths.
"""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import chess
import psutil
import pytest

from mythlab.config import Settings
from mythlab.database import make_engine, make_session_factory, session_scope, upgrade_database
from mythlab.engines.analysis import AnalysisRequest, analyse
from mythlab.engines.checks import CheckRequest, queue_check
from mythlab.engines.profiles import ProfileSpec, create_profile
from mythlab.engines.registry import candidates, get_engine, register_engine
from mythlab.engines.uci import EngineSession, SearchLimit
from mythlab.jobs.queue import get_job
from mythlab.jobs.worker import run_job_now


def _find_engine() -> Path | None:
    configured = os.environ.get("CHESSMYTHLAB_TEST_ENGINE")
    if configured:
        return Path(configured)
    found = [c for c in candidates(Settings(_env_file=None)) if c["executable"]]  # type: ignore[call-arg]
    return Path(found[0]["path"]) if found else None


ENGINE = _find_engine()
pytestmark = pytest.mark.skipif(ENGINE is None, reason="no real UCI engine installed")


@pytest.fixture
def engine_id(settings: Settings) -> str:
    assert ENGINE is not None
    upgrade_database(settings)
    factory = make_session_factory(make_engine(settings))
    with session_scope(factory) as session:
        engine, _ = register_engine(session, settings, ENGINE)
        return engine.id


def test_mate_in_one_is_found(settings: Settings, engine_id: str) -> None:
    factory = make_session_factory(make_engine(settings))
    result = analyse(
        factory, settings, engine_id, AnalysisRequest(fen="6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1")
    )
    top = result["lines"][0]
    assert top["best_move"] == "d1d8"
    assert top["score_mate"] == 1
    assert top["expected_score"] == 1.0


def test_default_profile_is_deterministic(settings: Settings, engine_id: str) -> None:
    factory = make_session_factory(make_engine(settings))
    with session_scope(factory) as session:
        engine = get_engine(session, engine_id)
        profile_id = create_profile(
            session, settings, engine, ProfileSpec(name="quick", limit_value=50_000)
        ).id
        job_id = queue_check(
            session,
            engine_id,
            CheckRequest(kind="determinism", profile_id=profile_id, repetitions=2),
        )
    assert run_job_now(settings, job_id, log=lambda *_: None) == "completed"
    with session_scope(factory) as session:
        job = get_job(session, job_id)
        assert job is not None and job.result_json
        result = json.loads(job.result_json)
    assert result["passed"] is True, result["summary"]


def test_no_orphan_after_sigkill() -> None:
    assert ENGINE is not None
    script = (
        "import sys, time; from pathlib import Path; from mythlab.engines.uci import EngineSession; "
        "s = EngineSession(Path(sys.argv[1])).__enter__(); print(s.pid, flush=True); time.sleep(60)"
    )
    parent = subprocess.Popen(
        [sys.executable, "-c", script, str(ENGINE)],
        stdout=subprocess.PIPE,
        text=True,
        cwd=Path(__file__).resolve().parents[1],
    )
    assert parent.stdout is not None
    pid = int(parent.stdout.readline())
    parent.send_signal(signal.SIGKILL)
    parent.wait(timeout=10)
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline and psutil.pid_exists(pid):
        try:
            if psutil.Process(pid).status() == psutil.STATUS_ZOMBIE:
                break
        except psutil.NoSuchProcess:
            break
        time.sleep(0.1)
    else:
        if psutil.pid_exists(pid):
            pytest.fail("the engine outlived its parent")


def test_multipv_lines_are_distinct_and_ranked(tmp_path: Path) -> None:
    """Lines are the engine's own ranking, not a sort by score.

    When a node limit stops the search part-way through an iteration, some
    lines have reached the new depth and others have not, so a lower-ranked
    line can show a higher score from a shallower search. Depth is therefore
    reported per line.
    """
    assert ENGINE is not None
    board = chess.Board("r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3")
    with EngineSession(ENGINE, {"Threads": 1, "Hash": 32}) as session:
        lines = session.analyse(board, SearchLimit("nodes", 100_000, 30), 3)["lines"]
    assert [line["multipv"] for line in lines] == [1, 2, 3]
    assert len({line["best_move"] for line in lines}) == 3
    assert lines[0]["depth"] >= max(line["depth"] for line in lines[1:])

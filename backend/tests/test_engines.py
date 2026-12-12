# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Engine infrastructure against the scripted fake engine (no Stockfish needed)."""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path

import chess
import psutil
import pytest
from sqlalchemy.orm import Session, sessionmaker

import mythlab.engines.uci as uci_module
from mythlab.config import Settings
from mythlab.database import (
    EngineCheckRecord,
    ProfileImmutableError,
    make_engine,
    make_session_factory,
    session_scope,
    upgrade_database,
)
from mythlab.engines import logs as engine_logs
from mythlab.engines.analysis import AnalysisError, AnalysisRequest, analyse
from mythlab.engines.checks import CheckRequest, queue_check
from mythlab.engines.positions import reference_positions
from mythlab.engines.profiles import ProfileSpec, create_profile, get_profile, profile_to_dict
from mythlab.engines.registry import (
    EngineBinaryChangedError,
    EngineNotFoundError,
    EngineRegistryError,
    candidates,
    get_engine,
    register_engine,
    retire_engine,
    verify_binary,
)
from mythlab.engines.slot import EngineBusyError, engine_slot
from mythlab.engines.uci import EngineCrashedError, EngineSession, SearchLimit, _stopped_by
from mythlab.jobs.queue import get_job
from mythlab.jobs.worker import run_job_now
from tests.conftest import make_settings

pytestmark = pytest.mark.skipif(
    sys.platform == "win32", reason="the fake engine wrapper is a shell script"
)

Factory = sessionmaker[Session]
FakeEngine = Callable[..., Path]
ITALIAN = "r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3"


@pytest.fixture
def factory(settings: Settings) -> Factory:
    upgrade_database(settings)
    return make_session_factory(make_engine(settings))


def register(factory: Factory, settings: Settings, path: Path, **kw: object) -> str:
    with session_scope(factory) as session:
        engine, _ = register_engine(session, settings, path, **kw)  # type: ignore[arg-type]
        return engine.id


def gone(pid: int | None, timeout: float = 5.0) -> bool:
    if pid is None:
        return True
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            if psutil.Process(pid).status() == psutil.STATUS_ZOMBIE:
                return True
        except psutil.NoSuchProcess:
            return True
        time.sleep(0.05)
    return False


# ------------------------------------------------------------------ registry


class TestRegistry:
    def test_register_reads_identity_options_and_creates_default_profile(
        self, factory: Factory, settings: Settings, fake_engine: FakeEngine
    ) -> None:
        path = fake_engine()
        with session_scope(factory) as session:
            engine, created = register_engine(session, settings, path)
            assert created
            assert engine.uci_id_name == "FakeFish 1.0"
            assert engine.display_name == "FakeFish 1.0"
            assert len(engine.binary_sha256) == 64
            options = json.loads(engine.detected_options_json)
            assert options["Hash"]["max"] == 4096
            assert options["Style"]["var"] == ["Solid", "Normal", "Risky"]
            profile = get_profile(session, engine, None)
            assert (profile.name, profile.threads, profile.hash_mb) == ("default", 1, 128)
            assert (profile.limit_type, profile.limit_value, profile.multipv) == (
                "nodes",
                200_000,
                1,
            )

    def test_registering_twice_returns_the_same_engine(
        self, factory: Factory, settings: Settings, fake_engine: FakeEngine
    ) -> None:
        path = fake_engine()
        first = register(factory, settings, path)
        with session_scope(factory) as session:
            engine, created = register_engine(session, settings, path)
        assert not created
        assert engine.id == first

    @pytest.mark.parametrize("problem", ["missing", "folder", "not_executable"])
    def test_unusable_paths_are_explained(
        self, factory: Factory, settings: Settings, tmp_path: Path, problem: str
    ) -> None:
        target = {"missing": tmp_path / "nope", "folder": tmp_path}.get(problem)
        if problem == "not_executable":
            target = tmp_path / "plain.txt"
            target.write_text("hello")
        assert target is not None
        with session_scope(factory) as session, pytest.raises(EngineRegistryError) as err:
            register_engine(session, settings, target)
        assert {
            "missing": "No file",
            "folder": "folder",
            "not_executable": "not marked as executable",
        }[problem] in str(err.value)

    def test_a_program_that_is_not_a_uci_engine_is_rejected(
        self, factory: Factory, settings: Settings, fake_engine: FakeEngine
    ) -> None:
        with session_scope(factory) as session, pytest.raises(EngineRegistryError, match="UCI"):
            register_engine(session, settings, fake_engine("bad_handshake"))

    def test_a_silent_program_times_out_without_leaving_a_process(
        self, settings: Settings, fake_engine: FakeEngine, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(uci_module, "START_TIMEOUT_SECONDS", 1.0)
        monkeypatch.setattr(uci_module.probe, "__kwdefaults__", {"timeout": 1.0})
        before = {c.pid for c in psutil.Process().children()}
        with pytest.raises(uci_module.EngineStartError, match="handshake within 1 s"):
            uci_module.probe(fake_engine("silent"))
        assert {c.pid for c in psutil.Process().children()} - before == set()

    def test_changed_binary_is_refused_and_touch_is_tolerated(
        self, factory: Factory, settings: Settings, fake_engine: FakeEngine
    ) -> None:
        path = fake_engine()
        engine_id = register(factory, settings, path)
        stat = path.stat()
        os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 5_000_000_000))
        with session_scope(factory) as session:
            verify_binary(session, get_engine(session, engine_id))  # same content, new time: fine
        path.write_text(path.read_text() + "# upgraded\n")
        with (
            session_scope(factory) as session,
            pytest.raises(EngineBinaryChangedError, match="changed"),
        ):
            verify_binary(session, get_engine(session, engine_id))
        path.unlink()
        with (
            session_scope(factory) as session,
            pytest.raises(EngineBinaryChangedError, match="missing"),
        ):
            verify_binary(session, get_engine(session, engine_id))

    def test_retired_engines_cannot_be_used(
        self, factory: Factory, settings: Settings, fake_engine: FakeEngine
    ) -> None:
        engine_id = register(factory, settings, fake_engine())
        with session_scope(factory) as session:
            retire_engine(session, engine_id)
        with session_scope(factory) as session, pytest.raises(EngineRegistryError, match="retired"):
            verify_binary(session, get_engine(session, engine_id))
        with session_scope(factory) as session, pytest.raises(EngineNotFoundError):
            get_engine(session, "eng_missing")

    def test_candidates_list_the_configured_path_first_and_start_nothing(
        self, tmp_path: Path, fake_engine: FakeEngine
    ) -> None:
        path = fake_engine()
        found = candidates(make_settings(tmp_path, stockfish_path=path))
        assert found[0] == {
            "path": str(path),
            "resolved": str(path.resolve()),
            "source": "CHESSMYTHLAB_STOCKFISH_PATH",
            "executable": True,
        }
        assert not list((tmp_path / "engines").glob("*.state"))


# ------------------------------------------------------------------ profiles


class TestProfiles:
    def test_validation(
        self, factory: Factory, settings: Settings, fake_engine: FakeEngine
    ) -> None:
        engine_id = register(factory, settings, fake_engine())
        cases = {
            "Hash is limited": {"hash_mb": 2048},
            "logical cores": {"threads": (os.cpu_count() or 1) + 1},
            "no option named": {"extra_options": {"Aggression": 3}},
            "set by Chess MythLab": {"extra_options": {"MultiPV": 3}},
            "button": {"extra_options": {"Clear Hash": True}},
            "one of": {"extra_options": {"Style": "Wild"}},
            "between -100 and 100": {"extra_options": {"Contempt": 500}},
            "A nodes limit": {"limit_value": 10},
            "already has a profile": {"name": "default"},
        }
        with session_scope(factory) as session:
            engine = get_engine(session, engine_id)
            for message, change in cases.items():
                spec = ProfileSpec(**{"name": f"p-{message}", **change})  # type: ignore[arg-type]
                with pytest.raises(EngineRegistryError, match=message):
                    create_profile(session, settings, engine, spec)
            good = create_profile(
                session,
                settings,
                engine,
                ProfileSpec(name="risky", extra_options={"Style": "Risky", "Contempt": 20}),
            )
            assert profile_to_dict(good, engine)["sent_options"] == {
                "Threads": 1,
                "Hash": 128,
                "Contempt": 20,
                "Style": "Risky",
            }

    def test_reproducibility_flags(
        self, factory: Factory, settings: Settings, fake_engine: FakeEngine
    ) -> None:
        engine_id = register(factory, settings, fake_engine())
        with session_scope(factory) as session:
            engine = get_engine(session, engine_id)
            timed = create_profile(
                session, settings, engine, ProfileSpec(name="t", limit_type="time", limit_value=500)
            )
            info = profile_to_dict(timed, engine)
            assert not info["reproducible"]
            assert "machine load" in info["reproducibility_notes"][0]
            assert profile_to_dict(get_profile(session, engine, None), engine)["reproducible"]

    def test_profiles_are_immutable_except_used_at(
        self, factory: Factory, settings: Settings, fake_engine: FakeEngine
    ) -> None:
        engine_id = register(factory, settings, fake_engine())
        with session_scope(factory) as session:
            profile = get_profile(session, get_engine(session, engine_id), None)
            profile.used_at = profile.created_at  # allowed
            profile_id = profile.id
        with (
            pytest.raises(ProfileImmutableError, match="hash_mb"),
            session_scope(factory) as session,
        ):
            profile = get_profile(session, get_engine(session, engine_id), profile_id)
            profile.hash_mb = 512
            session.flush()

    def test_a_minimal_engine_gets_a_compatible_default(
        self, factory: Factory, settings: Settings, fake_engine: FakeEngine
    ) -> None:
        engine_id = register(factory, settings, fake_engine("no_options"))
        with session_scope(factory) as session:
            engine = get_engine(session, engine_id)
            info = profile_to_dict(get_profile(session, engine, None), engine)
            assert info["sent_options"] == {}
            with pytest.raises(EngineRegistryError, match="no Threads option"):
                create_profile(session, settings, engine, ProfileSpec(name="x", threads=2))
            with pytest.raises(EngineRegistryError, match="no MultiPV option"):
                create_profile(session, settings, engine, ProfileSpec(name="y", multipv=3))


# ------------------------------------------------------------------ sessions


LIMIT = SearchLimit("nodes", 50_000, 30)


class TestSession:
    def test_analysis_lines_and_clean_shutdown(
        self, fake_engine: FakeEngine, tmp_path: Path
    ) -> None:
        log = tmp_path / "engine.log"
        with EngineSession(fake_engine(), {"Threads": 1, "Hash": 64}, log_file=log) as session:
            assert session.sent_options == {"Threads": 1, "Hash": 64, "UCI_ShowWDL": True}
            assert os.getpgid(session.pid or 0) != os.getpgid(0), (
                "engine must have its own process group"
            )
            first = session.analyse(chess.Board(ITALIAN), LIMIT, 3)
            second = session.analyse(chess.Board(ITALIAN), LIMIT, 3)
            pid = session.pid
        assert gone(pid)
        assert first["lines"] == second["lines"]
        assert [line["multipv"] for line in first["lines"]] == [1, 2, 3]
        top = first["lines"][0]
        assert top["nodes"] == 50_000
        assert top["wdl_source"] == "engine"
        assert sum(top["wdl"]) == 1000
        assert top["pv_san"][0] == chess.Board(ITALIAN).san(chess.Move.from_uci(top["best_move"]))
        assert first["stopped_by"] == "limit"
        text = log.read_text()
        assert text.count(">> ucinewgame") == 0  # python-chess logs sent lines with "<<"
        assert text.count("<< ucinewgame") == 2, "every search starts from a cleared engine state"
        assert "stopped pid=" in text

    def test_white_view_of_a_black_to_move_score(self, fake_engine: FakeEngine) -> None:
        board = chess.Board(ITALIAN.replace(" w ", " b "))
        with EngineSession(fake_engine()) as session:
            line = session.analyse(board, LIMIT, 1)["lines"][0]
        assert line["white_cp"] == -line["score_cp"]

    def test_crash_once_restarts_and_succeeds(
        self, fake_engine: FakeEngine, tmp_path: Path
    ) -> None:
        log = tmp_path / "engine.log"
        with EngineSession(fake_engine("crash_once"), log_file=log) as session:
            result = session.analyse(chess.Board(), LIMIT, 1)
            pid = session.pid
        assert result["lines"][0]["best_move"]
        assert session.stats.restarts == 1
        assert session.stats.starts == 2
        assert gone(pid)
        assert "restarting engine" in log.read_text()

    def test_repeated_crash_is_reported_without_orphans(self, fake_engine: FakeEngine) -> None:
        session = EngineSession(fake_engine("crash_on_go"))
        with session, pytest.raises(EngineCrashedError, match="failed twice"):
            session.analyse(chess.Board(), LIMIT, 1)
        assert session.engine is None
        assert gone(session.pid)

    def test_a_hanging_engine_is_killed(
        self, fake_engine: FakeEngine, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(uci_module, "GRACE_SECONDS", 0.3)
        session = EngineSession(fake_engine("hang_on_go"))
        started = time.monotonic()
        with session, pytest.raises(EngineCrashedError):
            session.analyse(chess.Board(), SearchLimit("nodes", 50_000, 0.3), 1)
        assert time.monotonic() - started < 20
        assert gone(session.pid)

    def test_stopped_by_detects_the_time_cap(self) -> None:
        line = {"nodes": 1_000, "depth": 3}
        assert _stopped_by(SearchLimit("nodes", 50_000, 2), [line], 1.95) == "time_cap"
        assert _stopped_by(SearchLimit("nodes", 1_000, 2), [line], 0.1) == "limit"
        assert _stopped_by(SearchLimit("depth", 9, 2), [line], 2.0) == "time_cap"
        assert _stopped_by(SearchLimit("time", 100, 2), [line], 0.1) == "limit"

    def test_unknown_option_is_refused_and_the_process_stopped(
        self, fake_engine: FakeEngine
    ) -> None:
        with (
            pytest.raises(Exception, match="does not offer"),
            EngineSession(fake_engine(), {"Nope": 1}),
        ):
            pass

    def test_engine_exits_when_its_parent_is_killed(
        self, fake_engine: FakeEngine, tmp_path: Path
    ) -> None:
        """No orphans even after SIGKILL: the engine sees end of input and quits."""
        script = (
            "import sys, time; from pathlib import Path; from mythlab.engines.uci import EngineSession; "
            "s = EngineSession(Path(sys.argv[1])).__enter__(); print(s.pid, flush=True); time.sleep(60)"
        )
        parent = subprocess.Popen(
            [sys.executable, "-c", script, str(fake_engine())],
            stdout=subprocess.PIPE,
            text=True,
            cwd=Path(__file__).resolve().parents[1],
        )
        assert parent.stdout is not None
        engine_pid = int(parent.stdout.readline())
        assert psutil.pid_exists(engine_pid)
        parent.send_signal(signal.SIGKILL)
        parent.wait(timeout=10)
        assert gone(engine_pid, timeout=10)


class TestReferencePositions:
    def test_all_legal_and_distinct(self) -> None:
        positions = reference_positions()
        assert len(positions) == 8
        assert len({p.fen for p in positions}) == 8
        for p in positions:
            board = chess.Board(p.fen)
            assert board.is_valid()
            assert not board.is_game_over()


# ------------------------------------------------------------------ slot and logs


class TestSlot:
    def test_second_holder_is_refused_with_the_first_named(self, settings: Settings) -> None:
        with (
            engine_slot(settings, holder="worker job job_1"),
            pytest.raises(EngineBusyError, match="worker job job_1"),
            engine_slot(settings, holder="api"),
        ):
            pass
        with engine_slot(settings, holder="api"):
            pass

    def test_waiting_holder_gets_the_slot_when_released(self, settings: Settings) -> None:
        released = threading.Event()

        def hold() -> None:
            with engine_slot(settings, holder="first"):
                released.wait(5)
                time.sleep(0.2)

        thread = threading.Thread(target=hold)
        thread.start()
        time.sleep(0.1)
        released.set()
        with engine_slot(settings, holder="second", wait_seconds=3):
            pass
        thread.join()

    def test_slot_excludes_another_process(self, settings: Settings) -> None:
        script = (
            "import sys; from tests.conftest import make_settings; from pathlib import Path; "
            "from mythlab.engines.slot import engine_slot, EngineBusyError\n"
            "s = make_settings(Path(sys.argv[1]))\n"
            "try:\n    with engine_slot(s, holder='other'): print('got it')\n"
            "except EngineBusyError as e: print('busy:', e)"
        )
        with engine_slot(settings, holder="the test"):
            out = subprocess.run(
                [sys.executable, "-c", script, str(settings.db_path.parent.parent)],
                capture_output=True,
                text=True,
                cwd=Path(__file__).resolve().parents[1],
                check=True,
            ).stdout
        assert out.startswith("busy:") and "the test" in out


def test_log_rotation_and_tail(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(engine_logs, "MAX_BYTES", 2_000)
    path = tmp_path / "logs" / "engine-x.log"
    with engine_logs.engine_logging(path) as log:
        for i in range(400):
            log.info("line %d", i)
    files = sorted(p.name for p in path.parent.iterdir())
    assert files == ["engine-x.log", "engine-x.log.1", "engine-x.log.2"]
    assert engine_logs.tail(path, 2)[-1].endswith("line 399")
    assert engine_logs.tail(tmp_path / "none.log") == []


# ------------------------------------------------------------------ analysis service


class TestAnalysis:
    def test_capped_analysis_with_notes(
        self, factory: Factory, fake_engine: FakeEngine, tmp_path: Path
    ) -> None:
        settings = make_settings(tmp_path, engine_analyse_max_nodes=60_000)
        upgrade_database(settings)
        factory = make_session_factory(make_engine(settings))
        engine_id = register(factory, settings, fake_engine())
        result = analyse(
            factory, settings, engine_id, AnalysisRequest(fen=ITALIAN, nodes=500_000, multipv=2)
        )
        assert result["limit"] == {"type": "nodes", "value": 60_000, "cap_seconds": 30.0}
        assert len(result["lines"]) == 2
        assert any("reduced" in n for n in result["notes"])
        assert any("does not belong" in n for n in result["notes"])
        assert result["reproducible"]
        assert result["options_sent"]["Hash"] == 128
        with session_scope(factory) as session:
            engine = get_engine(session, engine_id)
            assert engine.last_ok_at is not None
            assert get_profile(session, engine, None).used_at is not None

    def test_plain_profile_analysis_has_no_notes(
        self, factory: Factory, settings: Settings, fake_engine: FakeEngine
    ) -> None:
        engine_id = register(factory, settings, fake_engine())
        result = analyse(factory, settings, engine_id, AnalysisRequest(fen=ITALIAN))
        assert result["notes"] == []
        assert result["limit"]["value"] == 200_000

    @pytest.mark.parametrize(
        ("fen", "message"),
        [
            ("not a fen at all", "Invalid FEN"),
            ("8/8/8/8/8/8/8/8 w - - 0 1", "not legal"),
            ("7k/6Q1/6K1/8/8/8/8/8 b - - 0 1", "game is over"),
        ],
    )
    def test_bad_positions(
        self, factory: Factory, settings: Settings, fake_engine: FakeEngine, fen: str, message: str
    ) -> None:
        engine_id = register(factory, settings, fake_engine())
        with pytest.raises(AnalysisError, match=message):
            analyse(factory, settings, engine_id, AnalysisRequest(fen=fen))

    def test_crash_is_recorded_and_busy_is_not(
        self, factory: Factory, settings: Settings, fake_engine: FakeEngine
    ) -> None:
        engine_id = register(factory, settings, fake_engine("crash_on_go"))
        with pytest.raises(EngineCrashedError):
            analyse(factory, settings, engine_id, AnalysisRequest(fen=ITALIAN))
        with session_scope(factory) as session:
            error = get_engine(session, engine_id).last_error
        assert error and "failed twice" in error
        with engine_slot(settings, holder="worker job job_9"), pytest.raises(EngineBusyError):
            analyse(factory, settings, engine_id, AnalysisRequest(fen=ITALIAN))
        with session_scope(factory) as session:
            assert get_engine(session, engine_id).last_error == error


# ------------------------------------------------------------------ jobs


def run_check(
    factory: Factory, settings: Settings, engine_id: str, request: CheckRequest
) -> tuple[str, dict]:
    with session_scope(factory) as session:
        job_id = queue_check(session, engine_id, request)
    status = run_job_now(settings, job_id, log=lambda *_: None)
    with session_scope(factory) as session:
        job = get_job(session, job_id)
        assert job is not None
        result = json.loads(job.result_json) if job.result_json else {"reason": job.status_reason}
    return status, result


class TestChecks:
    def test_benchmark_is_stored(
        self, factory: Factory, settings: Settings, fake_engine: FakeEngine
    ) -> None:
        engine_id = register(factory, settings, fake_engine())
        status, result = run_check(
            factory, settings, engine_id, CheckRequest(kind="bench", nodes=20_000)
        )
        assert status == "completed"
        with session_scope(factory) as session:
            check = session.get(EngineCheckRecord, result["check_id"])
            assert check is not None
            stored = json.loads(check.result_json)
        assert check.kind == "bench"
        assert check.passed is None
        assert len(stored["positions"]) == 8
        assert stored["total_nodes"] == 8 * 20_000
        assert stored["nodes_per_second"] > 0
        assert set(stored["seconds_per_evaluation"]) == {"50000", "200000", "1000000"}
        assert stored["fingerprint"]["ownership"]

    def test_determinism_passes_for_a_deterministic_engine(
        self, factory: Factory, settings: Settings, fake_engine: FakeEngine
    ) -> None:
        engine_id = register(factory, settings, fake_engine())
        status, result = run_check(
            factory, settings, engine_id, CheckRequest(kind="determinism", repetitions=2)
        )
        assert status == "completed"
        assert result["passed"] is True
        assert result["summary"].startswith("Deterministic")

    def test_determinism_fails_for_a_noisy_engine(
        self, factory: Factory, settings: Settings, fake_engine: FakeEngine
    ) -> None:
        engine_id = register(factory, settings, fake_engine("noisy"))
        status, result = run_check(
            factory, settings, engine_id, CheckRequest(kind="determinism", repetitions=2)
        )
        assert status == "completed"
        assert result["passed"] is False
        assert result["summary"].startswith("Not deterministic")

    def test_a_time_profile_never_passes(
        self, factory: Factory, settings: Settings, fake_engine: FakeEngine
    ) -> None:
        engine_id = register(factory, settings, fake_engine())
        with session_scope(factory) as session:
            engine = get_engine(session, engine_id)
            profile_id = create_profile(
                session, settings, engine, ProfileSpec(name="t", limit_type="time", limit_value=50)
            ).id
        _, result = run_check(
            factory,
            settings,
            engine_id,
            CheckRequest(kind="determinism", profile_id=profile_id, repetitions=2),
        )
        assert result["passed"] is False
        assert "not reproducible in general" in result["summary"]

    def test_crashing_engine_fails_the_job_with_a_reason(
        self, factory: Factory, settings: Settings, fake_engine: FakeEngine
    ) -> None:
        engine_id = register(factory, settings, fake_engine("crash_on_go"))
        status, result = run_check(
            factory, settings, engine_id, CheckRequest(kind="bench", nodes=20_000)
        )
        assert status == "failed"
        assert "failed twice" in result["reason"]

    def test_changed_binary_fails_the_job(
        self, factory: Factory, settings: Settings, fake_engine: FakeEngine
    ) -> None:
        path = fake_engine()
        engine_id = register(factory, settings, path)
        path.write_text(path.read_text() + "# changed\n")
        status, result = run_check(
            factory, settings, engine_id, CheckRequest(kind="bench", nodes=20_000)
        )
        assert status == "failed"
        assert "Register the path again" in result["reason"]


def test_cli_register_profile_analyse_check_and_log(
    settings: Settings, fake_engine: FakeEngine, capsys: pytest.CaptureFixture[str]
) -> None:
    from mythlab.cli import main

    path = fake_engine()
    assert main(["engine", "register", str(path), "--name", "Fake"], settings) == 0
    engine_id = capsys.readouterr().out.split(" as ")[1].split()[0]
    assert main(["engine", "list"], settings) == 0
    assert engine_id in capsys.readouterr().out
    assert main(["engine", "profile", engine_id, "--name", "t", "--movetime", "100"], settings) == 0
    assert "machine load" in capsys.readouterr().err
    assert (
        main(
            ["engine", "profile", engine_id, "--name", "x", "--nodes", "5000", "--depth", "3"],
            settings,
        )
        == 1
    )
    assert main(["engine", "analyse", engine_id, ITALIAN, "--multipv", "2"], settings) == 0
    out = capsys.readouterr().out
    assert "1. " in out and "2. " in out
    assert main(["engine", "bench", engine_id, "--nodes", "20000", "--now"], settings) == 0
    assert "nodes per second" in capsys.readouterr().out
    assert main(["engine", "check", engine_id, "--repeat", "2", "--now"], settings) == 0
    assert "Deterministic" in capsys.readouterr().out
    assert main(["engine", "log", engine_id, "--lines", "3"], settings) == 0
    assert "stopped pid=" in capsys.readouterr().out
    assert main(["engine", "retire", engine_id], settings) == 1
    assert main(["engine", "retire", engine_id, "--yes"], settings) == 0

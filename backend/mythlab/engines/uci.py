# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""One UCI engine process: start, configure, analyse, restart, clean up.

Design notes:

* **Fresh state per evaluation.** Every call passes a new ``game`` token to
  python-chess, which makes it send ``ucinewgame``. Stockfish clears its hash
  table and search history on ``ucinewgame``, so an evaluation never depends on
  what was analysed before it. Without this, the same position at the same
  node count can return a different score depending on the order of work.
* **Own process group.** The engine starts in a new process group, so a Ctrl+C
  in the terminal reaches the worker (which finishes its current unit) but not
  the engine (which would otherwise die mid-search). The session is therefore
  responsible for stopping the engine: ``close()`` runs in ``finally`` blocks,
  asks politely with ``quit``, then terminates, then kills.
* **No orphans after a hard kill.** If the Python process is killed outright,
  the engine's standard input closes. UCI engines, Stockfish included, treat
  end of input as ``quit`` and exit.
* **Hang protection.** Every search carries a wall-clock cap. python-chess
  waits at most the cap plus a grace period for ``bestmove``; an engine that
  stops responding is killed and restarted.
* **Crash restart.** If the engine dies or hangs during a search, the session
  logs it, starts a new process with the same options and retries the search
  once. A second failure is reported, with the end of the log.
"""

from __future__ import annotations

import concurrent.futures
import contextlib
import logging
import os
import signal
import threading
import time
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

import chess
import chess.engine
import psutil

from mythlab.engines.logs import engine_logging

OptionValue = str | int | bool
LimitType = Literal["nodes", "depth", "time"]

START_TIMEOUT_SECONDS = 15.0
GRACE_SECONDS = 10.0
QUIT_TIMEOUT_SECONDS = 3.0
PV_PLIES = 12


class EngineStartError(RuntimeError):
    """The program could not be started or did not complete the UCI handshake."""


class EngineCrashedError(RuntimeError):
    """The engine failed twice in a row while searching."""


@dataclass(frozen=True)
class SearchLimit:
    """A search limit plus the wall-clock safety cap.

    ``kind``/``value``: nodes (count), depth (plies) or time (milliseconds).
    ``cap_seconds`` only guards against a hanging engine; for node and depth
    limits it is set far above the expected search time, and a result stopped
    by it is flagged as not reproducible.
    """

    kind: LimitType
    value: int
    cap_seconds: float

    def to_chess(self) -> chess.engine.Limit:
        if self.kind == "nodes":
            return chess.engine.Limit(nodes=self.value, time=self.cap_seconds)
        if self.kind == "depth":
            return chess.engine.Limit(depth=self.value, time=self.cap_seconds)
        return chess.engine.Limit(time=min(self.value / 1000, self.cap_seconds))


@dataclass
class SessionStats:
    starts: int = 0
    restarts: int = 0
    peak_rss_mb: float = 0.0
    exit_codes: list[int | None] = field(default_factory=list)


def _score_fields(info: Mapping[str, Any], turn: chess.Color) -> dict[str, Any]:
    pov = info.get("score")
    out: dict[str, Any] = {
        "score_cp": None,
        "score_mate": None,
        "white_cp": None,
        "white_mate": None,
        "wdl": None,
        "wdl_source": None,
        "expected_score": None,
    }
    if pov is None:
        return out
    mover = pov.pov(turn)
    white = pov.white()
    out["score_cp"] = mover.score()
    out["score_mate"] = mover.mate()
    out["white_cp"] = white.score()
    out["white_mate"] = white.mate()
    wdl_info = info.get("wdl")
    if wdl_info is not None:
        wdl = wdl_info.pov(turn)
        out["wdl_source"] = "engine"
    else:
        # python-chess's model of Stockfish's win rate; labelled so it is never
        # mistaken for the engine's own WDL output.
        wdl = mover.wdl(model="sf", ply=30)
        out["wdl_source"] = "model_sf"
    out["wdl"] = [wdl.wins, wdl.draws, wdl.losses]
    out["expected_score"] = round(wdl.expectation(), 4)
    return out


def info_to_line(info: Mapping[str, Any], board: chess.Board, rank: int) -> dict[str, Any]:
    """Convert one python-chess info dict into a plain, JSON-ready line."""
    pv: list[chess.Move] = list(info.get("pv") or [])[:PV_PLIES]
    san: list[str] = []
    probe = board.copy(stack=False)
    for move in pv:
        if move not in probe.legal_moves:
            break
        san.append(probe.san(move))
        probe.push(move)
    time_s = info.get("time")
    return {
        "multipv": rank,
        **_score_fields(info, board.turn),
        "depth": info.get("depth"),
        "seldepth": info.get("seldepth"),
        "nodes": info.get("nodes"),
        "nps": info.get("nps"),
        "time_ms": round(time_s * 1000) if time_s is not None else None,
        "best_move": pv[0].uci() if pv else None,
        "pv_uci": [m.uci() for m in pv[: len(san)]],
        "pv_san": san,
    }


class EngineSession:
    """A running engine. Use as a context manager so it is always stopped."""

    def __init__(
        self,
        path: Path,
        options: Mapping[str, OptionValue] | None = None,
        *,
        log_file: Path | None = None,
        start_timeout: float = START_TIMEOUT_SECONDS,
    ) -> None:
        self.path = path
        self.requested_options: dict[str, OptionValue] = dict(options or {})
        self.sent_options: dict[str, OptionValue] = {}
        self.log_file = log_file
        self.start_timeout = start_timeout
        self.stats = SessionStats()
        self.engine: chess.engine.SimpleEngine | None = None
        self.pid: int | None = None
        self._log_cm: Any = None
        self.log: logging.Logger = logging.getLogger("mythlab.engines")

    # ------------------------------------------------------------- lifecycle

    def __enter__(self) -> EngineSession:
        self._log_cm = engine_logging(self.log_file)
        self.log = self._log_cm.__enter__()
        try:
            self.start()
        except BaseException:
            self._log_cm.__exit__(None, None, None)
            raise
        return self

    def __exit__(self, *exc: object) -> None:
        try:
            self.close()
        finally:
            if self._log_cm is not None:
                self._log_cm.__exit__(None, None, None)

    @property
    def id(self) -> dict[str, str]:
        return dict(self.engine.id) if self.engine else {}

    @property
    def options(self) -> Mapping[str, chess.engine.Option]:
        return self.engine.options if self.engine else {}

    def start(self) -> None:
        self.log.info("starting %s", self.path)
        before = _child_pids()
        try:
            engine = chess.engine.SimpleEngine.popen_uci(
                str(self.path), timeout=self.start_timeout, setpgrp=True
            )
        except (OSError, chess.engine.EngineError, TimeoutError) as exc:
            reason = (
                f"it did not complete the UCI handshake within {self.start_timeout:g} s"
                if isinstance(exc, TimeoutError)
                else str(exc) or type(exc).__name__
            )
            self.log.error("start failed: %s", reason)
            _collect_new_children(before)
            raise EngineStartError(
                f"Could not start {self.path} as a UCI engine: {reason}."
            ) from exc
        self.engine = engine
        self.pid = engine.transport.get_pid()
        self.stats.starts += 1
        try:
            self.sent_options = self._configure(engine)
        except BaseException:
            self.close()
            raise
        self.log.info(
            "started pid=%s id=%s options=%s", self.pid, dict(engine.id), self.sent_options
        )
        self.sample_memory()

    def _configure(self, engine: chess.engine.SimpleEngine) -> dict[str, OptionValue]:
        options = dict(self.requested_options)
        if "UCI_ShowWDL" in engine.options and "UCI_ShowWDL" not in options:
            options["UCI_ShowWDL"] = True
        unknown = [name for name in options if name not in engine.options]
        if unknown:
            raise EngineStartError(
                f"The engine does not offer the option(s): {', '.join(unknown)}."
            )
        if options:
            engine.configure(options)
        return options

    def _kill_group(self, sig: int) -> None:
        if self.pid is None:
            return
        with contextlib.suppress(ProcessLookupError, PermissionError):
            if hasattr(os, "killpg"):
                os.killpg(self.pid, sig)
            else:  # pragma: no cover - Windows
                os.kill(self.pid, sig)

    @contextlib.contextmanager
    def _watchdog(self, seconds: float, what: str) -> Iterator[threading.Event]:
        """Kill the engine if ``what`` takes longer than ``seconds``.

        python-chess is never asked to time out a command itself: after its own
        timeout cancels a command, a later ``connection_lost`` fails inside
        python-chess and the exit code is never recorded, which leaves its
        event-loop thread running forever. Killing the process instead makes
        python-chess see an ordinary engine termination, which it handles.
        """
        fired = threading.Event()

        def expire() -> None:
            fired.set()
            self.log.error(
                "engine pid=%s did not finish %s within %.1f s; killing it", self.pid, what, seconds
            )
            self._kill_group(getattr(signal, "SIGKILL", signal.SIGTERM))

        timer = threading.Timer(seconds, expire)
        timer.daemon = True
        timer.start()
        try:
            yield fired
        finally:
            timer.cancel()

    def close(self, *, polite: bool = True) -> None:
        """Stop the engine and confirm that its process has exited. Never raises.

        ``polite`` sends ``quit`` first; it is skipped for an engine that has
        just crashed or hung, because a command to an unresponsive engine only
        adds a delay.
        """
        engine = self.engine
        if engine is None:
            return
        self.engine = None
        pid = self.pid
        if polite:
            with self._watchdog(QUIT_TIMEOUT_SECONDS, "quit"):
                try:
                    engine.quit()
                except Exception as exc:
                    self.log.warning("quit failed (%s); stopping the process", exc)
        else:
            self._kill_group(getattr(signal, "SIGKILL", signal.SIGTERM))
        code = self._wait_for_exit(engine, pid)
        # Ends python-chess's background event loop.
        with contextlib.suppress(Exception):
            engine.close()
        self.stats.exit_codes.append(code)
        self.log.info("stopped pid=%s exit=%s", pid, code)

    def _wait_for_exit(self, engine: chess.engine.SimpleEngine, pid: int | None) -> int | None:
        """Wait for python-chess to report the exit code, escalating TERM then KILL.

        The process is never reaped here (no ``waitpid``): python-chess's event
        loop owns the child, and reaping it behind the loop's back would leave
        the loop waiting forever. Signals go to the engine's process group, so
        helper processes an engine may start are stopped as well.
        """
        for sig in (None, signal.SIGTERM, getattr(signal, "SIGKILL", signal.SIGTERM)):
            if sig is not None:
                self.log.warning(
                    "engine pid=%s did not exit; sending %s", pid, signal.Signals(sig).name
                )
                self._kill_group(sig)
            try:
                return engine.returncode.result(timeout=QUIT_TIMEOUT_SECONDS)
            except concurrent.futures.TimeoutError:
                continue
            except Exception:  # the future can end with an error if the loop failed
                return None
        self.log.error("could not confirm that engine pid=%s exited", pid)
        return None

    def restart(self, reason: str) -> None:
        self.log.warning("restarting engine: %s", reason)
        self.close(polite=False)
        self.stats.restarts += 1
        self.start()

    def sample_memory(self) -> float:
        if self.pid is None:
            return 0.0
        try:
            rss = psutil.Process(self.pid).memory_info().rss / 1024**2
        except psutil.Error:
            return 0.0
        self.stats.peak_rss_mb = max(self.stats.peak_rss_mb, rss)
        return rss

    # ------------------------------------------------------------- search

    def analyse(self, board: chess.Board, limit: SearchLimit, multipv: int = 1) -> dict[str, Any]:
        """Search ``board`` with a cleared hash; retry once after a crash or hang."""
        try:
            return self._analyse_once(board, limit, multipv)
        except (chess.engine.EngineTerminatedError, chess.engine.EngineError, TimeoutError) as exc:
            reason = f"{type(exc).__name__}: {exc}" if str(exc) else type(exc).__name__
            self.log.error("search failed: %s", reason)
            try:
                self.restart(reason)
                return self._analyse_once(board, limit, multipv)
            except (
                chess.engine.EngineTerminatedError,
                chess.engine.EngineError,
                TimeoutError,
                EngineStartError,
            ) as again:
                self.log.error("search failed again after restart: %s", again)
                self.close(polite=False)
                raise EngineCrashedError(
                    f"The engine failed twice while searching ({reason}). See the engine log."
                ) from again

    def _analyse_once(self, board: chess.Board, limit: SearchLimit, multipv: int) -> dict[str, Any]:
        if self.engine is None:
            raise chess.engine.EngineTerminatedError("engine is not running")
        budget = (limit.value / 1000 if limit.kind == "time" else limit.cap_seconds) + GRACE_SECONDS
        started = time.monotonic()
        self.engine.timeout = None  # see _watchdog
        try:
            with self._watchdog(budget, "the search") as fired:
                try:
                    infos = self.engine.analyse(
                        board, limit.to_chess(), multipv=multipv, game=object()
                    )
                except chess.engine.EngineTerminatedError:
                    if fired.is_set():
                        raise TimeoutError(f"no answer within {budget:.1f} s") from None
                    raise
        finally:
            if self.engine is not None:
                self.engine.timeout = self.start_timeout
        wall = time.monotonic() - started
        self.sample_memory()
        lines = [info_to_line(info, board, rank) for rank, info in enumerate(infos, start=1)]
        return {
            "lines": lines,
            "wall_ms": round(wall * 1000),
            "stopped_by": _stopped_by(limit, lines, wall),
        }


def _child_pids() -> set[int]:
    try:
        return {child.pid for child in psutil.Process().children()}
    except psutil.Error:
        return set()


def _collect_new_children(before: set[int]) -> None:
    """Stop and reap processes left by a failed start.

    When the handshake fails, python-chess closes the process but its event
    loop ends before collecting the exit status, leaving a zombie. Nothing
    owns that child any more, so collecting it here is safe. Callers hold the
    engine slot, so no other engine is starting at the same time.
    """
    for pid in _child_pids() - before:
        with contextlib.suppress(OSError):
            if hasattr(os, "killpg"):
                os.killpg(pid, getattr(signal, "SIGKILL", signal.SIGTERM))
        with contextlib.suppress(ChildProcessError, OSError):
            deadline = time.monotonic() + QUIT_TIMEOUT_SECONDS
            while time.monotonic() < deadline:
                done, _ = os.waitpid(pid, os.WNOHANG)
                if done:
                    break
                time.sleep(0.02)


def _stopped_by(limit: SearchLimit, lines: list[dict[str, Any]], wall: float) -> str:
    """Which limit ended the search: the requested one, or the safety cap."""
    if limit.kind == "time" or not lines:
        return "limit"
    top = lines[0]
    if (
        limit.kind == "nodes"
        and (top["nodes"] or 0) < limit.value
        and wall >= limit.cap_seconds * 0.9
    ):
        return "time_cap"
    if (
        limit.kind == "depth"
        and (top["depth"] or 0) < limit.value
        and wall >= limit.cap_seconds * 0.9
    ):
        return "time_cap"
    return "limit"


def probe(path: Path, *, timeout: float = START_TIMEOUT_SECONDS) -> dict[str, Any]:
    """Start the program, read its UCI identity and options, stop it."""
    with EngineSession(path, start_timeout=timeout) as session:
        return {
            "id_name": session.id.get("name", ""),
            "id_author": session.id.get("author", ""),
            "options": {name: option_to_dict(opt) for name, opt in session.options.items()},
        }


def option_to_dict(option: chess.engine.Option) -> dict[str, Any]:
    return {
        "type": option.type,
        "default": option.default,
        "min": option.min,
        "max": option.max,
        "var": list(option.var) if option.var else [],
    }

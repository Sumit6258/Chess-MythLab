# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Optional: check each solving move with a local engine profile.

For every position where the solver moves, the engine searches with the
profile's limit (capped, see ``capped_limit``). The stored move passes when it
is the engine's best move, when it is the last move and gives checkmate, or
when the engine rates it within ``tolerance`` expected score of its own best
move (found by searching the position after the stored move). Otherwise the
puzzle is rejected as ``engine_prefers_other`` and the next candidate takes
its place.

This is a second opinion at the lab's own search limits, not a replacement
for Lichess's verification: a weaker search can miss deep tactics, which is
why the tolerance is generous and the check is optional.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

import chess
from sqlalchemy.orm import Session, sessionmaker

from mythlab.config import Settings
from mythlab.database import session_scope
from mythlab.engines.logs import log_path
from mythlab.engines.profiles import engine_options_for, get_profile
from mythlab.engines.registry import get_engine, verify_binary
from mythlab.engines.slot import engine_slot
from mythlab.engines.uci import EngineSession, SearchLimit
from mythlab.puzzles.validate import CheckedPuzzle

MAX_NODES = 2_000_000
MAX_DEPTH = 22
MAX_TIME_MS = 2000
CAP_SECONDS = 15.0
TOLERANCE = 0.08


def capped_limit(kind: str, value: int) -> SearchLimit:
    """The profile's limit, capped so 3,000 puzzles stay a bounded job."""
    if kind == "nodes":
        return SearchLimit("nodes", min(value, MAX_NODES), CAP_SECONDS)
    if kind == "depth":
        return SearchLimit("depth", min(value, MAX_DEPTH), CAP_SECONDS)
    return SearchLimit("time", min(value, MAX_TIME_MS), CAP_SECONDS)


class EngineChecker:
    def __init__(
        self, engine: EngineSession, limit: SearchLimit, tolerance: float = TOLERANCE
    ) -> None:
        self.engine = engine
        self.limit = limit
        self.tolerance = tolerance
        self.positions = 0

    def _score(self, board: chess.Board) -> float | None:
        """Expected score for the side to move, from the engine's best line."""
        if board.is_checkmate():
            return 0.0
        if board.is_game_over(claim_draw=False):
            return 0.5
        result = self.engine.analyse(board, self.limit, 1)
        self.positions += 1
        lines = result["lines"]
        value = lines[0].get("expected_score") if lines else None
        return float(value) if value is not None else None

    def __call__(self, checked: CheckedPuzzle) -> str | None:
        puzzle = checked.puzzle
        board = chess.Board(puzzle.fen)
        board.push(chess.Move.from_uci(puzzle.moves[0]))
        for index in range(1, len(puzzle.moves), 2):
            expected = chess.Move.from_uci(puzzle.moves[index])
            last = index == len(puzzle.moves) - 1
            after = board.copy(stack=False)
            after.push(expected)
            if not (last and after.is_checkmate()):
                result = self.engine.analyse(board, self.limit, 1)
                self.positions += 1
                lines = result["lines"]
                best = lines[0].get("best_move") if lines else None
                if best != expected.uci():
                    best_score = lines[0].get("expected_score") if lines else None
                    reply = self._score(after)
                    if best_score is None or reply is None:
                        return "engine_no_score"
                    if float(best_score) - (1.0 - reply) > self.tolerance:
                        return "engine_prefers_other"
            board.push(expected)
            if index + 1 < len(puzzle.moves):
                board.push(chess.Move.from_uci(puzzle.moves[index + 1]))
        return None


@contextmanager
def open_checker(
    factory: sessionmaker[Session], settings: Settings, engine_id: str, profile_id: str | None
) -> Iterator[tuple[EngineChecker, str]]:
    """An engine checker for a registered engine and profile, holding the engine slot."""
    with session_scope(factory) as session:
        engine = get_engine(session, engine_id)
        path = verify_binary(session, engine)
        profile = get_profile(session, engine, profile_id)
        options = engine_options_for(profile, engine)
        limit = capped_limit(profile.limit_type, int(profile.limit_value))
        label = (
            f"{engine.display_name}, profile {profile.name} ({limit.kind} {limit.value}), "
            f"tolerance {TOLERANCE}"
        )
    with (
        engine_slot(settings, holder="a puzzle engine check", wait_seconds=5.0),
        EngineSession(path, options, log_file=log_path(settings, engine_id)) as session_engine,
    ):
        yield EngineChecker(session_engine, limit), label

# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Reference move generation from the backend, for the browser rules of the public site.

The public static site plays chess in the browser (frontend/src/board/rules.ts,
built on chess.js) because it has no server. This module records what the
backend reports for a set of games and positions: the legal moves in UCI and
SAN, the FEN after each move, check, the clocks and the lab's position ID. It
writes them to frontend/src/board/parity.fixture.json; the frontend tests check
the browser rules against that file, and test_board_parity.py checks that the
file still matches the backend. Only those outputs are recorded: FEN problem
messages, PGN handling, game endings and draw claims are tested in the
frontend on their own terms.

Regenerate after changing backend rules:

    cd backend && python -m tests.board_parity
"""

from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any

import chess

from mythlab.chess.board_state import MoveError, replay
from mythlab.chess.positions import FenError

FIXTURE = Path(__file__).resolve().parents[2] / "frontend" / "src" / "board" / "parity.fixture.json"


def _error(exc: Exception) -> dict[str, Any]:
    if isinstance(exc, FenError):
        return {
            "type": "fen_error",
            "message": str(exc),
            "problems": [p.code for p in exc.problems],
        }
    if isinstance(exc, MoveError):
        return {"type": "move_error", "message": str(exc)}
    raise exc


def _state(start_fen: str, moves: list[str]) -> dict[str, Any]:
    try:
        result = replay(start_fen, moves)
    except (FenError, MoveError) as exc:
        return {"start_fen": start_fen, "moves": moves, "error": _error(exc)}
    state = result.state
    assert state is not None
    return {
        "start_fen": start_fen,
        "moves": moves,
        "expect": {
            "start_fen": result.start_fen,
            "played": [[m.uci, m.san, m.fen_after] for m in result.moves],
            "fen": state.fen,
            "position_id": state.position_id,
            "turn": state.turn,
            "fullmove_number": state.fullmove_number,
            "halfmove_clock": state.halfmove_clock,
            "in_check": state.in_check,
            "check_square": state.check_square,
            "legal": sorted(f"{m.uci} {m.san}" for m in state.legal_moves),
        },
    }


def _random_games(count: int, seed: int) -> list[tuple[str, list[str]]]:
    rng = random.Random(seed)
    cases: list[tuple[str, list[str]]] = []
    for _ in range(count):
        board = chess.Board()
        moves: list[str] = []
        for _ in range(rng.randint(20, 140)):
            legal = list(board.legal_moves)
            if not legal or board.is_game_over():
                break
            # Prefer captures and checks a little, so endgames and promotions appear.
            weighted = [m for m in legal if board.is_capture(m) or board.gives_check(m)] or legal
            move = rng.choice(weighted if rng.random() < 0.4 else legal)
            board.push(move)
            moves.append(move.uci())
        cases.append((chess.STARTING_FEN, moves[: len(moves) // 2]))
        cases.append((chess.STARTING_FEN, moves))
    return cases


SHUFFLE = ["g1f3", "g8f6", "f3g1", "f6g8"]

STATE_CASES: list[tuple[str, list[str]]] = [
    (chess.STARTING_FEN, []),
    (chess.STARTING_FEN, ["e2e4", "e7e5", "g1f3", "b8c6", "f1c4", "f8c5", "e1g1", "g8f6"]),
    # Queenside castling for both sides.
    (
        chess.STARTING_FEN,
        ["d2d4", "d7d5", "b1c3", "b8c6", "c1f4", "c8f5", "d1d2", "d8d7", "e1c1", "e8c8"],
    ),
    # En passant available, then taken.
    (chess.STARTING_FEN, ["e2e4", "a7a6", "e4e5", "d7d5"]),
    (chess.STARTING_FEN, ["e2e4", "a7a6", "e4e5", "d7d5", "e5d6"]),
    # A double push next to a pinned pawn: en passant would be illegal, so it is not shown.
    ("4k3/8/8/8/1p6/8/2P5/4K2b w - - 0 1", ["c2c4"]),
    ("8/8/8/KPp4r/8/8/8/4k3 w - c6 0 1", []),
    # Promotions, including under-promotion with check.
    ("8/P7/8/8/8/8/8/k6K w - - 0 1", ["a7a8q"]),
    ("8/P7/8/8/8/8/8/1k5K w - - 0 1", ["a7a8n"]),
    ("4k3/1P6/8/8/8/8/8/4K3 w - - 0 1", ["b7b8r"]),
    # Checkmate, stalemate and moves after the end.
    (chess.STARTING_FEN, ["f2f3", "e7e5", "g2g4", "d8h4"]),
    (chess.STARTING_FEN, ["f2f3", "e7e5", "g2g4", "d8h4", "a2a3"]),
    ("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1", []),
    # Few pieces left.
    ("8/8/8/4k3/8/8/8/4K3 w - - 0 1", []),
    ("8/8/8/4k3/8/8/8/2B1K3 w - - 0 1", []),
    ("8/8/8/4k3/8/8/8/1N2K3 w - - 0 1", []),
    ("8/8/8/2n1k3/8/8/8/1N2K3 w - - 0 1", []),
    ("8/8/8/3bk3/8/8/8/2B1K3 w - - 0 1", []),
    ("8/8/8/4kb2/8/8/8/2B1K3 w - - 0 1", []),
    ("8/8/8/4k3/8/8/8/NN2K3 w - - 0 1", []),
    ("8/8/8/4k3/8/8/8/2BBK3 w - - 0 1", []),
    ("8/8/8/4kq2/8/8/8/1N2K3 w - - 0 1", []),
    # Repeated positions, up to five times.
    (chess.STARTING_FEN, SHUFFLE + SHUFFLE[:3]),
    (chess.STARTING_FEN, SHUFFLE * 2),
    (chess.STARTING_FEN, SHUFFLE * 4),
    (chess.STARTING_FEN, SHUFFLE * 4 + ["e2e4"]),
    # Fifty and seventy-five moves.
    ("8/8/8/4k3/8/8/4P3/R3K3 w - - 99 80", []),
    ("8/8/8/4k3/8/8/4P3/R3K3 w - - 99 80", ["a1a2"]),
    ("8/8/8/4k3/8/8/4P3/R3K3 w - - 149 120", ["a1a2"]),
    ("8/8/8/4k3/8/8/4P3/R3K3 w - - 149 120", ["e2e3"]),
    # FEN input with fields left out or extra spaces.
    ("8/8/8/8/8/8/8/K6k w - -", []),
    ("8/8/8/8/8/8/8/K6k", []),
    ("rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq e6 0 2", []),
    ("rnbqkbn1/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQq - 0 1", []),
    ("  rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR   w KQkq - 0 1 ", []),
    # Move errors.
    (chess.STARTING_FEN, ["e2e5"]),
    (chess.STARTING_FEN, ["e2e4", "zz"]),
    *_random_games(8, seed=20261219),
]


def build_fixture() -> dict[str, Any]:
    return {
        "generated_by": "backend/tests/board_parity.py",
        "python_chess": chess.__version__,
        "states": [_state(fen, moves) for fen, moves in STATE_CASES],
    }


def render() -> str:
    return json.dumps(build_fixture(), indent=1, sort_keys=True) + "\n"


if __name__ == "__main__":
    FIXTURE.write_text(render(), encoding="utf-8")
    print(f"Wrote {FIXTURE}")

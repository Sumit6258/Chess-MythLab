# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Rules checks for every puzzle solution, with python-chess.

A puzzle passes when its starting position is legal, every move of the line
is legal in turn, the game does not end before the line does, and the themes
agree with the line: a puzzle tagged ``mate`` ends in checkmate, and
``mateInN`` has exactly N moves by the solver. This confirms the solution can
be played as stored; whether each solving move is the only good one is what
the optional engine check (``engine_check``) looks at.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import chess

from mythlab.puzzles.lichess import LichessPuzzle

MATE_IN = re.compile(r"^mateIn(\d)$")
MAX_PLIES = 20


@dataclass(frozen=True, slots=True)
class CheckedPuzzle:
    """A puzzle that passed, with the facts the selection needs."""

    puzzle: LichessPuzzle
    start_key: str  # the position the solver sees, for duplicate detection
    solver_moves: int
    ends_in_mate: bool


def position_key(board: chess.Board) -> str:
    """Placement, side to move, castling and a capturable en passant square."""
    return " ".join(board.fen(en_passant="legal").split(" ")[:4])


def check_puzzle(puzzle: LichessPuzzle) -> CheckedPuzzle | str:  # noqa: PLR0911 - one reason per check
    """The checked puzzle, or the reason it fails."""
    if len(puzzle.moves) % 2 or len(puzzle.moves) > MAX_PLIES:
        return "line_length"
    try:
        board = chess.Board(puzzle.fen)
    except ValueError:
        return "bad_fen"
    if not board.is_valid():
        return "illegal_position"
    start_key = ""
    for index, text in enumerate(puzzle.moves):
        if board.is_game_over(claim_draw=False):
            return "ends_early"
        move = chess.Move.from_uci(text)
        if move not in board.legal_moves:
            return "illegal_move"
        board.push(move)
        if index == 0:
            start_key = position_key(board)
    mate = board.is_checkmate()
    themes = set(puzzle.themes)
    if "mate" in themes and not mate:
        return "mate_theme_without_mate"
    solver_moves = len(puzzle.moves) // 2
    for theme in themes:
        found = MATE_IN.match(theme)
        if found and (not mate or int(found.group(1)) != solver_moves):
            return "mate_length_mismatch"
    return CheckedPuzzle(puzzle, start_key, solver_moves, mate)

# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Static exchange evaluation, the quiet-position test and quality scoring.

Experiments compare positions statically, so a pending tactic would swamp the
effect being measured. A position is **quiet** (test version 2) when the side
to move:

* is not in check,
* has no capture that wins material by static exchange, and
* has no promotion available.

Threats by the side *not* to move are deliberately not considered; that would
need a search, and the definition is versioned so it can be extended later.

Static exchange evaluation (SEE) answers: "if both sides keep capturing on one
square, each with its least valuable attacker, and either side may stop when
continuing would cost it, what is the material outcome?" The swap-list
algorithm plays the captures on a scratch board, so attackers hidden behind
other pieces (x-rays, such as a rook behind a rook) join the exchange as the
pieces in front leave.
"""

from __future__ import annotations

from dataclasses import dataclass

import chess

QUALITY_VERSION = 2
QUIET_VERSION = 2

SEE_VALUES: dict[chess.PieceType, int] = {
    chess.PAWN: 100,
    chess.KNIGHT: 320,
    chess.BISHOP: 330,
    chess.ROOK: 500,
    chess.QUEEN: 900,
    chess.KING: 20_000,
}


def _least_valuable_attacker(board: chess.Board, square: chess.Square) -> chess.Square | None:
    best: chess.Square | None = None
    best_value = 1 << 30
    for sq in board.attackers(board.turn, square):
        piece = board.piece_at(sq)
        if piece is not None and SEE_VALUES[piece.piece_type] < best_value:
            best, best_value = sq, SEE_VALUES[piece.piece_type]
    return best


def _capture(board: chess.Board, from_sq: chess.Square, to_sq: chess.Square) -> chess.Move:
    piece = board.piece_at(from_sq)
    promotes = (
        piece is not None and piece.piece_type == chess.PAWN and chess.square_rank(to_sq) in (0, 7)
    )
    return chess.Move(from_sq, to_sq, promotion=chess.QUEEN if promotes else None)


def static_exchange(board: chess.Board, move: chess.Move) -> int:
    """Material result in centipawns, for the side making ``move``, of the exchange it starts.

    Swap-list method: ``gains[d]`` is the material balance if the exchange
    stopped after capture ``d``. Walking back, each side picks the better of
    stopping or continuing: ``gains[d-1] = -max(-gains[d-1], gains[d])``.
    Pins are ignored (a documented simplification of version 2).
    """
    target = move.to_square
    if board.is_en_passant(move):
        victim_value = SEE_VALUES[chess.PAWN]
    else:
        victim = board.piece_at(target)
        if victim is None:
            return 0
        victim_value = SEE_VALUES[victim.piece_type]
    scratch = board.copy(stack=False)
    mover = scratch.piece_at(move.from_square)
    on_square = SEE_VALUES[
        chess.QUEEN if move.promotion else (mover.piece_type if mover else chess.PAWN)
    ]
    gains = [
        victim_value + (SEE_VALUES[chess.QUEEN] - SEE_VALUES[chess.PAWN] if move.promotion else 0)
    ]
    scratch.push(move)
    promotion_bonus = SEE_VALUES[chess.QUEEN] - SEE_VALUES[chess.PAWN]
    while (attacker := _least_valuable_attacker(scratch, target)) is not None:
        piece = scratch.piece_at(attacker)
        capture = _capture(scratch, attacker, target)
        # The capturer wins what stands on the square, plus a promotion if a pawn reaches the last rank.
        gains.append(on_square + (promotion_bonus if capture.promotion else 0) - gains[-1])
        on_square = SEE_VALUES[
            chess.QUEEN if capture.promotion else (piece.piece_type if piece else chess.PAWN)
        ]
        scratch.push(capture)
    for d in range(len(gains) - 1, 0, -1):
        gains[d - 1] = -max(-gains[d - 1], gains[d])
    return gains[0]


def winning_captures(board: chess.Board) -> list[chess.Move]:
    return [m for m in board.legal_moves if board.is_capture(m) and static_exchange(board, m) > 0]


def tactical_reasons(board: chess.Board) -> list[str]:
    """Why a position is not quiet; an empty list means quiet."""
    if board.is_check():
        return ["in_check"]
    reasons = []
    if winning_captures(board):
        reasons.append("winning_capture")
    if any(m.promotion for m in board.legal_moves):
        reasons.append("promotion_available")
    return reasons


def is_quiet(board: chess.Board) -> bool:
    return not tactical_reasons(board)


@dataclass(frozen=True, slots=True)
class QualityResult:
    score: float
    flags: list[str]


# Each penalty: (flag, amount). Kept as data so documentation and code agree.
PENALTIES: dict[str, float] = {
    "in_check": 0.3,
    "winning_capture": 0.3,
    "promotion_available": 0.2,
    "random_play": 0.4,
    "constructed": 0.1,
    "lopsided_material": 0.2,
    "tablebase_region": 0.1,
    "game_over": 0.5,
}


def assess_quality(
    board: chess.Board, *, origin: str, material_balance_cp: int, reasons: list[str]
) -> QualityResult:
    """Score a position from 0 to 1 as an experimental sample.

    Every penalty records a flag, so a low score is always explained. Scores do
    not remove positions; filters decide what an experiment uses.
    """
    flags = list(reasons)
    if origin == "random_legal":
        flags.append("random_play")
    if origin == "constructed":
        flags.append("constructed")
    if abs(material_balance_cp) >= 900:
        flags.append("lopsided_material")
    if chess.popcount(board.occupied) <= 5:
        flags.append("tablebase_region")
    if board.is_game_over(claim_draw=False):
        flags.append("game_over")
    score = 1.0 - sum(PENALTIES[f] for f in flags)
    return QualityResult(score=round(max(0.0, score), 3), flags=flags)

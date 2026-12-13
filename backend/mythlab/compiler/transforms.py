# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Arm transforms and the validity checks for constructed positions (methodology 3.1).

A unit is one real position plus its variants. A variant is kept only if it
passes every check the spec lists:

* ``legal``: python-chess finds the position valid (kings, pawn ranks,
  castling rights, check counts, side not to move not in check);
* ``side_not_to_move_not_in_check``: reported separately because it is the
  most common way a substitution goes wrong;
* ``no_hanging_substituted_piece``: no new piece can be won by the opponent
  with a static exchange (same exchange rules as the quiet test).

Rejections are returned with a reason code; the caller counts them, because a
high rejection rate is itself information.

Choices that need randomness (which bishop of a pair, which rim knight) use a
generator seeded from the spec seed and the position ID, so the same spec
always builds the same variants.
"""

from __future__ import annotations

import hashlib
import random
from collections.abc import Sequence
from dataclasses import dataclass, field

import chess

from mythlab.compiler.spec import RelocatePiece, ReplacePiece, Transform
from mythlab.position_foundry.quality import SEE_VALUES, static_exchange

RIM = chess.BB_FILE_A | chess.BB_FILE_H | chess.BB_RANK_1 | chess.BB_RANK_8
CENTRE = chess.SquareSet(
    chess.BB_RANK_3 | chess.BB_RANK_4 | chess.BB_RANK_5 | chess.BB_RANK_6
) & chess.SquareSet(chess.BB_FILE_C | chess.BB_FILE_D | chess.BB_FILE_E | chess.BB_FILE_F)

REASONS = (
    "not_applicable",
    "illegal",
    "side_not_to_move_in_check",
    "hanging_substituted_piece",
    "no_valid_square",
)


@dataclass
class Variant:
    board: chess.Board | None
    reason: str | None = None
    changed: dict[str, str] = field(default_factory=dict)  # square -> "B>N" or "N:a4>c3"


def unit_rng(seed: int, position_id: str, purpose: str) -> random.Random:
    digest = hashlib.sha256(f"{seed}:{position_id}:{purpose}".encode()).digest()
    return random.Random(int.from_bytes(digest[:8], "big"))  # noqa: S311 - reproducibility, not security


def bishop_pair_owner(board: chess.Board) -> chess.Color | None:
    """The one side that has bishops on both square colours; None if neither or both."""
    owners = [
        colour
        for colour in (chess.WHITE, chess.BLACK)
        if (board.pieces(chess.BISHOP, colour) & chess.SquareSet(chess.BB_LIGHT_SQUARES))
        and (board.pieces(chess.BISHOP, colour) & chess.SquareSet(chess.BB_DARK_SQUARES))
    ]
    return owners[0] if len(owners) == 1 else None


def rim_knights(board: chess.Board, colour: chess.Color) -> list[chess.Square]:
    return sorted(board.pieces(chess.KNIGHT, colour) & chess.SquareSet(RIM))


def _hanging(board: chess.Board, owner: chess.Color, squares: list[chess.Square]) -> bool:
    """Can the opponent win any of ``squares`` by a static exchange? Pins ignored, as in the quiet test."""
    scratch = board.copy(stack=False)
    scratch.turn = not owner
    for square in squares:
        attackers = [
            sq for sq in scratch.attackers(not owner, square) if scratch.piece_at(sq) is not None
        ]
        if not attackers:
            continue
        cheapest = min(
            attackers, key=lambda sq: SEE_VALUES[scratch.piece_type_at(sq) or chess.PAWN]
        )
        if static_exchange(scratch, chess.Move(cheapest, square)) > 0:
            return True
    return False


def check(
    board: chess.Board, checks: Sequence[str], owner: chess.Color, new_squares: list[chess.Square]
) -> str | None:
    status = board.status()
    if "side_not_to_move_not_in_check" in checks and status & chess.STATUS_OPPOSITE_CHECK:
        return "side_not_to_move_in_check"
    if "legal" in checks and status != chess.STATUS_VALID:
        return "illegal"
    if "no_hanging_substituted_piece" in checks and _hanging(board, owner, new_squares):
        return "hanging_substituted_piece"
    return None


def _replace(
    board: chess.Board, spec: ReplacePiece, owner: chess.Color, rng: random.Random
) -> Variant:
    bishops = sorted(board.pieces(chess.BISHOP, owner))
    if len(bishops) < 2:
        return Variant(None, "not_applicable")
    chosen = bishops if spec.select == "both" else [rng.choice(bishops)]
    variant = board.copy(stack=False)
    for square in chosen:
        variant.set_piece_at(square, chess.Piece(chess.KNIGHT, owner))
    return Variant(variant, None, {chess.square_name(sq): "B>N" for sq in chosen})


def _relocate(
    board: chess.Board, owner: chess.Color, rng: random.Random, checks: Sequence[str]
) -> Variant:
    knights = rim_knights(board, owner)
    if not knights:
        return Variant(None, "not_applicable")
    source = rng.choice(knights)
    empty = [sq for sq in CENTRE if board.piece_at(sq) is None]
    # Nearest first (Chebyshev distance), ties by square index: fully determined.
    empty.sort(key=lambda sq: (chess.square_distance(source, sq), sq))
    last_reason = "no_valid_square"
    for target in empty:
        variant = board.copy(stack=False)
        variant.remove_piece_at(source)
        variant.set_piece_at(target, chess.Piece(chess.KNIGHT, owner))
        reason = check(variant, checks, owner, [target])
        if reason is None:
            move = f"N:{chess.square_name(source)}>{chess.square_name(target)}"
            return Variant(variant, None, {chess.square_name(target): move})
        last_reason = reason
    return Variant(None, last_reason if empty else "no_valid_square")


def build_variant(
    board: chess.Board,
    transform: Transform,
    owner: chess.Color,
    *,
    seed: int,
    position_id: str,
    arm_id: str,
    checks: Sequence[str],
) -> Variant:
    rng = unit_rng(seed, position_id, arm_id)
    if isinstance(transform, ReplacePiece):
        variant = _replace(board, transform, owner, rng)
        if variant.board is None:
            return variant
        new_squares = [chess.parse_square(name) for name in variant.changed]
        reason = check(variant.board, checks, owner, new_squares)
        return Variant(None, reason) if reason else variant
    if isinstance(transform, RelocatePiece):
        return _relocate(board, owner, rng, checks)
    raise TypeError(f"unknown transform {transform!r}")

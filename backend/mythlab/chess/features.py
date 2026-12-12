# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Position feature extraction, version 1.

Every feature here has one written definition, matching
docs/research/EXPERIMENT_METHODOLOGY.md section 4. When a definition changes,
``FEATURE_VERSION`` increases, and datasets record the version they used.

All functions are pure: ``Board -> value``. That makes them easy to test,
including the key symmetry property: the features of a colour-swapped
position equal the original features with White and Black exchanged.

Implementation note: pawn structure is computed with python-chess bitboards
(64-bit integers, one bit per square). ``board.pieces_mask(PAWN, WHITE)`` is a
single integer; file and rank tests become bitwise ANDs instead of loops over
64 squares.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

import chess

FEATURE_VERSION = 1

PIECE_POINTS: dict[chess.PieceType, int] = {
    chess.PAWN: 1,
    chess.KNIGHT: 3,
    chess.BISHOP: 3,
    chess.ROOK: 5,
    chess.QUEEN: 9,
}
# Non-pawn material of both sides at the start: 2 * (2N + 2B + 2R + Q).
START_NON_PAWN_POINTS = 2 * (2 * 3 + 2 * 3 + 2 * 5 + 9)


@dataclass(frozen=True, slots=True)
class SideFeatures:
    pawns: int
    knights: int
    bishops: int
    rooks: int
    queens: int
    material_points: int
    bishop_pair: bool
    isolated_pawns: int
    doubled_pawns: int
    passed_pawns: int
    pawn_islands: int
    half_open_files: int
    mobility: int
    king_ring_attacked: int


@dataclass(frozen=True, slots=True)
class PositionFeatures:
    feature_version: int
    side_to_move: str
    in_check: bool
    material_signature: str
    material_balance_cp: int
    phase: float
    open_files: int
    half_open_files_one_side: int
    locked_pawn_pairs: int
    openness_index: float
    white: SideFeatures
    black: SideFeatures

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# ------------------------------------------------------------------ helpers


def _file_counts(pawns: chess.Bitboard) -> list[int]:
    return [chess.popcount(pawns & chess.BB_FILES[f]) for f in range(8)]


def _adjacent_files_mask(file_index: int) -> chess.Bitboard:
    mask = chess.BB_EMPTY
    if file_index > 0:
        mask |= chess.BB_FILES[file_index - 1]
    if file_index < 7:
        mask |= chess.BB_FILES[file_index + 1]
    return mask


def _ranks_ahead(square: chess.Square, colour: chess.Color) -> chess.Bitboard:
    """All squares on ranks strictly in front of ``square`` from ``colour``'s view."""
    rank = chess.square_rank(square)
    mask = chess.BB_EMPTY
    ahead = range(rank + 1, 8) if colour == chess.WHITE else range(rank)
    for r in ahead:
        mask |= chess.BB_RANKS[r]
    return mask


def _pawn_structure(board: chess.Board, colour: chess.Color) -> tuple[int, int, int, int]:
    own = board.pieces_mask(chess.PAWN, colour)
    enemy = board.pieces_mask(chess.PAWN, not colour)
    counts = _file_counts(own)

    doubled = sum(max(0, c - 1) for c in counts)

    isolated = 0
    passed = 0
    for square in chess.scan_forward(own):
        f = chess.square_file(square)
        if not own & _adjacent_files_mask(f):
            isolated += 1
        front_span = (chess.BB_FILES[f] | _adjacent_files_mask(f)) & _ranks_ahead(square, colour)
        if not enemy & front_span:
            passed += 1

    islands = 0
    previous_occupied = False
    for c in counts:
        occupied = c > 0
        if occupied and not previous_occupied:
            islands += 1
        previous_occupied = occupied
    return isolated, doubled, passed, islands


def _mobility(board: chess.Board, colour: chess.Color) -> int:
    """Pseudo-legal move count for ``colour``.

    For the side not to move, the turn is flipped on a copy (a "null move").
    The en passant square is cleared because it only ever belongs to the side
    to move. Pseudo-legal moves are used for both sides so the measure is
    symmetric and cheap; it ignores pins, which is a documented simplification.
    """
    if board.turn == colour:
        return board.pseudo_legal_moves.count()
    flipped = board.copy(stack=False)
    flipped.turn = colour
    flipped.ep_square = None
    return flipped.pseudo_legal_moves.count()


def _king_ring_attacked(board: chess.Board, colour: chess.Color) -> int:
    """Number of squares in the king's 3x3 zone attacked by the opponent."""
    king = board.king(colour)
    if king is None:
        return 0
    ring = chess.BB_KING_ATTACKS[king] | chess.BB_SQUARES[king]
    return sum(1 for sq in chess.scan_forward(ring) if board.is_attacked_by(not colour, sq))


def _side(board: chess.Board, colour: chess.Color) -> SideFeatures:
    counts = {pt: chess.popcount(board.pieces_mask(pt, colour)) for pt in PIECE_POINTS}
    bishops = board.pieces_mask(chess.BISHOP, colour)
    isolated, doubled, passed, islands = _pawn_structure(board, colour)
    own_files = _file_counts(board.pieces_mask(chess.PAWN, colour))
    enemy_files = _file_counts(board.pieces_mask(chess.PAWN, not colour))
    return SideFeatures(
        pawns=counts[chess.PAWN],
        knights=counts[chess.KNIGHT],
        bishops=counts[chess.BISHOP],
        rooks=counts[chess.ROOK],
        queens=counts[chess.QUEEN],
        material_points=sum(PIECE_POINTS[pt] * n for pt, n in counts.items()),
        bishop_pair=bool(bishops & chess.BB_LIGHT_SQUARES)
        and bool(bishops & chess.BB_DARK_SQUARES),
        isolated_pawns=isolated,
        doubled_pawns=doubled,
        passed_pawns=passed,
        pawn_islands=islands,
        half_open_files=sum(
            1 for o, e in zip(own_files, enemy_files, strict=True) if o == 0 and e > 0
        ),
        mobility=_mobility(board, colour),
        king_ring_attacked=_king_ring_attacked(board, colour),
    )


def material_signature(board: chess.Board) -> str:
    """Canonical material string, White first, e.g. ``KQRRBBNNPPPPPPPP-KQRRBBNNPPPPPPPP``."""
    parts = []
    for colour in (chess.WHITE, chess.BLACK):
        s = "K"
        for pt in (chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT, chess.PAWN):
            s += chess.piece_symbol(pt).upper() * chess.popcount(board.pieces_mask(pt, colour))
        parts.append(s)
    return "-".join(parts)


def openness_index(
    pawns_total: int, open_files: int, half_open_one_side: int, locked: int
) -> float:
    """O = 0.5(1 - P/16) + 0.3(F_open + 0.5 F_half)/8 + 0.2(1 - L/8), clamped to [0, 1]."""
    value = (
        0.5 * (1 - pawns_total / 16)
        + 0.3 * (open_files + 0.5 * half_open_one_side) / 8
        + 0.2 * (1 - min(locked, 8) / 8)
    )
    return round(min(1.0, max(0.0, value)), 4)


# ------------------------------------------------------------------ public API


def extract_features(board: chess.Board) -> PositionFeatures:
    white = _side(board, chess.WHITE)
    black = _side(board, chess.BLACK)

    white_pawns = board.pieces_mask(chess.PAWN, chess.WHITE)
    black_pawns = board.pieces_mask(chess.PAWN, chess.BLACK)
    w_files = _file_counts(white_pawns)
    b_files = _file_counts(black_pawns)
    open_files = sum(1 for w, b in zip(w_files, b_files, strict=True) if w == 0 and b == 0)
    half_one_side = sum(1 for w, b in zip(w_files, b_files, strict=True) if (w == 0) != (b == 0))
    # A locked pair: a white pawn with a black pawn directly in front of it.
    locked = chess.popcount((white_pawns << 8) & black_pawns & chess.BB_ALL)

    non_pawn = (white.material_points - white.pawns) + (black.material_points - black.pawns)
    phase = round(min(1.0, non_pawn / START_NON_PAWN_POINTS), 4)

    return PositionFeatures(
        feature_version=FEATURE_VERSION,
        side_to_move="white" if board.turn == chess.WHITE else "black",
        in_check=board.is_check(),
        material_signature=material_signature(board),
        material_balance_cp=(white.material_points - black.material_points) * 100,
        phase=phase,
        open_files=open_files,
        half_open_files_one_side=half_one_side,
        locked_pawn_pairs=locked,
        openness_index=openness_index(white.pawns + black.pawns, open_files, half_one_side, locked),
        white=white,
        black=black,
    )

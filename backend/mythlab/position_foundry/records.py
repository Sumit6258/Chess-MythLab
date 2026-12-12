# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""The position record: one row of a position dataset.

The schema is flat (no nested structs), so filters in the browser and in
experiments are simple column comparisons, and it is declared explicitly so
that every Parquet part has identical column types even when a column happens
to be entirely null in one part. Bitboards are stored as 96 packed bytes
(12 piece bitboards x 8 bytes) for fast loading by MythNet later.
"""

from __future__ import annotations

import struct
from typing import Any, Final

import chess
import polars as pl

from mythlab.chess.features import FEATURE_VERSION, extract_features
from mythlab.chess.positions import position_id
from mythlab.position_foundry.quality import QUALITY_VERSION, assess_quality, tactical_reasons

ORIGINS: Final = ("game_derived", "constructed", "random_legal", "imported_fen")
SCHEMA_VERSION: Final = 1

# Order of the 12 bitboards: White P N B R Q K, then Black P N B R Q K.
BITBOARD_ORDER: Final = [(c, pt) for c in (chess.WHITE, chess.BLACK) for pt in chess.PIECE_TYPES]
_PACK = struct.Struct("<12Q")

_INT8 = (
    "open_files",
    "half_open_files_one_side",
    "locked_pawn_pairs",
    "isolated_pawns_w",
    "isolated_pawns_b",
    "doubled_pawns_w",
    "doubled_pawns_b",
    "passed_pawns_w",
    "passed_pawns_b",
    "king_ring_attacked_w",
    "king_ring_attacked_b",
)

SCHEMA: Final[dict[str, pl.DataType]] = {
    "row_id": pl.Int64(),
    "position_id": pl.String(),
    "fen": pl.String(),
    "side_to_move": pl.String(),
    "origin": pl.String(),
    "source": pl.String(),
    "source_game_id": pl.String(),
    "source_ply": pl.Int32(),
    "group_id": pl.String(),
    "parent_position_id": pl.String(),
    "transform": pl.String(),
    "generation_method": pl.String(),
    "seed": pl.Int64(),
    "material_signature": pl.String(),
    "material_balance_cp": pl.Int32(),
    "phase": pl.Float32(),
    "openness_index": pl.Float32(),
    **{name: pl.Int8() for name in _INT8},
    "bishop_pair_w": pl.Boolean(),
    "bishop_pair_b": pl.Boolean(),
    "mobility_w": pl.Int16(),
    "mobility_b": pl.Int16(),
    "in_check": pl.Boolean(),
    "is_quiet": pl.Boolean(),
    "quality_score": pl.Float32(),
    "quality_flags": pl.List(pl.String()),
    "feature_version": pl.Int16(),
    "quality_version": pl.Int16(),
    "bitboards": pl.Binary(),
}


def pack_bitboards(board: chess.Board) -> bytes:
    return _PACK.pack(*(board.pieces_mask(pt, c) for c, pt in BITBOARD_ORDER))


def unpack_bitboards(data: bytes) -> list[int]:
    return list(_PACK.unpack(data))


def build_record(
    board: chess.Board,
    *,
    origin: str,
    source: str,
    generation_method: str,
    seed: int,
    group_id: str,
    source_game_id: str | None = None,
    source_ply: int | None = None,
    parent_position_id: str | None = None,
    transform: str | None = None,
) -> dict[str, Any]:
    """Compute every column for one position."""
    if origin not in ORIGINS:
        raise ValueError(f"Unknown origin {origin!r}")
    f = extract_features(board)
    reasons = tactical_reasons(board)
    quality = assess_quality(
        board, origin=origin, material_balance_cp=f.material_balance_cp, reasons=reasons
    )
    w, b = f.white, f.black
    return {
        "position_id": position_id(board),
        "fen": board.fen(),
        "side_to_move": "w" if board.turn == chess.WHITE else "b",
        "origin": origin,
        "source": source,
        "source_game_id": source_game_id,
        "source_ply": source_ply,
        "group_id": group_id,
        "parent_position_id": parent_position_id,
        "transform": transform,
        "generation_method": generation_method,
        "seed": seed,
        "material_signature": f.material_signature,
        "material_balance_cp": f.material_balance_cp,
        "phase": f.phase,
        "openness_index": f.openness_index,
        "open_files": f.open_files,
        "half_open_files_one_side": f.half_open_files_one_side,
        "locked_pawn_pairs": f.locked_pawn_pairs,
        "bishop_pair_w": w.bishop_pair,
        "bishop_pair_b": b.bishop_pair,
        "isolated_pawns_w": w.isolated_pawns,
        "isolated_pawns_b": b.isolated_pawns,
        "doubled_pawns_w": w.doubled_pawns,
        "doubled_pawns_b": b.doubled_pawns,
        "passed_pawns_w": w.passed_pawns,
        "passed_pawns_b": b.passed_pawns,
        "mobility_w": w.mobility,
        "mobility_b": b.mobility,
        "king_ring_attacked_w": w.king_ring_attacked,
        "king_ring_attacked_b": b.king_ring_attacked,
        "in_check": f.in_check,
        "is_quiet": not reasons,
        "quality_score": quality.score,
        "quality_flags": quality.flags,
        "feature_version": FEATURE_VERSION,
        "quality_version": QUALITY_VERSION,
        "bitboards": pack_bitboards(board),
    }

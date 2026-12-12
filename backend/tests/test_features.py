# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Feature extraction on hand-checked positions.

Each expected value below was worked out by hand from the definitions in
docs/research/EXPERIMENT_METHODOLOGY.md section 4, not copied from the code.
"""

from __future__ import annotations

import chess
import pytest

from mythlab.chess import extract_features, parse_fen
from mythlab.chess.features import openness_index


def features(fen: str):  # type: ignore[no-untyped-def]
    return extract_features(parse_fen(fen))


def test_starting_position() -> None:
    f = features(chess.STARTING_FEN)
    assert f.material_signature == "KQRRBBNNPPPPPPPP-KQRRBBNNPPPPPPPP"
    assert f.material_balance_cp == 0
    assert f.phase == 1.0
    assert (f.open_files, f.half_open_files_one_side, f.locked_pawn_pairs) == (0, 0, 0)
    # 0.5 * (1 - 16/16) + 0.3 * 0 + 0.2 * (1 - 0) = 0.2
    assert f.openness_index == pytest.approx(0.2)
    for side in (f.white, f.black):
        assert side.bishop_pair
        assert side.material_points == 39
        assert (side.isolated_pawns, side.doubled_pawns, side.passed_pawns) == (0, 0, 0)
        assert side.pawn_islands == 1
        assert side.mobility == 20
        assert side.king_ring_attacked == 0


def test_pawn_structure_by_hand() -> None:
    # White: a2, c2, c3, e4.  Black: d5.
    f = features("4k3/8/8/3p4/4P3/2P5/P1P5/4K3 w - - 0 1")
    w, b = f.white, f.black
    assert w.doubled_pawns == 1  # c-file has two
    assert w.isolated_pawns == 4  # no white pawns on b, d or f
    assert w.pawn_islands == 3  # a | c | e
    assert w.passed_pawns == 1  # only a2: d5 controls the c, d and e spans
    assert w.half_open_files == 1  # d-file: no white pawn, a black one
    assert (b.isolated_pawns, b.doubled_pawns, b.passed_pawns, b.pawn_islands) == (1, 0, 0, 1)
    assert b.half_open_files == 3  # a, c, e
    assert f.open_files == 4  # b, f, g, h
    assert f.half_open_files_one_side == 4  # a, c, d, e
    assert f.locked_pawn_pairs == 0
    assert f.material_balance_cp == 300
    assert f.phase == 0.0
    # 0.5 * (11/16) + 0.3 * (4 + 2) / 8 + 0.2 * 1 = 0.76875
    assert f.openness_index == pytest.approx(0.76875, abs=1e-4)


def test_locked_pawns() -> None:
    f = features("4k3/8/8/3p4/3P4/8/8/4K3 w - - 0 1")
    assert f.locked_pawn_pairs == 1
    assert f.open_files == 7
    assert f.white.passed_pawns == 0
    assert f.black.passed_pawns == 0


def test_bishop_pair_needs_both_square_colours() -> None:
    pair = features("4k3/8/8/8/8/8/8/2B1KB2 w - - 0 1")  # c1 dark, f1 light
    same_colour = features("4k3/8/8/8/8/4B3/8/2B1K3 w - - 0 1")  # c1 and e3 both dark
    assert pair.white.bishop_pair
    assert not same_colour.white.bishop_pair
    assert same_colour.white.bishops == 2


def test_mobility_and_king_ring() -> None:
    lone = features("4k3/8/8/8/8/8/8/4K3 w - - 0 1")
    assert (lone.white.mobility, lone.black.mobility) == (5, 5)

    # Black to move, in check from the e1 rook, which also covers e7 and e8.
    check = features("4k3/8/8/8/8/8/8/K3R3 b - - 0 1")
    assert check.in_check
    assert check.black.king_ring_attacked == 2


def test_openness_bounds() -> None:
    assert openness_index(16, 0, 0, 8) == 0.0
    assert openness_index(0, 8, 0, 0) == 1.0
    assert 0.0 <= openness_index(9, 3, 2, 1) <= 1.0


def test_to_dict_is_json_ready() -> None:
    d = features(chess.STARTING_FEN).to_dict()
    assert d["white"]["pawns"] == 8
    assert d["feature_version"] == 1

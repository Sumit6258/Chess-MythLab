# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""FEN validation, position keys and IDs."""

from __future__ import annotations

import chess
import pytest

from mythlab.chess import FenError, parse_fen, position_id, position_key
from tests.conftest import play


def codes(fen: str) -> set[str]:
    with pytest.raises(FenError) as info:
        parse_fen(fen)
    return {p.code for p in info.value.problems}


class TestParseFen:
    def test_starting_position(self) -> None:
        assert parse_fen(chess.STARTING_FEN).fen() == chess.STARTING_FEN

    def test_whitespace_is_normalised(self) -> None:
        messy = "  rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR   w  KQkq -  0 1 \n"
        assert parse_fen(messy).fen() == chess.STARTING_FEN

    def test_counters_are_optional(self) -> None:
        assert parse_fen("4k3/8/8/8/8/8/8/4K3 w - -").fullmove_number == 1

    @pytest.mark.parametrize(
        ("fen", "expected"),
        [
            ("", "empty"),
            ("   ", "empty"),
            ("x" * 200, "too_long"),
            ("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP w KQkq - 0 1", "syntax"),
            ("rnbqkbnr/pppppppp/9/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", "syntax"),
            ("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR x KQkq - 0 1", "syntax"),
        ],
    )
    def test_malformed(self, fen: str, expected: str) -> None:
        assert expected in codes(fen)

    def test_empty_board_reports_every_problem(self) -> None:
        assert codes("8/8/8/8/8/8/8/8 w - - 0 1") == {"empty_board", "missing_king"}

    @pytest.mark.parametrize(
        ("fen", "expected"),
        [
            ("4k3/8/8/8/8/8/8/8 w - - 0 1", "missing_king"),
            ("4k3/8/8/8/8/8/8/K3K3 w - - 0 1", "too_many_kings"),
            ("P3k3/8/8/8/8/8/8/4K3 w - - 0 1", "pawns_on_backrank"),
            ("k7/8/8/8/8/8/8/7K w KQ - 0 1", "invalid_castling_rights"),
            (chess.STARTING_FEN.replace("KQkq -", "KQkq e3"), "invalid_ep_square"),
            # White to move while Black is in check from the rook: impossible.
            ("4k3/8/8/8/8/8/8/K3R3 w - - 0 1", "opposite_check"),
        ],
    )
    def test_impossible_positions(self, fen: str, expected: str) -> None:
        assert expected in codes(fen)

    def test_messages_are_human_readable(self) -> None:
        with pytest.raises(FenError) as info:
            parse_fen("P3k3/8/8/8/8/8/8/4K3 w - - 0 1")
        assert "first or eighth rank" in info.value.problems[0].message


class TestPositionIdentity:
    def test_key_drops_move_counters(self) -> None:
        a = parse_fen("4k3/8/8/8/8/8/8/4K3 w - - 0 1")
        b = parse_fen("4k3/8/8/8/8/8/8/4K3 w - - 37 80")
        assert position_key(a) == position_key(b) == "4k3/8/8/8/8/8/8/4K3 w - -"
        assert position_id(a) == position_id(b)

    def test_key_drops_en_passant_square_when_no_capture_is_possible(self) -> None:
        board = play("e2e4")  # e3 is set in the FEN, but no black pawn can capture
        assert board.fen(en_passant="fen").split()[3] == "e3"
        assert position_key(board).endswith(" b KQkq -")

    def test_key_keeps_en_passant_square_when_capture_is_legal(self) -> None:
        board = play("e2e4 a7a6 e4e5 d7d5")
        assert position_key(board).endswith(" w KQkq d6")

    def test_side_to_move_changes_identity(self) -> None:
        white = parse_fen("4k3/8/8/8/8/8/8/4K3 w - - 0 1")
        black = parse_fen("4k3/8/8/8/8/8/8/4K3 b - - 0 1")
        assert position_id(white) != position_id(black)

    def test_transpositions_share_an_id(self) -> None:
        a = play("g1f3 g8f6 b1c3 b8c6")
        b = play("b1c3 b8c6 g1f3 g8f6")
        assert position_id(a) == position_id(b)

    def test_id_is_pinned(self) -> None:
        # Regression guard: if this value ever changes, every stored position ID
        # in every dataset would silently stop matching. Change it deliberately
        # or not at all.
        assert position_id(chess.Board()) == "pos_05bd4852088c5cfd"

# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Move legality and game state through the explorer's replay path.

These tests pin down the rules that are easiest to get wrong in a chess UI:
castling through or out of check, en passant timing and pins, promotion
choices, and draws that depend on move history.
"""

from __future__ import annotations

import chess
import pytest

from mythlab.chess import MoveError, describe, parse_fen, replay
from mythlab.chess.board_state import MAX_PLIES


def legal(fen: str) -> dict[str, str]:
    """Map UCI -> SAN for all legal moves in ``fen``."""
    return {m.uci: m.san for m in describe(parse_fen(fen)).legal_moves}


class TestCastling:
    def test_both_sides_when_clear(self) -> None:
        moves = legal("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1")
        assert moves["e1g1"] == "O-O"
        assert moves["e1c1"] == "O-O-O"

    def test_not_through_an_attacked_square(self) -> None:
        moves = legal("4kr2/8/8/8/8/8/8/R3K2R w KQ - 0 1")  # f1 attacked by the f8 rook
        assert "e1g1" not in moves
        assert "e1c1" in moves

    def test_not_into_check(self) -> None:
        moves = legal("4k1r1/8/8/8/8/8/8/R3K2R w KQ - 0 1")  # g1 attacked
        assert "e1g1" not in moves

    def test_not_out_of_check(self) -> None:
        moves = legal("4r1k1/8/8/8/8/8/8/R3K2R w KQ - 0 1")  # e1 in check
        assert "e1g1" not in moves
        assert "e1c1" not in moves

    def test_rights_lost_after_king_moves(self) -> None:
        result = replay("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1", ["e1f1", "e8f8", "f1e1", "f8e8"])
        assert result.state is not None
        assert {"e1g1", "e1c1"}.isdisjoint(m.uci for m in result.state.legal_moves)


class TestEnPassant:
    def test_available_immediately(self) -> None:
        result = replay(chess.STARTING_FEN, ["e2e4", "a7a6", "e4e5", "d7d5"])
        assert result.state is not None
        san = {m.uci: m.san for m in result.state.legal_moves}
        assert san["e5d6"] == "exd6"

    def test_expires_after_one_move(self) -> None:
        result = replay(chess.STARTING_FEN, ["e2e4", "a7a6", "e4e5", "d7d5", "h2h3", "h7h6"])
        assert result.state is not None
        assert "e5d6" not in {m.uci for m in result.state.legal_moves}

    def test_illegal_when_it_exposes_the_king(self) -> None:
        # Capturing on c6 would remove both pawns from the 5th rank and expose
        # the a5 king to the h5 rook.
        moves = legal("8/8/8/KPp4r/8/8/8/7k w - c6 0 1")
        assert "b5c6" not in moves


class TestPromotion:
    def test_all_four_pieces_offered(self) -> None:
        # Black king on h3: no promotion gives check, so SAN carries no "+".
        moves = legal("8/P7/8/8/8/7k/8/K7 w - - 0 1")
        assert {moves[f"a7a8{p}"] for p in "qrbn"} == {"a8=Q", "a8=R", "a8=B", "a8=N"}

    def test_promotion_with_check_is_annotated(self) -> None:
        moves = legal("8/P7/8/8/8/8/8/k6K w - - 0 1")  # king on a1, same file
        assert moves["a7a8q"] == "a8=Q+"
        assert moves["a7a8n"] == "a8=N"

    def test_san_and_capture_promotion(self) -> None:
        moves = legal("1r6/P7/8/8/8/8/8/k6K w - - 0 1")
        assert moves["a7b8q"] == "axb8=Q"
        assert moves["a7b8n"] == "axb8=N"

    def test_promotion_requires_a_piece(self) -> None:
        with pytest.raises(MoveError):
            replay("8/P7/8/8/8/8/8/k6K w - - 0 1", ["a7a8"])


class TestGameEnd:
    def test_checkmate(self) -> None:
        result = replay(chess.STARTING_FEN, ["f2f3", "e7e5", "g2g4", "d8h4"])
        state = result.state
        assert state is not None
        assert result.moves[-1].san == "Qh4#"
        assert state.in_check
        assert state.check_square == "e1"
        assert state.legal_moves == []
        assert state.outcome is not None
        assert (state.outcome.result, state.outcome.termination, state.outcome.winner) == (
            "0-1",
            "checkmate",
            "black",
        )

    def test_stalemate(self) -> None:
        state = describe(parse_fen("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1"))
        assert state.outcome is not None
        assert state.outcome.termination == "stalemate"
        assert state.outcome.result == "1/2-1/2"

    def test_no_moves_after_the_end(self) -> None:
        with pytest.raises(MoveError, match="after the game had ended") as info:
            replay(chess.STARTING_FEN, ["f2f3", "e7e5", "g2g4", "d8h4", "a2a3"])
        assert info.value.index == 4

    def test_threefold_repetition_can_be_claimed(self) -> None:
        shuffle = ["g1f3", "g8f6", "f3g1", "f6g8"] * 2
        result = replay(chess.STARTING_FEN, shuffle)
        assert result.state is not None
        assert result.state.can_claim_threefold
        assert result.state.outcome is None  # a claim, not an automatic end

    def test_fivefold_repetition_ends_the_game(self) -> None:
        result = replay(chess.STARTING_FEN, ["g1f3", "g8f6", "f3g1", "f6g8"] * 4)
        assert result.state is not None
        assert result.state.outcome is not None
        assert result.state.outcome.termination == "fivefold_repetition"

    def test_seventy_five_move_rule_ends_the_game(self) -> None:
        state = describe(parse_fen("4k3/8/8/8/8/8/8/R3K3 w - - 150 80"))
        assert state.outcome is not None
        assert state.outcome.termination == "seventyfive_moves"

    def test_fifty_move_rule_can_be_claimed(self) -> None:
        state = describe(parse_fen("4k3/8/8/8/8/8/8/R3K3 w - - 100 60"))
        assert state.can_claim_fifty_moves
        assert state.outcome is None

    def test_insufficient_material(self) -> None:
        state = describe(parse_fen("8/8/8/4k3/8/8/8/4K3 w - - 0 1"))
        assert state.outcome is not None
        assert state.outcome.termination == "insufficient_material"


class TestReplayErrors:
    def test_index_of_first_illegal_move(self) -> None:
        with pytest.raises(MoveError) as info:
            replay(chess.STARTING_FEN, ["e2e4", "e7e5", "e1e3"])
        assert info.value.index == 2
        assert info.value.move == "e1e3"

    def test_malformed_uci(self) -> None:
        with pytest.raises(MoveError, match="not valid UCI"):
            replay(chess.STARTING_FEN, ["e2e9"])

    def test_ply_limit(self) -> None:
        with pytest.raises(MoveError, match="limit"):
            replay(chess.STARTING_FEN, ["e2e4"] * (MAX_PLIES + 1))

    def test_san_history_and_fens(self) -> None:
        result = replay(chess.STARTING_FEN, ["e2e4", "e7e5", "g1f3"])
        assert [m.san for m in result.moves] == ["e4", "e5", "Nf3"]
        assert [m.ply for m in result.moves] == [1, 2, 3]
        assert result.moves[-1].fen_after.split()[1] == "b"

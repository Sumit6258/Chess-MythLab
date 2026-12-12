# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""PGN streaming, parsing and export."""

from __future__ import annotations

import io

import chess
import pytest

from mythlab.chess import MoveError, PgnError, export_pgn, iter_games, iter_pgn_file, parse_pgn_text
from mythlab.chess.pgn import MAX_PGN_CHARS
from tests.conftest import FIXTURES

SAMPLE = FIXTURES / "pgn" / "sample_games.pgn"


def nth_game_text(n: int) -> str:
    return "[Event" + SAMPLE.read_text(encoding="utf-8").split("[Event")[n + 1]


class TestStreaming:
    def test_reads_every_game(self) -> None:
        events = [g.headers["Event"] for g in iter_pgn_file(SAMPLE)]
        assert len(events) == 4
        assert events[2] == "Fixture: fool's mate"

    def test_is_lazy(self) -> None:
        # A generator: nothing is read until the first game is requested.
        handle = io.StringIO(SAMPLE.read_text(encoding="utf-8"))
        games = iter_games(handle)
        assert handle.tell() == 0
        next(games)
        assert 0 < handle.tell() < len(handle.getvalue())

    def test_bad_bytes_do_not_abort(self, tmp_path) -> None:  # type: ignore[no-untyped-def]
        path = tmp_path / "bad.pgn"
        path.write_bytes(b'[Event "\xff\xfe broken"]\n\n1. e4 e5 *\n')
        games = list(iter_pgn_file(path))
        assert len(games) == 1
        assert [m.uci() for m in games[0].mainline_moves()] == ["e2e4", "e7e5"]


class TestParse:
    def test_mainline_with_comments_and_variation(self) -> None:
        parsed = parse_pgn_text(nth_game_text(0))
        assert parsed.headers["White"] == "Alpha"
        assert parsed.result == "1-0"
        assert parsed.has_variations
        assert [m.san for m in parsed.moves[:4]] == ["e4", "e5", "Nf3", "Nc6"]
        assert parsed.moves[14].san == "O-O"
        assert parsed.errors == []

    def test_setup_position(self) -> None:
        parsed = parse_pgn_text(nth_game_text(1))
        assert parsed.start_fen == "8/P6k/8/8/8/8/8/K7 w - - 0 1"
        assert parsed.moves[0].san == "a8=Q"
        assert parsed.moves[0].uci == "a7a8q"

    def test_illegal_move_is_reported_not_hidden(self) -> None:
        parsed = parse_pgn_text(nth_game_text(3))
        assert [m.san for m in parsed.moves] == ["e4", "e5"]
        assert parsed.errors, "the illegal 2. Ke3 must be reported"

    def test_size_limit(self) -> None:
        with pytest.raises(PgnError, match="larger than"):
            parse_pgn_text("1. e4 " * (MAX_PGN_CHARS // 5))

    def test_empty_text(self) -> None:
        with pytest.raises(PgnError):
            parse_pgn_text("")


class TestExport:
    def test_round_trip(self) -> None:
        moves = ["e2e4", "e7e5", "g1f3", "b8c6", "f1b5"]
        parsed = parse_pgn_text(export_pgn(chess.STARTING_FEN, moves))
        assert [m.uci for m in parsed.moves] == moves
        assert parsed.result == "*"

    def test_setup_headers_for_custom_start(self) -> None:
        pgn = export_pgn("8/P6k/8/8/8/8/8/K7 w - - 0 1", ["a7a8q"])
        assert '[SetUp "1"]' in pgn
        assert '[FEN "8/P6k/8/8/8/8/8/K7 w - - 0 1"]' in pgn

    def test_result_comes_from_the_position_not_the_client(self) -> None:
        pgn = export_pgn(
            chess.STARTING_FEN,
            ["f2f3", "e7e5", "g2g4", "d8h4"],
            headers={"Result": "1-0", "White": "Me"},
        )
        assert '[Result "0-1"]' in pgn
        assert '[White "Me"]' in pgn
        assert pgn.rstrip().endswith("0-1")

    def test_illegal_moves_cannot_be_exported(self) -> None:
        with pytest.raises(MoveError):
            export_pgn(chess.STARTING_FEN, ["e2e5"])

    def test_no_watermark_inside_chess_data(self) -> None:
        # Ownership metadata must never be written into PGN.
        pgn = export_pgn(chess.STARTING_FEN, ["e2e4"])
        assert "Sumit" not in pgn
        assert "Copyright" not in pgn

# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Foundry building blocks: sources, sampling, static exchange, quality, records, transforms."""

from __future__ import annotations

import hashlib
import itertools
from pathlib import Path

import chess
import pytest
import zstandard
from hypothesis import given, settings
from hypothesis import strategies as st

from mythlab.chess import colour_swap, position_id
from mythlab.position_foundry.quality import (
    SEE_VALUES,
    assess_quality,
    is_quiet,
    static_exchange,
    tactical_reasons,
)
from mythlab.position_foundry.records import SCHEMA, build_record, unpack_bitboards
from mythlab.position_foundry.sampling import SamplingPolicy, choose_plies
from mythlab.position_foundry.sources import (
    SourceError,
    count_fen_lines,
    describe_source,
    iter_source_games,
    parse_fen_lines,
)
from mythlab.position_foundry.transforms import derive_record
from tests.conftest import FIXTURES, play
from tests.test_properties import random_position

SAMPLE = FIXTURES / "pgn" / "sample_games.pgn"


class TestSources:
    def test_plain_and_zstd_yield_the_same_games(self, tmp_path: Path) -> None:
        compressed = tmp_path / "games.pgn.zst"
        compressed.write_bytes(zstandard.ZstdCompressor().compress(SAMPLE.read_bytes()))
        plain = [g.game.headers["Event"] for g in iter_source_games(describe_source(SAMPLE))]
        info = describe_source(compressed)
        assert info.compressed
        assert [g.game.headers["Event"] for g in iter_source_games(info)] == plain
        assert len(plain) == 4

    def test_progress_in_bytes_is_monotonic_and_bounded(self) -> None:
        info = describe_source(SAMPLE)
        progress = [g.bytes_read for g in iter_source_games(info)]
        assert progress == sorted(progress)
        assert 0 < progress[-1] <= info.size_bytes

    def test_fingerprint_is_the_file_hash(self) -> None:
        info = describe_source(SAMPLE)
        assert info.sha256 == hashlib.sha256(SAMPLE.read_bytes()).hexdigest()
        assert info.short_id == info.sha256[:12]

    def test_rejects_unsupported_and_missing_files(self, tmp_path: Path) -> None:
        other = tmp_path / "games.txt"
        other.write_text("1. e4 *")
        with pytest.raises(SourceError, match="supported formats"):
            describe_source(other)
        with pytest.raises(SourceError, match="does not exist"):
            describe_source(tmp_path / "missing.pgn")

    def test_variant_games_are_detected(self, tmp_path: Path) -> None:
        pgn = tmp_path / "variant.pgn"
        pgn.write_text('[Variant "Atomic"]\n\n1. e4 *\n\n[Event "Normal"]\n\n1. d4 *\n')
        flags = [g.is_standard for g in iter_source_games(describe_source(pgn))]
        assert flags == [False, True]

    def test_fen_lines(self) -> None:
        text = "# comment\n\n" + chess.STARTING_FEN + "\nnonsense\n"
        lines = list(parse_fen_lines(text, 10))
        assert [line.line_number for line in lines] == [3, 4]
        assert lines[0].board is not None
        assert lines[1].board is None and "malformed" in (lines[1].error or "")
        assert count_fen_lines(text) == 2
        with pytest.raises(SourceError, match="split"):
            list(parse_fen_lines((chess.STARTING_FEN + "\n") * 5, 3))


class TestSampling:
    def test_deterministic_and_spread(self) -> None:
        policy = SamplingPolicy(skip_opening_plies=10, max_per_game=4, min_gap_plies=5, seed=3)
        first = choose_plies(80, "game-1", policy)
        assert first == choose_plies(80, "game-1", policy)
        assert len(first) == 4
        assert min(first) > 10
        assert all(b - a >= 5 for a, b in itertools.pairwise(first))

    def test_depends_on_seed_and_game(self) -> None:
        a = choose_plies(80, "game-1", SamplingPolicy(seed=1))
        assert a != choose_plies(80, "game-1", SamplingPolicy(seed=2))
        assert a != choose_plies(80, "game-2", SamplingPolicy(seed=1))

    def test_short_games_contribute_nothing(self) -> None:
        assert choose_plies(10, "g", SamplingPolicy(skip_opening_plies=10)) == []

    def test_invalid_policy(self) -> None:
        with pytest.raises(ValueError, match="Invalid"):
            SamplingPolicy(max_per_game=0)


class TestStaticExchange:
    @pytest.mark.parametrize(
        ("fen", "move", "expected"),
        [
            (
                "4k3/8/2p5/3n4/4P3/8/8/4K3 w - - 0 1",
                "e4d5",
                320 - 100,
            ),  # pawn takes defended knight
            ("4k3/8/2p5/3p4/8/8/8/3QK3 w - - 0 1", "d1d5", 100 - 900),  # queen takes defended pawn
            ("4k3/8/8/3n4/4P3/8/8/4K3 w - - 0 1", "e4d5", 320),  # free knight
            ("4r1k1/4p3/8/8/8/8/4R3/4R1K1 w - - 0 1", "e2e7", 100),  # x-ray: second rook backs up
            ("4r1k1/4p3/8/8/8/8/4R3/6K1 w - - 0 1", "e2e7", 100 - 500),  # same without the backup
        ],
    )
    def test_known_exchanges(self, fen: str, move: str, expected: int) -> None:
        assert static_exchange(chess.Board(fen), chess.Move.from_uci(move)) == expected

    def test_capture_promotion_counts_the_promotion(self) -> None:
        board = chess.Board("1r2k3/P7/8/8/8/8/8/4K3 w - - 0 1")
        expected = SEE_VALUES[chess.ROOK] + SEE_VALUES[chess.QUEEN] - SEE_VALUES[chess.PAWN]
        assert static_exchange(board, chess.Move.from_uci("a7b8q")) == expected

    @settings(max_examples=150, deadline=None)
    @given(st.lists(st.integers(0, 10_000), min_size=10, max_size=80))
    def test_bounds_hold_on_random_positions(self, choices: list[int]) -> None:
        """victim - attacker <= SEE <= victim, for ordinary captures.

        Upper bound: the opponent can always decline to recapture. Lower bound:
        after the opponent recaptures, the capturing side can always stop.
        """
        board = random_position(choices)
        for move in board.legal_moves:
            if not board.is_capture(move) or move.promotion or board.is_en_passant(move):
                continue
            if chess.square_rank(move.to_square) in (0, 7):
                continue  # recaptures there could promote
            victim = SEE_VALUES[board.piece_type_at(move.to_square)]  # type: ignore[index]
            attacker = SEE_VALUES[board.piece_type_at(move.from_square)]  # type: ignore[index]
            value = static_exchange(board, move)
            assert victim - attacker <= value <= victim


class TestQuietAndQuality:
    def test_quiet_and_reasons(self) -> None:
        assert is_quiet(chess.Board())
        assert tactical_reasons(chess.Board("4k3/8/8/3n4/4P3/8/8/4K3 w - - 0 1")) == [
            "winning_capture"
        ]
        assert tactical_reasons(chess.Board("4k3/8/8/8/8/8/8/K3R3 b - - 0 1")) == ["in_check"]
        assert tactical_reasons(chess.Board("4k3/P7/8/8/8/8/8/4K3 w - - 0 1")) == [
            "promotion_available"
        ]
        # A capture exists but loses material: still quiet.
        assert is_quiet(chess.Board("4k3/8/2p5/3p4/8/8/8/3QK3 w - - 0 1"))

    def test_every_penalty_has_a_flag(self) -> None:
        board = chess.Board("4k3/8/8/8/8/8/8/K3R3 b - - 0 1")
        q = assess_quality(
            board, origin="random_legal", material_balance_cp=500, reasons=["in_check"]
        )
        assert q.flags == ["in_check", "random_play", "tablebase_region"]
        assert q.score == pytest.approx(0.2)
        clean = assess_quality(
            chess.Board(), origin="game_derived", material_balance_cp=0, reasons=[]
        )
        assert (clean.score, clean.flags) == (1.0, [])

    def test_score_never_negative(self) -> None:
        board = chess.Board("4k3/8/8/8/8/8/8/K3R3 b - - 0 1")
        reasons = ["in_check", "winning_capture", "promotion_available"]
        q = assess_quality(board, origin="random_legal", material_balance_cp=2000, reasons=reasons)
        assert q.score == 0.0


class TestRecordsAndTransforms:
    def test_record_matches_schema(self) -> None:
        board = play("e2e4 e7e5 g1f3")
        row = build_record(
            board, origin="game_derived", source="t", generation_method="t", seed=0, group_id="g"
        )
        assert set(row) | {"row_id"} == set(SCHEMA)
        bitboards = unpack_bitboards(row["bitboards"])
        assert bitboards[0] == board.pieces_mask(chess.PAWN, chess.WHITE)
        assert bitboards[11] == board.pieces_mask(chess.KING, chess.BLACK)
        assert row["side_to_move"] == "b"
        assert row["is_quiet"] is True

    def test_unknown_origin(self) -> None:
        with pytest.raises(ValueError, match="origin"):
            build_record(
                chess.Board(),
                origin="invented",
                source="t",
                generation_method="t",
                seed=0,
                group_id="g",
            )

    def test_colour_swap_child_keeps_lineage(self) -> None:
        board = play("e2e4 c7c5 g1f3")
        parent = build_record(
            board,
            origin="game_derived",
            source="t",
            generation_method="t",
            seed=0,
            group_id="game-7",
            source_game_id="game-7",
            source_ply=3,
        )
        child = derive_record(parent, "colour_swap", seed=0, source="dataset:x")
        assert child is not None
        assert child["position_id"] == position_id(colour_swap(board))
        assert child["origin"] == "constructed"
        assert child["parent_position_id"] == parent["position_id"]
        assert child["transform"] == "colour_swap"
        assert child["group_id"] == "game-7"  # the same leakage group as the parent
        assert "constructed" in child["quality_flags"]
        assert child["material_balance_cp"] == -parent["material_balance_cp"]

    def test_unknown_transform(self) -> None:
        parent = build_record(
            chess.Board(),
            origin="game_derived",
            source="t",
            generation_method="t",
            seed=0,
            group_id="g",
        )
        with pytest.raises(ValueError, match="Unknown transform"):
            derive_record(parent, "rotate", seed=0, source="x")

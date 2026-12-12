# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Property-based tests with Hypothesis.

Instead of a handful of examples, Hypothesis generates many random but legal
positions (by playing random legal moves from the start) and checks laws that
must hold for every one of them. When a law fails, it shrinks the input to the
smallest move sequence that still fails, which makes bugs easy to read.
"""

from __future__ import annotations

import chess
from hypothesis import given, settings
from hypothesis import strategies as st

from mythlab.chess import colour_swap, describe, extract_features, position_id, position_key

move_choices = st.lists(st.integers(min_value=0, max_value=10_000), min_size=0, max_size=80)


def random_position(choices: list[int]) -> chess.Board:
    board = chess.Board()
    for choice in choices:
        moves = list(board.legal_moves)
        if not moves:
            break
        board.push(moves[choice % len(moves)])
    return board


@settings(max_examples=300, deadline=None)
@given(move_choices)
def test_colour_swap_twice_is_identity(choices: list[int]) -> None:
    board = random_position(choices)
    assert colour_swap(colour_swap(board)).fen() == board.fen()
    assert position_id(colour_swap(colour_swap(board))) == position_id(board)


@settings(max_examples=300, deadline=None)
@given(move_choices)
def test_colour_swap_preserves_the_number_of_legal_moves(choices: list[int]) -> None:
    board = random_position(choices)
    assert board.legal_moves.count() == colour_swap(board).legal_moves.count()


@settings(max_examples=300, deadline=None)
@given(move_choices)
def test_features_are_colour_symmetric(choices: list[int]) -> None:
    board = random_position(choices)
    original = extract_features(board)
    swapped = extract_features(colour_swap(board))
    assert swapped.white == original.black
    assert swapped.black == original.white
    assert swapped.material_balance_cp == -original.material_balance_cp
    assert swapped.side_to_move != original.side_to_move
    white_sig, black_sig = original.material_signature.split("-")
    assert swapped.material_signature == f"{black_sig}-{white_sig}"
    for name in (
        "phase",
        "open_files",
        "half_open_files_one_side",
        "locked_pawn_pairs",
        "openness_index",
    ):
        assert getattr(swapped, name) == getattr(original, name)


@settings(max_examples=200, deadline=None)
@given(move_choices)
def test_position_key_ignores_move_counters(choices: list[int]) -> None:
    board = random_position(choices)
    shifted = board.copy()
    shifted.halfmove_clock = (board.halfmove_clock + 7) % 50
    shifted.fullmove_number = board.fullmove_number + 13
    assert position_key(shifted) == position_key(board)


@settings(max_examples=200, deadline=None)
@given(move_choices)
def test_every_listed_move_is_legal_and_san_round_trips(choices: list[int]) -> None:
    board = random_position(choices)
    for move in describe(board).legal_moves:
        parsed = board.parse_san(move.san)
        assert parsed.uci() == move.uci

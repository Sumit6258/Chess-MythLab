# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Board state for the interactive explorer.

The explorer is stateless on the server: every request carries the start
position and the full move list. Replaying a few hundred moves costs well under
a millisecond, and it means the server sees the whole history, which is the
only way to apply repetition rules correctly. A single FEN cannot show
whether a position occurred three times before.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import chess

from mythlab.chess.positions import parse_fen, position_id

MAX_PLIES = 1200  # far above any real game; protects the API from abuse


@dataclass(frozen=True, slots=True)
class LegalMove:
    uci: str
    san: str
    from_square: str
    to_square: str
    promotion: str | None


@dataclass(frozen=True, slots=True)
class PlayedMove:
    ply: int
    uci: str
    san: str
    fen_after: str


@dataclass(frozen=True, slots=True)
class Outcome:
    result: str
    termination: str
    winner: str | None


@dataclass(frozen=True, slots=True)
class BoardState:
    fen: str
    position_id: str
    turn: str
    fullmove_number: int
    halfmove_clock: int
    in_check: bool
    check_square: str | None
    legal_moves: list[LegalMove]
    outcome: Outcome | None
    can_claim_threefold: bool
    can_claim_fifty_moves: bool


@dataclass(frozen=True, slots=True)
class ReplayResult:
    start_fen: str
    moves: list[PlayedMove] = field(default_factory=list)
    state: BoardState | None = None


class MoveError(ValueError):
    def __init__(self, index: int, move: str, reason: str) -> None:
        super().__init__(f"Move {index + 1} ({move!r}) {reason}")
        self.index = index
        self.move = move
        self.reason = reason


def _colour_name(colour: chess.Color) -> str:
    return "white" if colour == chess.WHITE else "black"


def describe(board: chess.Board) -> BoardState:
    legal: list[LegalMove] = []
    for move in board.legal_moves:
        legal.append(
            LegalMove(
                uci=move.uci(),
                san=board.san(move),
                from_square=chess.square_name(move.from_square),
                to_square=chess.square_name(move.to_square),
                promotion=chess.piece_symbol(move.promotion) if move.promotion else None,
            )
        )
    king = board.king(board.turn)
    in_check = board.is_check()
    outcome = board.outcome(claim_draw=False)
    return BoardState(
        fen=board.fen(),
        position_id=position_id(board),
        turn=_colour_name(board.turn),
        fullmove_number=board.fullmove_number,
        halfmove_clock=board.halfmove_clock,
        in_check=in_check,
        check_square=chess.square_name(king) if in_check and king is not None else None,
        legal_moves=legal,
        outcome=(
            Outcome(
                result=outcome.result(),
                termination=outcome.termination.name.lower(),
                winner=None if outcome.winner is None else _colour_name(outcome.winner),
            )
            if outcome
            else None
        ),
        can_claim_threefold=board.can_claim_threefold_repetition(),
        can_claim_fifty_moves=board.can_claim_fifty_moves(),
    )


def replay(start_fen: str, moves: list[str]) -> ReplayResult:
    """Validate the start position, play every move, describe the result.

    Raises ``FenError`` for a bad start position and ``MoveError`` (with the
    index of the first bad move) for malformed or illegal moves.
    """
    if len(moves) > MAX_PLIES:
        raise MoveError(MAX_PLIES, moves[MAX_PLIES], f"exceeds the {MAX_PLIES}-ply limit")
    board = parse_fen(start_fen)
    start = board.fen()
    played: list[PlayedMove] = []
    for index, text in enumerate(moves):
        try:
            move = chess.Move.from_uci(text)
        except chess.InvalidMoveError:
            raise MoveError(index, text, "is not valid UCI notation") from None
        if board.is_game_over(claim_draw=False):
            raise MoveError(index, text, "was played after the game had ended")
        if move not in board.legal_moves:
            raise MoveError(index, text, f"is illegal in position {board.fen()}")
        san = board.san(move)
        board.push(move)
        played.append(PlayedMove(ply=index + 1, uci=text, san=san, fen_after=board.fen()))
    return ReplayResult(start_fen=start, moves=played, state=describe(board))

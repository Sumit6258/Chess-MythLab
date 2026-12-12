# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""FEN validation, stable position identity and colour swapping.

python-chess is the only rules authority in the project. This module adds:

* typed, human-readable FEN errors (python-chess only raises ``ValueError``
  for syntax and reports semantic problems as status flags);
* a normalised position key and a deterministic position ID;
* the colour-swap transform used for symmetric experiments.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

import chess

MAX_FEN_LENGTH = 120
STARTING_FEN = chess.STARTING_FEN

_STATUS_MESSAGES: dict[str, str] = {
    "EMPTY_BOARD": "The board has no pieces.",
    "MISSING_KING": "Each side needs exactly one king; at least one is missing.",
    "TOO_MANY_KINGS": "A side has more than one king.",
    "PAWNS_ON_BACKRANK": "Pawns cannot stand on the first or eighth rank.",
    "INVALID_CASTLING_RIGHTS": "Castling rights do not match the king and rook squares.",
    "INVALID_EP_SQUARE": "The en passant square does not match a pawn that just moved two squares.",
    "OPPOSITE_CHECK": "The side that is not to move is in check, which no legal game can produce.",
    "IMPOSSIBLE_CHECK": "The pieces giving check are arranged in a way no legal move could create.",
    "TOO_MUCH_MATERIAL": "There is more material than promotions could explain.",
    "VARIANT": "The position is not valid for standard chess.",
}


@dataclass(frozen=True, slots=True)
class FenProblem:
    code: str
    message: str


class FenError(ValueError):
    """A FEN that cannot be used, with every problem found."""

    def __init__(self, summary: str, problems: list[FenProblem]) -> None:
        super().__init__(summary)
        self.problems = problems


def normalise_fen_text(fen: str) -> str:
    """Collapse runs of whitespace, which users often paste by accident."""
    return " ".join(fen.split())


def parse_fen(fen: str) -> chess.Board:
    """Parse and fully validate a FEN for standard chess.

    Two layers of checking:
    1. Syntax: python-chess raises ``ValueError`` for malformed text.
    2. Semantics: a syntactically valid FEN can still describe an impossible
       position (two white kings, pawns on the back rank, the side not to move
       in check). ``Board.status()`` reports these as flags.
    """
    text = normalise_fen_text(fen)
    if not text:
        raise FenError("The FEN is empty.", [FenProblem("empty", "Enter a FEN string.")])
    if len(text) > MAX_FEN_LENGTH:
        raise FenError(
            "The FEN is too long.",
            [FenProblem("too_long", f"A FEN is at most {MAX_FEN_LENGTH} characters.")],
        )
    try:
        board = chess.Board(text)
    except ValueError as exc:
        raise FenError("The FEN is malformed.", [FenProblem("syntax", str(exc))]) from exc

    status = board.status()
    if status:
        problems = [
            FenProblem(
                code=(flag.name or "unknown").lower(),
                message=_STATUS_MESSAGES.get(flag.name or "", f"Invalid position ({flag.name})."),
            )
            for flag in chess.Status
            if flag in status
        ]
        raise FenError("The FEN describes an impossible position.", problems)
    return board


def position_key(board: chess.Board) -> str:
    """Normalised identity of a position.

    The first four FEN fields (placement, side to move, castling rights, en
    passant square). Move counters are dropped because they do not change the
    position. The en passant square is kept only when a legal en passant
    capture exists, otherwise two identical positions would get different keys
    just because a pawn happened to move two squares on the previous turn.
    """
    return board.epd(en_passant="legal")


def position_id(board: chess.Board) -> str:
    """Deterministic ID: same position, same ID, on any machine, forever.

    Python's built-in ``hash()`` is randomised per process, so it is never used
    for identifiers. SHA-256 is stable and collisions are not a practical
    concern at 64 bits for datasets of this size (birthday bound ~4 billion).
    """
    digest = hashlib.sha256(position_key(board).encode("ascii")).hexdigest()
    return f"pos_{digest[:16]}"


def colour_swap(board: chess.Board) -> chess.Board:
    """Mirror the board vertically and swap piece colours.

    White's pieces become Black's on the mirrored squares, the side to move
    flips, and castling rights and the en passant square follow. Applying it
    twice returns the original position, a property the tests check with
    Hypothesis on thousands of generated positions.
    """
    return board.mirror()

# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Schemas for the board explorer API."""

from __future__ import annotations

from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from mythlab.chess.board_state import MAX_PLIES
from mythlab.chess.pgn import MAX_PGN_CHARS
from mythlab.chess.positions import MAX_FEN_LENGTH, STARTING_FEN

UciMove = Annotated[str, StringConstraints(min_length=4, max_length=5, pattern=r"^[a-h1-8qrbn0]+$")]
FenText = Annotated[str, StringConstraints(min_length=1, max_length=MAX_FEN_LENGTH * 2)]


class _FromCore(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class LegalMoveOut(_FromCore):
    uci: str
    san: str
    from_square: str
    to_square: str
    promotion: str | None


class PlayedMoveOut(_FromCore):
    ply: int
    uci: str
    san: str
    fen_after: str


class OutcomeOut(_FromCore):
    result: str
    termination: str
    winner: str | None


class BoardStateOut(_FromCore):
    fen: str
    position_id: str
    turn: str
    fullmove_number: int
    halfmove_clock: int
    in_check: bool
    check_square: str | None
    legal_moves: list[LegalMoveOut]
    outcome: OutcomeOut | None
    can_claim_threefold: bool
    can_claim_fifty_moves: bool


class BoardStateRequest(BaseModel):
    start_fen: FenText = STARTING_FEN
    moves: list[UciMove] = Field(default_factory=list, max_length=MAX_PLIES)


class BoardStateResponse(_FromCore):
    start_fen: str
    moves: list[PlayedMoveOut]
    state: BoardStateOut


class PgnImportRequest(BaseModel):
    pgn: Annotated[str, StringConstraints(min_length=1, max_length=MAX_PGN_CHARS)]


class PgnImportResponse(BaseModel):
    headers: dict[str, str]
    start_fen: str
    moves: list[PlayedMoveOut]
    result: str
    errors: list[str]
    has_variations: bool
    state: BoardStateOut


class PgnExportRequest(BaseModel):
    start_fen: FenText = STARTING_FEN
    moves: list[UciMove] = Field(default_factory=list, max_length=MAX_PLIES)
    headers: dict[
        Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_]{1,32}$")],
        Annotated[str, StringConstraints(max_length=200)],
    ] = Field(default_factory=dict, max_length=20)


class PgnExportResponse(BaseModel):
    pgn: str


class FeaturesResponse(BaseModel):
    position_id: str
    position_key: str
    features: dict[str, Any]

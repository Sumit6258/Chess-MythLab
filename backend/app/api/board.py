# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Board explorer routes.

The server keeps no game state. The client sends the start position and the
move list; the server replays it with python-chess and returns the authoritative
state, including every legal move with its SAN. The frontend therefore never
needs its own rules engine.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query

from app.schemas.board import (
    BoardStateOut,
    BoardStateRequest,
    BoardStateResponse,
    FeaturesResponse,
    PgnExportRequest,
    PgnExportResponse,
    PgnImportRequest,
    PgnImportResponse,
    PlayedMoveOut,
)
from mythlab.chess import (
    export_pgn,
    extract_features,
    parse_fen,
    parse_pgn_text,
    position_id,
    position_key,
    replay,
)
from mythlab.chess.positions import MAX_FEN_LENGTH

router = APIRouter(prefix="/board", tags=["board"])


@router.post("/state", response_model=BoardStateResponse)
def board_state(body: BoardStateRequest) -> BoardStateResponse:
    result = replay(body.start_fen, body.moves)
    return BoardStateResponse.model_validate(result)


@router.get("/features", response_model=FeaturesResponse)
def board_features(
    fen: Annotated[str, Query(min_length=1, max_length=MAX_FEN_LENGTH * 2)],
) -> FeaturesResponse:
    board = parse_fen(fen)
    return FeaturesResponse(
        position_id=position_id(board),
        position_key=position_key(board),
        features=extract_features(board).to_dict(),
    )


@router.post("/pgn/import", response_model=PgnImportResponse)
def pgn_import(body: PgnImportRequest) -> PgnImportResponse:
    parsed = parse_pgn_text(body.pgn)
    # Replaying gives the final state (legal moves, outcome) through the same
    # code path as interactive moves, so imported and played games behave alike.
    replayed = replay(parsed.start_fen, [m.uci for m in parsed.moves])
    assert replayed.state is not None
    return PgnImportResponse(
        headers=parsed.headers,
        start_fen=parsed.start_fen,
        moves=[PlayedMoveOut.model_validate(m) for m in parsed.moves],
        result=parsed.result,
        errors=parsed.errors,
        has_variations=parsed.has_variations,
        state=BoardStateOut.model_validate(replayed.state),
    )


@router.post("/pgn/export", response_model=PgnExportResponse)
def pgn_export(body: PgnExportRequest) -> PgnExportResponse:
    return PgnExportResponse(pgn=export_pgn(body.start_fen, body.moves, body.headers))

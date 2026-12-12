# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Chess core: validation, identity, board state, PGN and features.

Named ``mythlab.chess`` (not ``chess``) so it never shadows python-chess.
"""

from mythlab.chess.board_state import (
    BoardState,
    LegalMove,
    MoveError,
    Outcome,
    PlayedMove,
    ReplayResult,
    describe,
    replay,
)
from mythlab.chess.features import FEATURE_VERSION, PositionFeatures, SideFeatures, extract_features
from mythlab.chess.pgn import (
    ParsedGame,
    PgnError,
    export_pgn,
    iter_games,
    iter_pgn_file,
    parse_pgn_text,
)
from mythlab.chess.positions import (
    STARTING_FEN,
    FenError,
    FenProblem,
    colour_swap,
    parse_fen,
    position_id,
    position_key,
)

__all__ = [
    "FEATURE_VERSION",
    "STARTING_FEN",
    "BoardState",
    "FenError",
    "FenProblem",
    "LegalMove",
    "MoveError",
    "Outcome",
    "ParsedGame",
    "PgnError",
    "PlayedMove",
    "PositionFeatures",
    "ReplayResult",
    "SideFeatures",
    "colour_swap",
    "describe",
    "export_pgn",
    "extract_features",
    "iter_games",
    "iter_pgn_file",
    "parse_fen",
    "parse_pgn_text",
    "position_id",
    "position_key",
    "replay",
]

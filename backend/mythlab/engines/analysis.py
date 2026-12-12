# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Capped single-position analysis, for the API and the command line.

Each request starts its own engine process and stops it afterwards. Keeping a
process warm would save roughly a second per request (mostly loading the
neural network), but a fresh process can never carry state between requests
and can never be left running by the API. Requests are capped in nodes and in
wall-clock time, and they take the engine slot, so an analysis never runs
beside a worker job that is using the engine.
"""

from __future__ import annotations

from typing import Any

import chess
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session, sessionmaker

from mythlab.config import Settings
from mythlab.database import session_scope
from mythlab.engines.logs import log_path
from mythlab.engines.profiles import (
    engine_options_for,
    get_profile,
    profile_to_dict,
    reproducibility,
)
from mythlab.engines.registry import get_engine, verify_binary
from mythlab.engines.slot import engine_slot
from mythlab.engines.uci import EngineCrashedError, EngineSession, EngineStartError, SearchLimit
from mythlab.jobs.queue import now

SLOT_WAIT_SECONDS = 2.0
MAX_MULTIPV = 5
MAX_DEPTH = 40


class AnalysisRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fen: str = Field(min_length=10, max_length=120)
    profile_id: str | None = None
    nodes: int | None = Field(default=None, ge=1_000)
    multipv: int | None = Field(default=None, ge=1, le=MAX_MULTIPV)


class AnalysisError(ValueError):
    """The request cannot be analysed as given."""


def _limit(
    profile_limit: SearchLimit, nodes: int | None, settings: Settings
) -> tuple[SearchLimit, list[str]]:
    """Apply the request override and the interactive caps; report every adjustment."""
    notes: list[str] = []
    cap = settings.engine_analyse_timeout_seconds
    kind, value = profile_limit.kind, profile_limit.value
    if nodes is not None:
        kind, value = "nodes", nodes
    if kind == "nodes" and value > settings.engine_analyse_max_nodes:
        notes.append(
            f"Node limit reduced from {value:,} to the interactive cap of {settings.engine_analyse_max_nodes:,}."
        )
        value = settings.engine_analyse_max_nodes
    if kind == "depth" and value > MAX_DEPTH:
        notes.append(f"Depth reduced from {value} to the interactive cap of {MAX_DEPTH}.")
        value = MAX_DEPTH
    if kind == "time" and value > cap * 1000:
        notes.append(f"Time reduced to the interactive cap of {cap:g} seconds.")
        value = int(cap * 1000)
    return SearchLimit(kind, value, cap), notes


def analyse(
    factory: sessionmaker[Session], settings: Settings, engine_id: str, request: AnalysisRequest
) -> dict[str, Any]:
    try:
        board = chess.Board(request.fen)
    except ValueError as exc:
        raise AnalysisError(f"Invalid FEN: {exc}") from exc
    if not board.is_valid():
        raise AnalysisError("The position is not legal, so it cannot be analysed.")
    if board.is_game_over(claim_draw=False):
        raise AnalysisError("The game is over in this position; there is nothing to analyse.")

    with session_scope(factory) as session:
        engine = get_engine(session, engine_id)
        path = verify_binary(session, engine)
        profile = get_profile(session, engine, request.profile_id)
        options = engine_options_for(profile, engine)
        profile_info = profile_to_dict(profile, engine)
        engine_info = {
            "id": engine.id,
            "display_name": engine.display_name,
            "uci_id_name": engine.uci_id_name,
            "binary_sha256": engine.binary_sha256,
        }
        base_limit = SearchLimit(profile.limit_type, int(profile.limit_value), 0)  # type: ignore[arg-type]
        multipv = request.multipv or min(profile.multipv, MAX_MULTIPV)

    limit, notes = _limit(base_limit, request.nodes, settings)
    error: str | None = None
    succeeded = False
    try:
        with (
            engine_slot(settings, holder="an analysis request", wait_seconds=SLOT_WAIT_SECONDS),
            EngineSession(path, options, log_file=log_path(settings, engine_id)) as session_engine,
        ):
            result = session_engine.analyse(board, limit, multipv)
            stats = session_engine.stats
            sent = dict(session_engine.sent_options)
        succeeded = True
    except (EngineStartError, EngineCrashedError) as exc:
        error = str(exc)
        raise
    finally:
        # Only engine failures are recorded; a busy slot says nothing about the engine.
        if succeeded or error is not None:
            with session_scope(factory) as session:
                engine = get_engine(session, engine_id)
                if succeeded:
                    engine.last_ok_at = now()
                    engine.last_error = None
                    get_profile(session, engine, profile_info["id"]).used_at = now()
                else:
                    engine.last_error = (error or "")[:2000]

    threads = int(sent.get("Threads", 1))
    reproducible, reasons = reproducibility(threads, limit.kind)
    if result["stopped_by"] == "time_cap":
        reproducible = False
        reasons.append("The search was stopped by the time cap before reaching its limit.")
    if request.nodes is not None or request.multipv is not None or notes:
        notes.append(
            "Settings differ from the stored profile, so this result does not belong to it."
        )
    return {
        "fen": board.fen(),
        "turn": "white" if board.turn else "black",
        "engine": engine_info,
        "profile": profile_info,
        "limit": {"type": limit.kind, "value": limit.value, "cap_seconds": limit.cap_seconds},
        "multipv": multipv,
        "options_sent": sent,
        "lines": result["lines"],
        "wall_ms": result["wall_ms"],
        "stopped_by": result["stopped_by"],
        "reproducible": reproducible,
        "reproducibility_notes": reasons,
        "notes": notes,
        "engine_peak_rss_mb": round(stats.peak_rss_mb, 1),
        "restarts": stats.restarts,
    }

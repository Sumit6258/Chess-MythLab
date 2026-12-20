# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""The run job: one engine evaluation per unit and arm, stored as trials.

Resume is idempotent by construction. The job reads which trials exist, skips
them, and inserts each new trial with INSERT OR IGNORE on the unique
(run_id, item_key) index, committing after every evaluation. A worker that is
killed at any moment therefore loses at most the evaluation in flight; the
resumed job evaluates exactly the missing items, and nothing is stored twice.

Every search follows the profile (node limit, one thread, MultiPV) with a
cleared engine state, through the same ``EngineSession`` used by the engine
checks. Scores are converted to the side that owns the pieces under study
(methodology 5.1), so arms compare directly.
"""

from __future__ import annotations

import json
from typing import Any

import chess
from sqlalchemy import insert, select

from mythlab.config import Settings
from mythlab.database import session_scope
from mythlab.database.models import (
    EngineProfileRecord,
    EngineRecord,
    ExperimentPositionRecord,
    ExperimentRecord,
    RunRecord,
    TrialRecord,
)
from mythlab.engines.logs import log_path
from mythlab.engines.profiles import engine_options_for, profile_to_dict, search_limit
from mythlab.engines.registry import verify_binary
from mythlab.engines.slot import engine_slot
from mythlab.engines.uci import EngineSession
from mythlab.jobs.queue import now
from mythlab.jobs.worker import JobContext, register
from mythlab.provenance.fingerprint import run_fingerprint
from mythlab.simulation.runs import RUN_JOB, readiness


class RunJobError(RuntimeError):
    """A run cannot continue; the message says why."""


def item_key(pair_id: str, arm: str) -> str:
    return f"{pair_id}:{arm}"


def owner_view(line: dict[str, Any], turn: chess.Color, owner: chess.Color) -> dict[str, Any]:
    """Scores of the best line from the owner's side (the engine reports the mover's)."""
    wdl = line.get("wdl")
    if not wdl:
        raise RunJobError("The engine returned no score for a position.")
    w, d, loss = (int(x) for x in wdl)
    cp, mate = line.get("score_cp"), line.get("score_mate")
    if owner != turn:
        w, loss = loss, w
        cp = -cp if cp is not None else None
        mate = -mate if mate is not None else None
    return {
        "score_cp": cp,
        "score_mate": mate,
        "wdl_w": w,
        "wdl_d": d,
        "wdl_l": loss,
        "expected_score": round((w + 0.5 * d) / (w + d + loss), 6),
    }


def _load(ctx: JobContext, settings: Settings, run_id: str) -> dict[str, Any]:
    with session_scope(ctx.factory) as session:
        run = session.get(RunRecord, run_id)
        if run is None:
            raise RunJobError(f"Run {run_id} does not exist.")
        experiment = session.get(ExperimentRecord, run.experiment_id)
        if experiment is None:
            raise RunJobError(f"The experiment of run {run_id} no longer exists.")
        check = readiness(session, experiment, run.purpose, run.engine_profile_id)  # type: ignore[arg-type]
        if not check["ready"]:
            raise RunJobError(f"Run {run_id} cannot continue: {check['reason']}")
        profile = session.get(EngineProfileRecord, run.engine_profile_id)
        assert profile is not None
        engine = session.get(EngineRecord, profile.engine_id)
        assert engine is not None
        path = verify_binary(session, engine)  # refuses a binary whose hash changed
        positions = [
            {
                "pair_id": p.pair_id,
                "arm": p.arm,
                "fen": p.fen,
                "position_id": p.position_id,
                "owner": json.loads(p.features_json).get("owner", "w"),
            }
            for p in session.scalars(
                select(ExperimentPositionRecord)
                .where(ExperimentPositionRecord.experiment_id == experiment.id)
                .order_by(ExperimentPositionRecord.pair_id, ExperimentPositionRecord.arm)
            )
        ]
        done = set(
            session.scalars(select(TrialRecord.item_key).where(TrialRecord.run_id == run_id))
        )
        return {
            "path": path,
            "options": engine_options_for(profile, engine),
            "limit": search_limit(profile, settings.engine_job_timeout_seconds),
            "multipv": profile.multipv,
            "profile": profile_to_dict(profile, engine),
            "engine": {
                "id": engine.id,
                "display_name": engine.display_name,
                "uci_id_name": engine.uci_id_name,
                "binary_sha256": engine.binary_sha256,
            },
            "positions": positions,
            "done": done,
        }


def _store(ctx: JobContext, run_id: str, position: dict[str, Any], result: dict[str, Any]) -> None:
    board = chess.Board(position["fen"])
    owner = chess.WHITE if position["owner"] == "w" else chess.BLACK
    line = result["lines"][0]
    row = {
        "run_id": run_id,
        "item_key": item_key(position["pair_id"], position["arm"]),
        "pair_id": position["pair_id"],
        "arm": position["arm"],
        "position_id": position["position_id"],
        "fen": position["fen"],
        "colour_perspective": position["owner"],
        **owner_view(line, board.turn, owner),
        "wdl_source": line.get("wdl_source") or "engine",
        "depth": line.get("depth"),
        "nodes": line.get("nodes"),
        "time_ms": line.get("time_ms"),
        "best_move_uci": line.get("best_move"),
        "pv_uci": " ".join(line.get("pv_uci") or []),
        "stopped_by": result.get("stopped_by", "limit"),
        "created_at": now(),
    }
    with session_scope(ctx.factory) as session:
        session.execute(insert(TrialRecord).prefix_with("OR IGNORE").values(**row))


@register(RUN_JOB)
def run_experiment(ctx: JobContext, payload: dict[str, Any], settings: Settings) -> dict[str, Any]:
    if settings.is_public:
        raise RunJobError("Experiment runs happen only in the local research lab.")
    run_id = str(payload["run_id"])
    c = _load(ctx, settings, run_id)
    positions: list[dict[str, Any]] = c["positions"]
    total = len(positions)
    todo = [p for p in positions if item_key(p["pair_id"], p["arm"]) not in c["done"]]
    done = total - len(todo)
    resumed = done > 0
    ctx.progress(done, total, unit="evaluations", note="starting the engine", force=True)
    sent: dict[str, Any] = {}
    engine_id: dict[str, str] = {}
    if todo:
        with (
            engine_slot(
                settings,
                holder=f"worker job {ctx.job_id}",
                wait_seconds=settings.engine_analyse_timeout_seconds + 5,
            ),
            EngineSession(
                c["path"], c["options"], log_file=log_path(settings, c["engine"]["id"])
            ) as engine,
        ):
            engine_id = dict(engine.id)
            for position in todo:
                ctx.check_stop()
                result = engine.analyse(chess.Board(position["fen"]), c["limit"], c["multipv"])
                _store(ctx, run_id, position, result)
                done += 1
                ctx.progress(
                    done,
                    total,
                    unit="evaluations",
                    note=f"unit {position['pair_id']}, arm {position['arm']}",
                )
            sent = dict(engine.sent_options)
    return _finish(ctx, run_id, c, sent=sent, engine_id=engine_id, resumed=resumed)


def _finish(
    ctx: JobContext,
    run_id: str,
    c: dict[str, Any],
    *,
    sent: dict[str, Any],
    engine_id: dict[str, str],
    resumed: bool,
) -> dict[str, Any]:
    with session_scope(ctx.factory) as session:
        run = session.get(RunRecord, run_id)
        assert run is not None
        stored = list(session.scalars(select(TrialRecord).where(TrialRecord.run_id == run_id)))
        if len(stored) != run.expected_trials:
            raise RunJobError(
                f"Run {run_id} has {len(stored)} of {run.expected_trials} trials after its last "
                "position; resume it to evaluate the rest."
            )
        fingerprint = json.loads(run.fingerprint_json)
        fingerprint.update(
            {
                "engine": c["engine"] | ({"uci_id": engine_id} if engine_id else {}),
                "profile": c["profile"],
                "limit": {"kind": c["limit"].kind, "value": c["limit"].value},
                "multipv": c["multipv"],
                **({"options_sent": sent} if sent else {}),
                "finished_with": run_fingerprint(),
            }
        )
        # Status, finish time and fingerprint are the only fields that change on a run.
        run.fingerprint_json = json.dumps(fingerprint, sort_keys=True, default=str)
        run.status = "complete"
        run.finished_at = now()
        profile = session.get(EngineProfileRecord, run.engine_profile_id)
        if profile is not None:
            profile.used_at = now()
        capped = sum(1 for t in stored if t.stopped_by != "limit")
        sources = sorted({t.wdl_source for t in stored})
        return {
            "run_id": run_id,
            "trials": len(stored),
            "resumed": resumed,
            "stopped_by_time_cap": capped,
            "wdl_sources": sources,
        }

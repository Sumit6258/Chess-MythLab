# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Engine benchmark and determinism check, run as background jobs.

**Benchmark.** Searches each reference position to a fixed node count with the
profile's threads and hash, and reports nodes per second, engine start-up
time and peak engine memory. From the measured speed it estimates how long
evaluations at common budgets take on this machine, replacing the planning
figures in docs/architecture/HARDWARE_AND_STORAGE.md.

**Determinism check.** The methodology assumes that the same position, node
limit and cleared hash give the same answer every time. This check tests the
assumption instead of trusting it: each reference position is searched
several times in one engine process (with ``ucinewgame`` before each search)
and once more in a freshly started process. The check passes when every run
returns the same best move and score. A profile with a time limit or several
threads is expected to fail; the result says why.

Both jobs restart from the beginning when resumed. They take minutes, and a
benchmark is only meaningful as one uninterrupted measurement.
"""

from __future__ import annotations

import json
import os
import platform
import time
from typing import Any, Literal

import chess
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from mythlab.config import Settings
from mythlab.database import (
    EngineCheckRecord,
    EngineProfileRecord,
    EngineRecord,
    make_engine,
    make_session_factory,
    session_scope,
)
from mythlab.engines.logs import log_path
from mythlab.engines.positions import REFERENCE_SET_VERSION, reference_positions
from mythlab.engines.profiles import (
    engine_options_for,
    get_profile,
    profile_to_dict,
    reproducibility,
    search_limit,
)
from mythlab.engines.registry import EngineRegistryError, get_engine, verify_binary
from mythlab.engines.slot import engine_slot
from mythlab.engines.uci import EngineSession, SearchLimit
from mythlab.jobs.queue import enqueue, new_id, now
from mythlab.jobs.worker import JobContext, register
from mythlab.provenance import run_fingerprint

BENCH_JOB = "engine.bench"
DETERMINISM_JOB = "engine.determinism"
DEFAULT_BENCH_NODES = 500_000
DEFAULT_REPETITIONS = 3
ESTIMATE_BUDGETS = (50_000, 200_000, 1_000_000)


class CheckRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["bench", "determinism"]
    profile_id: str | None = None
    nodes: int = Field(default=DEFAULT_BENCH_NODES, ge=10_000, le=20_000_000)
    repetitions: int = Field(default=DEFAULT_REPETITIONS, ge=2, le=10)


def queue_check(session: Session, engine_id: str, request: CheckRequest) -> str:
    """Queue a benchmark or determinism check and return the job ID."""
    engine = get_engine(session, engine_id)
    if engine.status != "active":
        raise EngineRegistryError(f"{engine.display_name} is retired.")
    profile = get_profile(session, engine, request.profile_id)
    what = "Benchmark" if request.kind == "bench" else "Determinism check"
    payload = {
        "engine_id": engine.id,
        "profile_id": profile.id,
        "nodes": request.nodes,
        "repetitions": request.repetitions,
        "label": f"{what}: {engine.display_name} ({profile.name})",
    }
    job = enqueue(session, BENCH_JOB if request.kind == "bench" else DETERMINISM_JOB, payload)
    return job.id


def _load(settings: Settings, payload: dict[str, Any]) -> tuple[Any, dict[str, Any]]:
    factory = make_session_factory(make_engine(settings))
    with session_scope(factory) as session:
        engine = get_engine(session, payload["engine_id"])
        path = verify_binary(session, engine)
        profile = get_profile(session, engine, payload["profile_id"])
        context = {
            "path": path,
            "options": engine_options_for(profile, engine),
            "profile": profile_to_dict(profile, engine),
            "engine": {
                "id": engine.id,
                "display_name": engine.display_name,
                "uci_id_name": engine.uci_id_name,
                "binary_sha256": engine.binary_sha256,
            },
            "limit": search_limit(profile, settings.engine_job_timeout_seconds),
        }
    return factory, context


def _machine() -> dict[str, Any]:
    return {
        "os": f"{platform.system()} {platform.release()}",
        "machine": platform.machine(),
        "processor": platform.processor() or None,
        "logical_cores": os.cpu_count(),
    }


def _save(
    factory: Any,
    ctx: JobContext,
    *,
    payload: dict[str, Any],
    kind: str,
    passed: bool | None,
    summary: str,
    result: dict[str, Any],
) -> dict[str, Any]:
    with session_scope(factory) as session:
        check = EngineCheckRecord(
            id=new_id("chk"),
            engine_id=payload["engine_id"],
            profile_id=payload["profile_id"],
            kind=kind,
            job_id=ctx.job_id,
            passed=passed,
            summary=summary[:300],
            result_json=json.dumps(result, sort_keys=True),
            created_at=now(),
        )
        session.add(check)
        engine = session.get(EngineRecord, payload["engine_id"])
        if engine is not None:
            engine.last_ok_at = now()
            engine.last_error = None
        profile = session.get(EngineProfileRecord, payload["profile_id"])
        if profile is not None:
            profile.used_at = now()
    return {"check_id": check.id, "passed": passed, "summary": summary}


@register(BENCH_JOB)
def run_bench(ctx: JobContext, payload: dict[str, Any], settings: Settings) -> dict[str, Any]:
    factory, c = _load(settings, payload)
    nodes = int(payload.get("nodes") or DEFAULT_BENCH_NODES)
    limit = SearchLimit("nodes", nodes, settings.engine_job_timeout_seconds)
    positions = reference_positions()
    rows: list[dict[str, Any]] = []
    ctx.progress(0, len(positions), unit="positions", note="starting the engine", force=True)
    with engine_slot(
        settings,
        holder=f"worker job {ctx.job_id}",
        wait_seconds=settings.engine_analyse_timeout_seconds + 5,
    ):
        started = time.monotonic()
        with EngineSession(
            c["path"], c["options"], log_file=log_path(settings, payload["engine_id"])
        ) as engine:
            start_ms = round((time.monotonic() - started) * 1000)
            for index, ref in enumerate(positions):
                ctx.check_stop()
                result = engine.analyse(chess.Board(ref.fen), limit, 1)
                line = result["lines"][0]
                rows.append(
                    {
                        "name": ref.name,
                        "fen": ref.fen,
                        "nodes": line["nodes"],
                        "depth": line["depth"],
                        "time_ms": line["time_ms"],
                        "wall_ms": result["wall_ms"],
                        "nps": line["nps"],
                        "best_move": line["best_move"],
                        "stopped_by": result["stopped_by"],
                    }
                )
                ctx.progress(index + 1, len(positions), unit="positions", note=ref.name)
            stats = engine.stats
            sent = dict(engine.sent_options)

    total_nodes = sum(r["nodes"] or 0 for r in rows)
    engine_ms = sum(r["time_ms"] or r["wall_ms"] for r in rows)
    nps = round(total_nodes / (engine_ms / 1000)) if engine_ms else 0
    estimates = {str(b): round(b / nps, 3) if nps else None for b in ESTIMATE_BUDGETS}
    profile = c["profile"]
    per_hour = None
    if profile["limit_type"] == "nodes" and nps:
        per_hour = round(3600 / (profile["limit_value"] / nps + 0.002))
    result = {
        "kind": "bench",
        "engine": c["engine"],
        "profile": profile,
        "options_sent": sent,
        "nodes_per_position": nodes,
        "reference_set_version": REFERENCE_SET_VERSION,
        "positions": rows,
        "total_nodes": total_nodes,
        "engine_time_ms": engine_ms,
        "nodes_per_second": nps,
        "engine_start_ms": start_ms,
        "engine_peak_rss_mb": round(stats.peak_rss_mb, 1),
        "restarts": stats.restarts,
        "seconds_per_evaluation": estimates,
        "evaluations_per_hour_at_profile_limit": per_hour,
        "machine": _machine(),
        "fingerprint": run_fingerprint(),
    }
    threads = sent.get("Threads", 1)
    summary = (
        f"{nps / 1e6:.2f} million nodes per second with {threads} thread(s) and "
        f"{sent.get('Hash', 'default')} MB hash; engine peak {stats.peak_rss_mb:.0f} MB"
    )
    return _save(
        factory, ctx, payload=payload, kind="bench", passed=None, summary=summary, result=result
    )


def _run_key(result: dict[str, Any]) -> dict[str, Any]:
    """The parts of a search result that must not change between runs."""
    return {
        "lines": [
            {
                k: line[k]
                for k in ("best_move", "score_cp", "score_mate", "depth", "nodes", "pv_uci")
            }
            for line in result["lines"]
        ],
        "stopped_by": result["stopped_by"],
    }


@register(DETERMINISM_JOB)
def run_determinism(ctx: JobContext, payload: dict[str, Any], settings: Settings) -> dict[str, Any]:
    factory, c = _load(settings, payload)
    limit: SearchLimit = c["limit"]
    profile = c["profile"]
    multipv = int(profile["multipv"])
    repetitions = int(payload.get("repetitions") or DEFAULT_REPETITIONS)
    positions = reference_positions()
    log_file = log_path(settings, payload["engine_id"])
    rows: list[dict[str, Any]] = []
    ctx.progress(0, len(positions), unit="positions", note="starting the engine", force=True)
    with (
        engine_slot(
            settings,
            holder=f"worker job {ctx.job_id}",
            wait_seconds=settings.engine_analyse_timeout_seconds + 5,
        ),
        EngineSession(c["path"], c["options"], log_file=log_file) as engine,
    ):
        for index, ref in enumerate(positions):
            ctx.check_stop()
            board = chess.Board(ref.fen)
            runs = [_run_key(engine.analyse(board, limit, multipv)) for _ in range(repetitions)]
            with EngineSession(c["path"], c["options"], log_file=log_file) as fresh:
                runs.append(_run_key(fresh.analyse(board, limit, multipv)))
            tops = {
                (r["lines"][0]["best_move"], r["lines"][0]["score_cp"], r["lines"][0]["score_mate"])
                for r in runs
            }
            rows.append(
                {
                    "name": ref.name,
                    "fen": ref.fen,
                    "same_move_and_score": len(tops) == 1,
                    "identical": all(r == runs[0] for r in runs),
                    "time_capped": any(r["stopped_by"] == "time_cap" for r in runs),
                    "runs": [
                        {
                            "process": "fresh" if i == repetitions else "same",
                            **r["lines"][0],
                            "stopped_by": r["stopped_by"],
                        }
                        for i, r in enumerate(runs)
                    ],
                }
            )
            ctx.progress(index + 1, len(positions), unit="positions", note=ref.name)
        stats = engine.stats
        sent = dict(engine.sent_options)

    agreeing = sum(1 for r in rows if r["same_move_and_score"] and not r["time_capped"])
    fully = sum(1 for r in rows if r["identical"])
    passed = agreeing == len(rows)
    expected_ok, reasons = reproducibility(int(sent.get("Threads", 1)), limit.kind)
    if passed and expected_ok:
        summary = (
            f"Deterministic: same best move and score in all {len(rows)} positions "
            f"({repetitions} repeats plus a fresh process each); fully identical in {fully}."
        )
    elif passed:
        summary = (
            f"Same best move and score in all {len(rows)} positions in this run (fully identical in {fully}), "
            "but this profile is not reproducible in general: " + " ".join(reasons)
        )
    else:
        summary = f"Not deterministic: results differed in {len(rows) - agreeing} of {len(rows)} positions."
        if not expected_ok:
            summary += " Expected for this profile: " + " ".join(reasons)
    # A profile that cannot be reproducible never passes, even when one run happened to agree.
    passed = passed and expected_ok
    result = {
        "kind": "determinism",
        "engine": c["engine"],
        "profile": profile,
        "options_sent": sent,
        "limit": {"type": limit.kind, "value": limit.value},
        "multipv": multipv,
        "repetitions": repetitions,
        "reference_set_version": REFERENCE_SET_VERSION,
        "positions": rows,
        "positions_agreeing": agreeing,
        "positions_fully_identical": fully,
        "profile_expected_reproducible": expected_ok,
        "profile_notes": reasons,
        "engine_peak_rss_mb": round(stats.peak_rss_mb, 1),
        "restarts": stats.restarts,
        "machine": _machine(),
        "fingerprint": run_fingerprint(),
    }
    return _save(
        factory,
        ctx,
        payload=payload,
        kind="determinism",
        passed=passed,
        summary=summary,
        result=result,
    )

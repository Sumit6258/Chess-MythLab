# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Analyses of experiment runs: loading trials, storing results, reproducing them.

An analysis reads the experiment's complete primary run (and its complete
budget sensitivity run, when one exists), computes the result with
``evidence.analysis`` and stores it with the exact method. Re-analysing adds
a new record; the latest one is the experiment's current result.

``reproduce`` repeats an analysis from the stored trials and compares every
number with the stored result. With ``sample`` it also asks the engine again
for a seeded sample of positions and compares each score with its trial.
"""

from __future__ import annotations

import json
import random
from typing import Any

import chess
from sqlalchemy import select
from sqlalchemy.orm import Session

import mythlab
from mythlab.config import Settings
from mythlab.database import session_scope
from mythlab.database.models import (
    AnalysisRecord,
    EngineProfileRecord,
    EngineRecord,
    ExperimentPositionRecord,
    ExperimentRecord,
    JobRecord,
    RunRecord,
    TrialRecord,
)
from mythlab.engines.registry import iso
from mythlab.evidence import analysis as an
from mythlab.jobs.queue import ACTIVE, enqueue, new_id, now
from mythlab.jobs.worker import JobContext, register
from mythlab.provenance.fingerprint import code_version
from mythlab.simulation.runs import run_of, spec_of

ANALYSE_JOB = "experiment.analyse"


class AnalysisError(ValueError):
    """An analysis cannot be made, with a message fit for the lab owner."""


def load_units(session: Session, run: RunRecord) -> list[an.Unit]:
    """Units whose every arm has a trial in ``run``, in unit order."""
    experiment = session.get(ExperimentRecord, run.experiment_id)
    assert experiment is not None
    arms = [arm.id for arm in spec_of(experiment).arms]
    trials = {
        (t.pair_id, t.arm): t
        for t in session.scalars(select(TrialRecord).where(TrialRecord.run_id == run.id))
    }
    by_pair: dict[str, list[ExperimentPositionRecord]] = {}
    for position in session.scalars(
        select(ExperimentPositionRecord)
        .where(ExperimentPositionRecord.experiment_id == experiment.id)
        .order_by(ExperimentPositionRecord.pair_id, ExperimentPositionRecord.arm)
    ):
        by_pair.setdefault(position.pair_id, []).append(position)
    units = []
    for pair_id, rows in by_pair.items():
        if any((pair_id, arm) not in trials for arm in arms):
            continue
        features = json.loads(rows[0].features_json)
        units.append(
            an.Unit(
                pair_id=pair_id,
                group_id=rows[0].group_id,
                scores={arm: trials[(pair_id, arm)].expected_score for arm in arms},
                cps={arm: trials[(pair_id, arm)].score_cp for arm in arms},
                mates={arm: trials[(pair_id, arm)].score_mate for arm in arms},
                fens={arm: trials[(pair_id, arm)].fen for arm in arms},
                features={
                    k: features.get(k) for k in ("material_signature", "phase", "openness_index")
                },
            )
        )
    return units


def _conditions(session: Session, experiment: ExperimentRecord, run: RunRecord) -> dict[str, Any]:
    spec = spec_of(experiment)
    fingerprint = json.loads(run.fingerprint_json)
    profile = fingerprint.get("profile") or {}
    engine = fingerprint.get("engine") or {}
    trials = list(session.scalars(select(TrialRecord).where(TrialRecord.run_id == run.id)))
    return {
        "datasets": list(spec.population.datasets),
        "origin": list(spec.population.origin),
        "filters": spec.population.filters,
        "evaluator": {
            "kind": "engine",
            "engine": engine.get("uci_id_name"),
            "binary_sha256": engine.get("binary_sha256"),
            "limit_type": profile.get("limit_type"),
            "limit_value": profile.get("limit_value"),
            "threads": profile.get("threads"),
            "hash_mb": profile.get("hash_mb"),
            "multipv": profile.get("multipv"),
            "options_sent": fingerprint.get("options_sent"),
        },
        "wdl_sources": sorted({t.wdl_source for t in trials}),
        "trials_stopped_by_time_cap": sum(1 for t in trials if t.stopped_by != "limit"),
        "run_id": run.id,
        "run_finished_at": iso(run.finished_at),
        "code": fingerprint.get("finished_with", fingerprint).get("code"),
    }


def compute(
    session: Session, experiment: ExperimentRecord, *, replicates: int = an.REPLICATES
) -> tuple[dict[str, Any], dict[str, Any], RunRecord, RunRecord | None]:
    """The method and result for the experiment's runs, without storing anything."""
    primary = run_of(session, experiment.id, "primary")
    if primary is None or primary.status != "complete":
        raise AnalysisError(f"{experiment.id} has no complete primary run to analyse.")
    sensitivity = run_of(session, experiment.id, "sensitivity_budget")
    if sensitivity is not None and sensitivity.status != "complete":
        sensitivity = None
    spec = spec_of(experiment)
    units = load_units(session, primary)
    if not units:
        raise AnalysisError(f"Run {primary.id} has no complete units.")
    lock = json.loads(experiment.lock_report_json or "{}")
    result = an.analyse(
        spec,
        units,
        lock,
        expected_units=experiment.unit_count,
        sensitivity_units=load_units(session, sensitivity) if sensitivity else None,
        conditions=_conditions(session, experiment, primary),
        replicates=replicates,
    )
    method = an.method(spec, replicates)
    method["experiment"] = {"id": experiment.id, "spec_sha256": experiment.spec_sha256}
    return method, result, primary, sensitivity


def _code_label() -> str:
    info = code_version()
    commit = info.get("git_commit")
    version = str(info.get("package_version") or mythlab.__version__)
    label = f"{version}+{str(commit)[:12]}" if commit else version
    return (label + (".dirty" if info.get("dirty") else ""))[:40]


def store_analysis(
    session: Session, experiment: ExperimentRecord, *, replicates: int = an.REPLICATES
) -> AnalysisRecord:
    method, result, primary, sensitivity = compute(session, experiment, replicates=replicates)
    record = AnalysisRecord(
        id=new_id("ana"),
        run_id=primary.id,
        sensitivity_run_id=sensitivity.id if sensitivity else None,
        experiment_id=experiment.id,
        classification=str(result["classification"]),
        method_json=json.dumps(method, sort_keys=True),
        results_json=json.dumps(result, sort_keys=True),
        code_version=_code_label(),
        created_at=now(),
    )
    session.add(record)
    session.flush()
    return record


def latest_analysis(session: Session, experiment_id: str) -> AnalysisRecord | None:
    return session.scalars(
        select(AnalysisRecord)
        .where(AnalysisRecord.experiment_id == experiment_id)
        .order_by(AnalysisRecord.created_at.desc(), AnalysisRecord.id.desc())
    ).first()


def analysis_to_dict(record: AnalysisRecord) -> dict[str, Any]:
    return {
        "id": record.id,
        "experiment_id": record.experiment_id,
        "run_id": record.run_id,
        "sensitivity_run_id": record.sensitivity_run_id,
        "classification": record.classification,
        "code_version": record.code_version,
        "created_at": iso(record.created_at),
        "method": json.loads(record.method_json),
        "results": json.loads(record.results_json),
    }


def enqueue_analysis(
    session: Session, experiment: ExperimentRecord, owner_id: str = "local"
) -> str:
    active = session.scalars(
        select(RunRecord).where(
            RunRecord.experiment_id == experiment.id, RunRecord.status == "in_progress"
        )
    ).first()
    primary = run_of(session, experiment.id, "primary")
    if primary is None or primary.status != "complete":
        raise AnalysisError(f"{experiment.id} has no complete primary run to analyse.")
    if active is not None and active.job_id:
        job = session.get(JobRecord, active.job_id)
        if job is not None and job.status in ACTIVE:
            raise AnalysisError(
                f"Run {active.id} is still evaluating; analyse once it has finished."
            )
    queued = enqueue(
        session,
        ANALYSE_JOB,
        {"experiment_id": experiment.id, "label": f"{experiment.id} analysis"},
        owner_id=owner_id,
    )
    return queued.id


@register(ANALYSE_JOB)
def run_analysis(ctx: JobContext, payload: dict[str, Any], settings: Settings) -> dict[str, Any]:
    if settings.is_public:
        raise AnalysisError("Analyses run only in the local research lab.")
    ctx.progress(0, 1, unit="analyses", note="computing intervals and tests", force=True)
    with session_scope(ctx.factory) as session:
        experiment = session.get(ExperimentRecord, payload["experiment_id"])
        if experiment is None:
            raise AnalysisError(f"Experiment {payload['experiment_id']} does not exist.")
        record = store_analysis(session, experiment)
        result = {"analysis_id": record.id, "classification": record.classification}
    # Progress is written in its own transaction, so only after this one has committed.
    ctx.progress(1, 1, unit="analyses", note=result["classification"], force=True)
    return result


# ------------------------------------------------------------------ reproduce


def _differences(stored: Any, fresh: Any, path: str = "") -> list[str]:
    if isinstance(stored, dict) and isinstance(fresh, dict):
        out = []
        for key in sorted(set(stored) | set(fresh)):
            out += _differences(stored.get(key), fresh.get(key), f"{path}.{key}" if path else key)
        return out
    if isinstance(stored, list) and isinstance(fresh, list) and len(stored) == len(fresh):
        out = []
        for i, (a, b) in enumerate(zip(stored, fresh, strict=True)):
            out += _differences(a, b, f"{path}[{i}]")
        return out
    return [] if stored == fresh else [path or "(root)"]


def reproduce_analysis(session: Session, analysis_id: str) -> dict[str, Any]:
    """Repeat a stored analysis from its trials and list every number that differs."""
    record = session.get(AnalysisRecord, analysis_id)
    if record is None:
        raise AnalysisError(f"No analysis {analysis_id}.")
    experiment = session.get(ExperimentRecord, record.experiment_id)
    assert experiment is not None
    method = json.loads(record.method_json)
    replicates = int(method["bootstrap"]["replicates"])
    fresh_method, fresh, primary, _ = compute(session, experiment, replicates=replicates)
    if primary.id != record.run_id:
        raise AnalysisError("The experiment's primary run is not the one this analysis used.")
    stored = json.loads(record.results_json)
    fresh = json.loads(json.dumps(fresh, sort_keys=True))
    differences = _differences(stored, fresh) + [
        f"method.{d}" for d in _differences(method, json.loads(json.dumps(fresh_method)))
    ]
    return {
        "analysis_id": record.id,
        "identical": not differences,
        "differences": differences[:50],
        "classification": record.classification,
    }


def resample_trials(
    session: Session, settings: Settings, run_id: str, sample: int, seed: int = 0
) -> dict[str, Any]:
    """Search a seeded sample of a run's positions again and compare with the trials."""
    from mythlab.engines.logs import log_path  # noqa: PLC0415
    from mythlab.engines.profiles import engine_options_for, search_limit  # noqa: PLC0415
    from mythlab.engines.registry import verify_binary  # noqa: PLC0415
    from mythlab.engines.slot import engine_slot  # noqa: PLC0415
    from mythlab.engines.uci import EngineSession  # noqa: PLC0415
    from mythlab.simulation.jobs import owner_view  # noqa: PLC0415

    run = session.get(RunRecord, run_id)
    if run is None:
        raise AnalysisError(f"No run {run_id}.")
    profile = session.get(EngineProfileRecord, run.engine_profile_id)
    assert profile is not None
    engine = session.get(EngineRecord, profile.engine_id)
    assert engine is not None
    path = verify_binary(session, engine)
    trials = list(
        session.scalars(
            select(TrialRecord).where(TrialRecord.run_id == run_id).order_by(TrialRecord.item_key)
        )
    )
    chooser = random.Random(f"{seed}:{run_id}:resample")  # noqa: S311 - reproducibility, not security
    picked = chooser.sample(trials, min(sample, len(trials)))
    limit = search_limit(profile, settings.engine_job_timeout_seconds)
    mismatches = []
    with (
        engine_slot(settings, holder="reproduce", wait_seconds=5),
        EngineSession(
            path, engine_options_for(profile, engine), log_file=log_path(settings, engine.id)
        ) as session_engine,
    ):
        for trial in picked:
            board = chess.Board(trial.fen)
            owner = chess.WHITE if trial.colour_perspective == "w" else chess.BLACK
            line = session_engine.analyse(board, limit, profile.multipv)["lines"][0]
            again = owner_view(line, board.turn, owner)
            if (
                again["expected_score"] != trial.expected_score
                or line.get("best_move") != trial.best_move_uci
            ):
                mismatches.append(
                    {
                        "item_key": trial.item_key,
                        "stored": {
                            "expected_score": trial.expected_score,
                            "best_move": trial.best_move_uci,
                        },
                        "again": {
                            "expected_score": again["expected_score"],
                            "best_move": line.get("best_move"),
                        },
                    }
                )
    return {"run_id": run_id, "sampled": len(picked), "mismatches": mismatches}

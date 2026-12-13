# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Experiments: drafts, live counts, previews, locking, versions and verification.

Lifecycle:

1. ``create_experiment`` builds a draft spec from a template and parameters.
2. ``update_draft`` replaces a draft's spec (validated, still matching its
   template). Drafts can be counted and previewed against real datasets.
3. ``lock_experiment`` checks the evaluator (a reproducible profile with a
   passed determinism check on this server), draws every unit with the spec's
   seed, stores all positions of all arms, computes the SHA-256 of the
   canonical spec and freezes the row. The ORM and SQLite triggers both refuse
   later changes.
4. ``new_version`` copies a locked spec into a new draft (``.v2``, ``.v3``...).
5. ``verify_experiment`` recomputes the hash and draws the units again from
   the datasets, proving that the stored positions are exactly what the spec
   produces.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from pydantic import ValidationError
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from mythlab.compiler import population
from mythlab.compiler.spec import ExperimentSpec, canonical_json, spec_dict, spec_sha256
from mythlab.compiler.templates import (
    TemplateError,
    build_spec,
    check_against_template,
    get_template,
)
from mythlab.config import Settings
from mythlab.database.models import (
    DatasetRecord,
    EngineCheckRecord,
    EngineProfileRecord,
    EngineRecord,
    ExperimentLockedError,
    ExperimentPositionRecord,
    ExperimentRecord,
)
from mythlab.engines.profiles import profile_to_dict
from mythlab.jobs.queue import now
from mythlab.position_foundry.service import availability

MAX_PREVIEW = 24
# A preview stops after this many candidates even if few passed the checks.
MAX_PREVIEW_CANDIDATES = 2_000


class ExperimentError(ValueError):
    """The request cannot be carried out. The message says why."""


def _errors(exc: ValidationError) -> str:
    parts = []
    for error in exc.errors()[:6]:
        where = ".".join(str(p) for p in error["loc"]) or "spec"
        parts.append(f"{where}: {error['msg']}")
    return "Invalid experiment spec. " + "; ".join(parts)


def parse_spec(data: dict[str, Any]) -> ExperimentSpec:
    try:
        return ExperimentSpec.model_validate(data)
    except ValidationError as exc:
        raise ExperimentError(_errors(exc)) from None


def stored_spec(record: ExperimentRecord) -> ExperimentSpec:
    return ExperimentSpec.model_validate(json.loads(record.spec_json))


def next_hypothesis_id(session: Session) -> str:
    count = session.scalar(select(func.count(func.distinct(ExperimentRecord.hypothesis_id)))) or 0
    candidate = int(count) + 1
    while session.scalar(
        select(ExperimentRecord.id).where(ExperimentRecord.hypothesis_id == f"MYTH-{candidate:04d}")
    ):
        candidate += 1
    return f"MYTH-{candidate:04d}"


# ------------------------------------------------------------------ inputs


def dataset_dirs(
    session: Session, settings: Settings, spec: ExperimentSpec, owners: list[str] | None
) -> dict[str, Path]:
    """The folders of the spec's datasets, or an error naming the first problem."""
    dirs: dict[str, Path] = {}
    for dataset_id in spec.population.datasets:
        dataset = session.get(DatasetRecord, dataset_id)
        if dataset is None or (owners is not None and dataset.owner_id not in owners):
            raise ExperimentError(f"Dataset {dataset_id} does not exist.")
        if dataset.status != "available":
            raise ExperimentError(f"Dataset {dataset_id} is {dataset.status}, not available.")
        avail = availability(settings, dataset)
        if not avail.available or avail.path is None:
            raise ExperimentError(f"Dataset {dataset_id} is not available: {avail.reason}")
        dirs[dataset_id] = avail.path
    return dirs


def evaluator_status(
    session: Session, profile_id: str, allowed_profiles: set[str] | None
) -> dict[str, Any]:
    """Whether a profile may evaluate a locked experiment, and why not if it may not."""
    profile = session.get(EngineProfileRecord, profile_id)
    if profile is None or (allowed_profiles is not None and profile_id not in allowed_profiles):
        return {"usable": False, "reason": f"Engine profile {profile_id} does not exist."}
    engine = session.get(EngineRecord, profile.engine_id)
    if engine is None or engine.status != "active":
        return {"usable": False, "reason": "The profile's engine is not active."}
    info = profile_to_dict(profile, engine)
    if not info["reproducible"]:
        notes = "; ".join(info["reproducibility_notes"])
        return {"usable": False, "reason": "The profile is not reproducible: " + notes}
    passed = session.scalar(
        select(EngineCheckRecord.id).where(
            EngineCheckRecord.profile_id == profile_id,
            EngineCheckRecord.kind == "determinism",
            EngineCheckRecord.passed.is_(True),
        )
    )
    if not passed:
        return {
            "usable": False,
            "reason": "The profile has no passed determinism check on this server. Run the check first.",
            "engine": engine.uci_id_name,
        }
    return {"usable": True, "reason": None, "engine": engine.uci_id_name, "profile": profile.name}


# ------------------------------------------------------------------ drafts


def create_experiment(
    session: Session,
    *,
    owner_id: str,
    template_id: str,
    template_version: int | None,
    parameters: dict[str, Any] | None,
    title: str | None,
    question: str,
    datasets: list[str],
    engine_profile_id: str,
    n_units: int,
    seed: int,
    max_units_per_group: int = 2,
    origins: list[str] | None = None,
) -> ExperimentRecord:
    try:
        template = get_template(template_id, template_version)
        hypothesis = next_hypothesis_id(session)
        spec = build_spec(
            template,
            parameters,
            hypothesis_id=hypothesis,
            title=title,
            question=question,
            datasets=datasets,
            engine_profile_id=engine_profile_id,
            n_units=n_units,
            seed=seed,
            max_units_per_group=max_units_per_group,
            origins=origins,
        )
    except TemplateError as exc:
        raise ExperimentError(str(exc)) from None
    except ValidationError as exc:
        raise ExperimentError(_errors(exc)) from None
    stamp = now()
    record = ExperimentRecord(
        id=f"{hypothesis}.v1",
        hypothesis_id=hypothesis,
        version=1,
        owner_id=owner_id,
        title=spec.title,
        template_id=spec.template,
        template_version=spec.template_version,
        question_text=question,
        spec_json=canonical_json(spec),
        status="draft",
        unit_count=0,
        created_at=stamp,
        updated_at=stamp,
    )
    session.add(record)
    session.flush()
    return record


def _require_draft(record: ExperimentRecord) -> None:
    if record.status != "draft":
        raise ExperimentLockedError(
            f"{record.id} is locked and cannot be changed. Create a new version instead."
        )


def update_draft(
    session: Session, record: ExperimentRecord, data: dict[str, Any]
) -> ExperimentRecord:
    _require_draft(record)
    spec = parse_spec(data)
    if spec.hypothesis_id != record.hypothesis_id:
        raise ExperimentError(f"hypothesis_id must stay {record.hypothesis_id}.")
    if (spec.template, spec.template_version) != (record.template_id, record.template_version):
        raise ExperimentError(
            "The template cannot change within an experiment; create a new experiment."
        )
    try:
        check_against_template(spec)
    except TemplateError as exc:
        raise ExperimentError(str(exc)) from None
    record.spec_json = canonical_json(spec)
    record.title = spec.title
    record.question_text = spec.question
    record.updated_at = now()
    session.flush()
    return record


def new_version(session: Session, record: ExperimentRecord) -> ExperimentRecord:
    if record.status != "locked":
        raise ExperimentError(
            "Only a locked experiment gets a new version; edit the draft instead."
        )
    open_draft = session.scalar(
        select(ExperimentRecord.id).where(
            ExperimentRecord.hypothesis_id == record.hypothesis_id,
            ExperimentRecord.status == "draft",
        )
    )
    if open_draft:
        raise ExperimentError(f"{open_draft} is already an open draft of this hypothesis; edit it.")
    latest = session.scalar(
        select(func.max(ExperimentRecord.version)).where(
            ExperimentRecord.hypothesis_id == record.hypothesis_id
        )
    )
    version = int(latest or record.version) + 1
    spec = stored_spec(record)
    stamp = now()
    draft = ExperimentRecord(
        id=f"{record.hypothesis_id}.v{version}",
        hypothesis_id=record.hypothesis_id,
        version=version,
        owner_id=record.owner_id,
        title=record.title,
        template_id=record.template_id,
        template_version=record.template_version,
        question_text=record.question_text,
        spec_json=canonical_json(spec),
        status="draft",
        unit_count=0,
        parent_version_id=record.id,
        created_at=stamp,
        updated_at=stamp,
    )
    session.add(draft)
    session.flush()
    return draft


# ------------------------------------------------------------------ counts and previews


def count_experiment(
    session: Session, settings: Settings, record: ExperimentRecord, owners: list[str] | None
) -> dict[str, Any]:
    spec = stored_spec(record)
    return population.count(dataset_dirs(session, settings, spec, owners), spec)


def _unit_dict(unit: population.Unit) -> dict[str, Any]:
    return asdict(unit)


def preview_experiment(
    session: Session, settings: Settings, record: ExperimentRecord, owners: list[str] | None, n: int
) -> dict[str, Any]:
    spec = stored_spec(record)
    drawn = population.draw(
        dataset_dirs(session, settings, spec, owners),
        spec,
        limit=max(1, min(n, MAX_PREVIEW)),
        max_candidates=MAX_PREVIEW_CANDIDATES,
    )
    return {
        "units": [_unit_dict(u) for u in drawn.units],
        "rejected_so_far": drawn.rejected,
        "candidates_examined": drawn.examined,
        "counts": drawn.counts,
        "arms": [arm.id for arm in spec.arms],
    }


# ------------------------------------------------------------------ locking


@dataclass
class LockPlan:
    """What a lock needs, checked before any unit is drawn."""

    spec: ExperimentSpec
    spec_sha256: str
    evaluator: dict[str, Any]
    dirs: dict[str, Path]


def prepare_lock(
    session: Session,
    settings: Settings,
    record: ExperimentRecord,
    owners: list[str] | None,
    allowed_profiles: set[str] | None,
    *,
    max_units: int | None = None,
) -> LockPlan:
    """Every check that does not need the draw: draft, template, caps, evaluator, datasets."""
    _require_draft(record)
    spec = stored_spec(record)
    try:
        check_against_template(spec)
    except TemplateError as exc:
        raise ExperimentError(str(exc)) from None
    if max_units is not None and spec.sample.n_units > max_units:
        raise ExperimentError(f"At most {max_units:,} units per experiment are allowed here.")
    evaluator = evaluator_status(session, spec.evaluator.engine_profile_id, allowed_profiles)
    if not evaluator["usable"]:
        raise ExperimentError(f"Cannot lock: {evaluator['reason']}")
    dirs = dataset_dirs(session, settings, spec, owners)
    return LockPlan(spec, spec_sha256(spec), evaluator, dirs)


def finish_lock(
    session: Session, record: ExperimentRecord, plan: LockPlan, drawn: population.Draw
) -> ExperimentRecord:
    """Store the drawn units and lock, in the caller's transaction."""
    _require_draft(record)
    spec = plan.spec
    if canonical_json(spec) != record.spec_json:
        raise ExperimentError("The draft changed while it was being locked. Lock it again.")
    if len(drawn.units) < spec.decision.min_units:
        raise ExperimentError(
            f"Cannot lock: only {len(drawn.units)} valid units were found, and the spec requires at least "
            f"{spec.decision.min_units}. Rejections: {drawn.rejected or 'none'}. "
            "Widen the filters, add datasets or lower min_units."
        )
    original = spec.original_arm
    for unit in drawn.units:
        for arm_id, arm in unit.arms.items():
            session.add(
                ExperimentPositionRecord(
                    experiment_id=record.id,
                    pair_id=unit.pair_id,
                    arm=arm_id,
                    position_id=arm["position_id"],
                    fen=arm["fen"],
                    group_id=unit.group_id,
                    origin=unit.origin if arm_id == original else "constructed",
                    features_json=json.dumps(
                        {
                            "owner": unit.owner,
                            "dataset_id": unit.dataset_id,
                            "changed": arm["changed"],
                            **unit.features,
                        },
                        sort_keys=True,
                    ),
                )
            )
    session.flush()  # positions first, while the experiment is still a draft
    record.spec_sha256 = plan.spec_sha256
    record.unit_count = len(drawn.units)
    record.lock_report_json = json.dumps(
        {
            "counts": drawn.counts,
            "rejected": drawn.rejected,
            "candidates_examined": drawn.examined,
            "units_requested": spec.sample.n_units,
            "units_drawn": len(drawn.units),
            "exhausted_population": drawn.exhausted,
            "evaluator": {k: v for k, v in plan.evaluator.items() if k not in ("usable", "reason")},
        },
        sort_keys=True,
    )
    record.status = "locked"
    record.locked_at = now()
    record.updated_at = record.locked_at
    session.flush()
    return record


def lock_experiment(
    session: Session,
    settings: Settings,
    record: ExperimentRecord,
    owners: list[str] | None,
    allowed_profiles: set[str] | None,
    *,
    max_units: int | None = None,
    on_step: Callable[[int, int], None] | None = None,
) -> ExperimentRecord:
    """Draw every unit and lock. Nothing is written until the draw is complete."""
    plan = prepare_lock(session, settings, record, owners, allowed_profiles, max_units=max_units)
    drawn = population.draw(plan.dirs, plan.spec, on_step=on_step)
    return finish_lock(session, record, plan, drawn)


# ------------------------------------------------------------------ verification


def stored_units(session: Session, experiment_id: str) -> list[tuple[str, str, str]]:
    rows = session.execute(
        select(
            ExperimentPositionRecord.pair_id,
            ExperimentPositionRecord.arm,
            ExperimentPositionRecord.fen,
        )
        .where(ExperimentPositionRecord.experiment_id == experiment_id)
        .order_by(ExperimentPositionRecord.pair_id, ExperimentPositionRecord.arm)
    ).all()
    return [(p, a, f) for p, a, f in rows]


def verify_experiment(
    session: Session,
    settings: Settings,
    record: ExperimentRecord,
    owners: list[str] | None,
    *,
    on_step: Callable[[int, int], None] | None = None,
) -> dict[str, Any]:
    if record.status != "locked":
        raise ExperimentError("Only a locked experiment can be verified.")
    spec = stored_spec(record)
    recomputed = spec_sha256(spec)
    hash_ok = recomputed == record.spec_sha256 and canonical_json(spec) == record.spec_json
    drawn = population.draw(dataset_dirs(session, settings, spec, owners), spec, on_step=on_step)
    redrawn = sorted(
        (unit.pair_id, arm_id, arm["fen"])
        for unit in drawn.units
        for arm_id, arm in unit.arms.items()
    )
    stored = stored_units(session, record.id)
    first_difference = next(((s, r) for s, r in zip(stored, redrawn, strict=False) if s != r), None)
    positions_ok = stored == redrawn
    return {
        "experiment_id": record.id,
        "spec_sha256": record.spec_sha256,
        "recomputed_sha256": recomputed,
        "hash_matches": hash_ok,
        "units_stored": record.unit_count,
        "units_redrawn": len(drawn.units),
        "positions_match": positions_ok,
        "first_difference": list(first_difference) if first_difference else None,
        "verified": hash_ok and positions_ok,
    }


# ------------------------------------------------------------------ output


def experiment_to_dict(record: ExperimentRecord, *, with_spec: bool = True) -> dict[str, Any]:
    out: dict[str, Any] = {
        "id": record.id,
        "hypothesis_id": record.hypothesis_id,
        "version": record.version,
        "title": record.title,
        "template": record.template_id,
        "template_version": record.template_version,
        "question": record.question_text,
        "status": record.status,
        # Never another account's ID: curated, local, or "user" (the caller's own).
        "owner": record.owner_id if record.owner_id in {"local", "public"} else "user",
        "spec_sha256": record.spec_sha256,
        "unit_count": record.unit_count,
        "parent_version_id": record.parent_version_id,
        "created_at": record.created_at.isoformat(timespec="seconds"),
        "updated_at": record.updated_at.isoformat(timespec="seconds"),
        "locked_at": record.locked_at.isoformat(timespec="seconds") if record.locked_at else None,
        "lock_report": json.loads(record.lock_report_json) if record.lock_report_json else None,
    }
    if with_spec:
        out["spec"] = spec_dict(stored_spec(record))
    return out


def list_experiments(session: Session, owners: list[str] | None) -> list[ExperimentRecord]:
    stmt = select(ExperimentRecord).order_by(
        ExperimentRecord.hypothesis_id.desc(), ExperimentRecord.version.desc()
    )
    if owners is not None:
        stmt = stmt.where(ExperimentRecord.owner_id.in_(owners))
    return list(session.scalars(stmt))


def locked_experiments_using(session: Session, dataset_id: str) -> list[str]:
    """IDs of locked experiments whose population includes ``dataset_id``."""
    found = session.scalars(
        select(ExperimentRecord)
        .where(
            ExperimentRecord.status == "locked",
            ExperimentRecord.spec_json.contains(f'"{dataset_id}"'),
        )
        .order_by(ExperimentRecord.id)
    )
    return [r.id for r in found if dataset_id in stored_spec(r).population.datasets]


def remove_draft(session: Session, record: ExperimentRecord) -> None:
    """Drafts can be removed; a locked experiment is a permanent record."""
    _require_draft(record)
    session.delete(record)
    session.flush()


def purge_owner(session: Session, owner_id: str) -> int:
    """Delete every experiment of an account (account deletion). Returns the count."""
    records = list(
        session.scalars(
            select(ExperimentRecord)
            .where(ExperimentRecord.owner_id == owner_id)
            .order_by(ExperimentRecord.version.desc())
        )
    )
    ids = [r.id for r in records]
    if ids:
        session.execute(
            delete(ExperimentPositionRecord).where(ExperimentPositionRecord.experiment_id.in_(ids))
        )
        for record in records:  # newest version first, so no parent link is left dangling
            session.delete(record)
            session.flush()
    return len(ids)

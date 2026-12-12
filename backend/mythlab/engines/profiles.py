# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Engine profiles: validated, immutable engine configurations.

A profile fixes everything that can change an engine's answer: threads, hash
size, search limit and MultiPV (several lines share one node budget, so
MultiPV changes the main line too), plus any extra UCI options. A result is
always stored with the profile that produced it. Profiles are never edited; a
different configuration is a new profile (enforced in ``database.models``).

A profile is called reproducible when it uses a node limit and one thread.
Time limits depend on machine load, and several threads search in a different
order on every run; both are allowed for exploration but are flagged.
"""

from __future__ import annotations

import json
import os
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from mythlab.config import Settings
from mythlab.database import EngineProfileRecord, EngineRecord
from mythlab.engines.registry import EngineRegistryError, detected_options, iso
from mythlab.engines.uci import OptionValue, SearchLimit
from mythlab.jobs.queue import new_id, now

# Options python-chess or this module manage per search; a profile may not set them.
MANAGED_OPTIONS = frozenset(
    {
        "Threads",
        "Hash",
        "MultiPV",
        "Ponder",
        "UCI_AnalyseMode",
        "UCI_Chess960",
        "UCI_ShowWDL",
        "UCI_Opponent",
    }
)
DEFAULT_PROFILE_NODES = 200_000
LIMIT_BOUNDS = {"nodes": (1_000, 1_000_000_000), "depth": (1, 99), "time": (10, 3_600_000)}


class ProfileSpec(BaseModel):
    """What a user may choose when creating a profile."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=80)
    threads: int = Field(default=1, ge=1, le=64)
    hash_mb: int = Field(default=128, ge=1, le=16384)
    limit_type: Literal["nodes", "depth", "time"] = "nodes"
    limit_value: int = Field(default=DEFAULT_PROFILE_NODES, gt=0)
    multipv: int = Field(default=1, ge=1, le=10)
    extra_options: dict[str, OptionValue] = Field(default_factory=dict)

    @field_validator("name")
    @classmethod
    def _strip(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("The profile name cannot be blank.")
        return value


def _check_spin(name: str, value: int, option: dict[str, Any]) -> None:
    lo, hi = option.get("min"), option.get("max")
    if (lo is not None and value < lo) or (hi is not None and value > hi):
        raise EngineRegistryError(f"{name} must be between {lo} and {hi} for this engine.")


def validate_spec(spec: ProfileSpec, engine: EngineRecord, settings: Settings) -> None:  # noqa: PLR0912
    """Reject settings the engine cannot accept or this machine should not run."""
    options = detected_options(engine)
    lo, hi = LIMIT_BOUNDS[spec.limit_type]
    if not lo <= spec.limit_value <= hi:
        unit = {"nodes": "nodes", "depth": "plies", "time": "milliseconds"}[spec.limit_type]
        raise EngineRegistryError(
            f"A {spec.limit_type} limit must be between {lo:,} and {hi:,} {unit}."
        )
    if "Threads" in options:
        _check_spin("Threads", spec.threads, options["Threads"])
        cores = os.cpu_count() or 1
        if spec.threads > cores:
            raise EngineRegistryError(
                f"This machine has {cores} logical cores; use at most {cores} threads."
            )
    elif spec.threads != 1:
        raise EngineRegistryError("This engine has no Threads option; threads must be 1.")
    if "Hash" in options:
        _check_spin("Hash", spec.hash_mb, options["Hash"])
        if spec.hash_mb > settings.engine_max_hash_mb:
            raise EngineRegistryError(
                f"Hash is limited to {settings.engine_max_hash_mb} MB on this machine "
                "(CHESSMYTHLAB_ENGINE_MAX_HASH_MB)."
            )
    if spec.multipv > 1 and "MultiPV" not in options:
        raise EngineRegistryError("This engine has no MultiPV option; MultiPV must be 1.")
    for name, value in spec.extra_options.items():
        if name in MANAGED_OPTIONS:
            raise EngineRegistryError(
                f"{name} is set by Chess MythLab itself and cannot be an extra option."
            )
        option = options.get(name)
        if option is None:
            raise EngineRegistryError(f"This engine has no option named {name!r}.")
        kind = option["type"]
        if kind == "button":
            raise EngineRegistryError(f"{name} is a button, not a setting.")
        if kind == "check" and not isinstance(value, bool):
            raise EngineRegistryError(f"{name} must be true or false.")
        if kind == "spin":
            if isinstance(value, bool) or not isinstance(value, int):
                raise EngineRegistryError(f"{name} must be a whole number.")
            _check_spin(name, value, option)
        if kind == "combo" and value not in option["var"]:
            raise EngineRegistryError(f"{name} must be one of: {', '.join(option['var'])}.")


def reproducibility(threads: int, limit_type: str) -> tuple[bool, list[str]]:
    reasons = []
    if limit_type == "time":
        reasons.append("A time limit depends on machine load, so results vary between runs.")
    if threads > 1:
        reasons.append("Several search threads explore in a different order on every run.")
    return not reasons, reasons


def engine_options_for(
    profile: EngineProfileRecord, engine: EngineRecord
) -> dict[str, OptionValue]:
    """The UCI options a session sends for this profile (MultiPV is sent per search)."""
    available = detected_options(engine)
    options: dict[str, OptionValue] = {}
    if "Threads" in available:
        options["Threads"] = profile.threads
    if "Hash" in available:
        options["Hash"] = profile.hash_mb
    options.update(json.loads(profile.extra_options_json))
    return options


def search_limit(profile: EngineProfileRecord, cap_seconds: float) -> SearchLimit:
    kind = profile.limit_type
    assert kind in ("nodes", "depth", "time")
    return SearchLimit(kind, int(profile.limit_value), cap_seconds)  # type: ignore[arg-type]


def create_profile(
    session: Session, settings: Settings, engine: EngineRecord, spec: ProfileSpec
) -> EngineProfileRecord:
    if engine.status != "active":
        raise EngineRegistryError(f"{engine.display_name} is retired; profiles cannot be added.")
    validate_spec(spec, engine, settings)
    clash = session.scalars(
        select(EngineProfileRecord).where(
            EngineProfileRecord.engine_id == engine.id, EngineProfileRecord.name == spec.name
        )
    ).first()
    if clash is not None:
        raise EngineRegistryError(
            f"{engine.display_name} already has a profile named {spec.name!r}."
        )
    profile = EngineProfileRecord(
        id=new_id("prof"),
        engine_id=engine.id,
        name=spec.name,
        threads=spec.threads,
        hash_mb=spec.hash_mb,
        limit_type=spec.limit_type,
        limit_value=spec.limit_value,
        multipv=spec.multipv,
        extra_options_json=json.dumps(spec.extra_options, sort_keys=True),
        created_at=now(),
    )
    session.add(profile)
    session.flush()
    return profile


def create_default_profile(
    session: Session, settings: Settings, engine: EngineRecord
) -> EngineProfileRecord:
    """``default``: the configured threads and hash, 200,000 nodes, one line."""
    options = detected_options(engine)
    hash_mb = settings.engine_hash_mb
    if "Hash" in options and options["Hash"].get("max") is not None:
        hash_mb = min(hash_mb, int(options["Hash"]["max"]))
    spec = ProfileSpec(
        name="default",
        threads=settings.engine_threads if "Threads" in options else 1,
        hash_mb=min(hash_mb, settings.engine_max_hash_mb),
        limit_type="nodes",
        limit_value=DEFAULT_PROFILE_NODES,
        multipv=1,
    )
    return create_profile(session, settings, engine, spec)


def get_profile(
    session: Session, engine: EngineRecord, profile_id: str | None
) -> EngineProfileRecord:
    """The given profile of this engine, or its oldest profile (``default``)."""
    query = select(EngineProfileRecord).where(EngineProfileRecord.engine_id == engine.id)
    if profile_id:
        query = query.where(EngineProfileRecord.id == profile_id)
    profile = session.scalars(query.order_by(EngineProfileRecord.created_at)).first()
    if profile is None:
        raise EngineRegistryError(
            f"Profile {profile_id} does not belong to {engine.display_name}."
            if profile_id
            else f"{engine.display_name} has no profiles."
        )
    return profile


def profile_to_dict(profile: EngineProfileRecord, engine: EngineRecord) -> dict[str, Any]:
    reproducible, reasons = reproducibility(profile.threads, profile.limit_type)
    return {
        "id": profile.id,
        "engine_id": profile.engine_id,
        "name": profile.name,
        "threads": profile.threads,
        "hash_mb": profile.hash_mb,
        "limit_type": profile.limit_type,
        "limit_value": profile.limit_value,
        "multipv": profile.multipv,
        "extra_options": json.loads(profile.extra_options_json),
        "sent_options": engine_options_for(profile, engine),
        "reproducible": reproducible,
        "reproducibility_notes": reasons,
        "created_at": iso(profile.created_at),
        "used_at": iso(profile.used_at),
    }

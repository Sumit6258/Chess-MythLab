# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Which engine profiles public visitors may use.

Visitors never create or change engine settings. The administrator publishes
existing profiles from the server's command line, each with the lowest tier
that may use it:

* ``anonymous``: everyone, signed in or not;
* ``signed_in``: only people signed in with GitHub.

Only reproducible node-limited profiles can be published (one thread, a node
limit), so a public result is repeatable and its cost is bounded by the node
count, not by wall-clock time on a busy server.
"""

from __future__ import annotations

from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from mythlab.access.principal import Tier
from mythlab.database.models import EngineProfileRecord, EngineRecord, PublishedProfileRecord
from mythlab.engines.registry import EngineRegistryError
from mythlab.jobs.queue import now

MinTier = Literal["anonymous", "signed_in"]
_RANK: dict[str, int] = {"anonymous": 0, "signed_in": 1, "local": 2}


def publish(
    session: Session, profile_id: str, min_tier: MinTier, max_nodes: int
) -> PublishedProfileRecord:
    profile = session.get(EngineProfileRecord, profile_id)
    if profile is None:
        raise EngineRegistryError(f"Profile {profile_id} does not exist.")
    if profile.threads != 1 or profile.limit_type != "nodes":
        raise EngineRegistryError(
            "Only reproducible profiles (1 thread, node limit) can be published to visitors."
        )
    if profile.limit_value > max_nodes:
        raise EngineRegistryError(
            f"The profile searches {profile.limit_value:,} nodes, above the {min_tier} cap of "
            f"{max_nodes:,}. Create a smaller profile or raise the cap first."
        )
    engine = session.get(EngineRecord, profile.engine_id)
    if engine is None or engine.status != "active":
        raise EngineRegistryError("The profile's engine is not active.")
    record = session.get(PublishedProfileRecord, profile_id)
    if record is None:
        record = PublishedProfileRecord(
            profile_id=profile_id, min_tier=min_tier, published_at=now()
        )
        session.add(record)
    else:
        record.min_tier = min_tier
        record.published_at = now()
    session.flush()
    return record


def unpublish(session: Session, profile_id: str) -> bool:
    record = session.get(PublishedProfileRecord, profile_id)
    if record is None:
        return False
    session.delete(record)
    return True


def allowed(min_tier: str, tier: Tier) -> bool:
    return _RANK[tier] >= _RANK.get(min_tier, 99)


def visible_profile_ids(session: Session, tier: Tier) -> set[str] | None:
    """Profile IDs a caller of ``tier`` may use; ``None`` means all (local mode)."""
    if tier == "local":
        return None
    return {
        r.profile_id
        for r in session.scalars(select(PublishedProfileRecord))
        if allowed(r.min_tier, tier)
    }


def published_list(session: Session) -> list[tuple[PublishedProfileRecord, EngineProfileRecord]]:
    rows = session.execute(
        select(PublishedProfileRecord, EngineProfileRecord).join(
            EngineProfileRecord, EngineProfileRecord.id == PublishedProfileRecord.profile_id
        )
    ).all()
    return [(p, e) for p, e in rows]

# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Provenance for games the lab imports from outside sources.

Chess.com's Published-Data API grants no licence to redistribute game data,
so imported games carry a licence string starting with ``not-cleared``. The
dataset service copies that provenance onto every dataset built from such a
file, and the publisher refuses any dataset whose licence is not cleared.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from mythlab.sources.chesscom import API_ROOT

if TYPE_CHECKING:
    from mythlab.sources.jobs import ChessComImportParams

SOURCE_KIND = "chesscom"
SOURCE_NAME = "Chess.com Published-Data API"
# Provenance licences that start with this prefix mark data the lab may study
# but must not redistribute; the publisher refuses them.
NOT_CLEARED_PREFIX = "not-cleared"
CHESSCOM_LICENCE = f"{NOT_CLEARED_PREFIX}: Chess.com PubAPI terms; no redistribution licence"


def source_record(
    params: ChessComImportParams, *, months: list[str], games: int, retrieved_at: str
) -> dict[str, Any]:
    """What sits beside the imported file and becomes the dataset's provenance."""
    return {
        "kind": SOURCE_KIND,
        "source_name": SOURCE_NAME,
        "source_url": f"{API_ROOT}{params.username}/games/archives",
        "licence": CHESSCOM_LICENCE,
        "redistribution": "not cleared",
        "username": params.username,
        "months": months,
        "filters": {
            "rules": "chess",
            "time_classes": params.time_classes,
            "rated_only": params.rated_only,
            "max_games": params.max_games,
        },
        "games": games,
        "retrieved_at": retrieved_at,
    }


def provenance_from_source(source: dict[str, Any]) -> dict[str, Any]:
    """DatasetProvenance fields for a dataset built from an imported file."""
    months = source.get("months") or []
    span = f"{months[-1]} to {months[0]}" if len(months) > 1 else (months[0] if months else None)
    filters = source.get("filters") or {}
    classes = filters.get("time_classes")
    processing = (
        f"Games of player {source.get('username')} from the monthly archives; standard chess only"
        + (f"; time classes {', '.join(classes)}" if classes else "")
        + ("; rated games only" if filters.get("rated_only") else "")
        + f"; {source.get('games')} games kept."
    )
    return {
        "source_name": SOURCE_NAME,
        "source_url": str(source.get("source_url") or "")[:500] or None,
        "licence": CHESSCOM_LICENCE,
        "source_date": span,
        "retrieved_at": str(source.get("retrieved_at") or "")[:40] or None,
        "processing": processing[:2000],
        "notes": "Imported through the Chess.com Published-Data API for local study. "
        "No licence for redistribution is granted, so this dataset is not published.",
    }


def is_not_cleared(provenance: dict[str, Any]) -> bool:
    licence = provenance.get("licence")
    return isinstance(licence, str) and licence.strip().lower().startswith(NOT_CLEARED_PREFIX)

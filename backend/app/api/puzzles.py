# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Read-only puzzle packs from the newest collection on the data drive.

The documents have the same shape as the public site's static files
(``research/puzzles/index.json`` and ``research/puzzles/<band>.json``), so the
Puzzles page reads them the same way in both builds. Nothing here writes.
"""

from __future__ import annotations

import threading
from typing import Any

from fastapi import APIRouter, HTTPException

from app.deps import SettingsDep
from mythlab.config import Settings
from mythlab.puzzles import collections as store

router = APIRouter(prefix="/puzzles", tags=["puzzles"])

_lock = threading.Lock()
_cache: dict[str, Any] = {}


def _newest(settings: Settings) -> dict[str, Any]:
    """The newest collection, parsed once and kept until a newer one appears."""
    try:
        listed = store.list_collections(settings)
    except store.CollectionError as exc:
        raise _missing(str(exc)) from exc
    if not listed:
        raise _missing(
            "No puzzle collection has been built yet. Run 'mythlab puzzles download', then "
            "'mythlab puzzles build'."
        )
    cid = str(listed[0]["id"])
    with _lock:
        if _cache.get("id") != cid:
            try:
                doc = store.load_collection(settings, cid)
            except store.CollectionError as exc:
                raise _missing(str(exc)) from exc
            _cache.clear()
            _cache.update({"id": cid, "doc": doc})
        cached: dict[str, Any] = _cache["doc"]
        return cached


def _missing(message: str) -> HTTPException:
    return HTTPException(status_code=404, detail={"type": "no_puzzles", "message": message})


@router.get("/index.json")
def index(settings: SettingsDep) -> dict[str, Any]:
    return store.pack_index(_newest(settings))


@router.get("/{band_id}.json")
def band(band_id: str, settings: SettingsDep) -> dict[str, Any]:
    doc = _newest(settings)
    try:
        return store.pack_band(doc, band_id)
    except store.CollectionError as exc:
        raise HTTPException(
            status_code=404, detail={"type": "not_found", "message": str(exc)}
        ) from exc

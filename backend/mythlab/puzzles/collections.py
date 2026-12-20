# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Puzzle collections on the data drive, and the public puzzle packs.

A collection is one immutable selection, stored as
``<data dir>/puzzles/<id>/collection.json`` with its provenance: the source
file's name, size, SHA-256 and download time, the licence, the selection
settings and seed, and how many rows were read, filtered, invalid, duplicated
or rejected by the engine check. Every puzzle keeps its Lichess ID, rating,
themes and source game.

The public pack is what the browser loads: ``puzzles/index.json`` (bands,
motifs, counts and provenance, no puzzles) and one ``puzzles/<band>.json`` per
difficulty band. The local lab's API serves the same two kinds of document
from the newest collection, so the page works the same in both builds.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from collections.abc import Callable
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import mythlab
from mythlab.config import Settings
from mythlab.puzzles.download import SOURCE_LICENCE, SOURCE_NAME
from mythlab.puzzles.lichess import ReadStats, read_puzzles
from mythlab.puzzles.selection import (
    BANDS,
    MOTIFS,
    STAGES,
    Filters,
    Selected,
    SelectionStats,
    Verifier,
    select,
)
from mythlab.storage import require_ready
from mythlab.storage.atomic import write_bytes_atomic, write_json_atomic

COLLECTION_FORMAT = "chess-mythlab-puzzle-collection"
PACK_FORMAT = "chess-mythlab-puzzles"
FORMAT_VERSION = 1
COLLECTION_ID = re.compile(r"^pz_[0-9a-f]{12}$")
PACK_DIR = "puzzles"
INDEX_FILE = "index.json"
ATTRIBUTION = (
    "Puzzles from the Lichess puzzle database (database.lichess.org), released under CC0. "
    "Selected and checked by Chess MythLab."
)


class CollectionError(ValueError):
    pass


def collections_root(settings: Settings) -> Path:
    status = require_ready(settings)
    assert status.path is not None
    return status.path / "puzzles"


def collection_id(source_sha256: str, settings_json: str) -> str:
    return "pz_" + hashlib.sha256(f"{source_sha256}\n{settings_json}".encode()).hexdigest()[:12]


def _record(item: Selected) -> dict[str, Any]:
    p = item.checked.puzzle
    return {
        "id": p.id,
        "fen": p.fen,
        "moves": " ".join(p.moves),
        "rating": p.rating,
        "rating_deviation": p.rating_deviation,
        "popularity": p.popularity,
        "plays": p.plays,
        "themes": list(p.themes),
        "game_url": p.game_url,
        "opening_tags": list(p.opening_tags),
        "band": item.band,
        "motif": item.motif,
        "solver_moves": item.checked.solver_moves,
    }


def build_collection(
    settings: Settings,
    source_path: Path,
    source_record: dict[str, Any],
    *,
    total: int = 3000,
    seed: int = 0,
    filters: Filters | None = None,
    verifier: Verifier | None = None,
    verifier_label: str | None = None,
    progress: Callable[[int], None] | None = None,
) -> dict[str, Any]:
    """Read the source, select, and write the collection. Nothing is written if it fails."""
    filters = filters or Filters()
    selection_settings = {
        "total": total,
        "seed": seed,
        "filters": asdict(filters),
        "bands": [asdict(b) for b in BANDS],
        "motifs": [{"id": m.id, "label": m.label, "themes": sorted(m.themes)} for m in MOTIFS],
        "engine_check": verifier_label,
    }
    settings_json = json.dumps(selection_settings, sort_keys=True)
    read_stats = ReadStats()
    chosen, stats = select(
        read_puzzles(source_path, read_stats),
        total=total,
        seed=seed,
        filters=filters,
        verifier=verifier,
        progress=progress,
    )
    if not chosen:
        raise CollectionError(
            "No puzzle passed the filters and checks; nothing was written.\n"
            + "\n".join(stage_lines(_stages(read_stats, stats), _report(read_stats, stats, chosen)))
        )
    sha = str(source_record.get("sha256") or "unknown")
    cid = collection_id(sha, settings_json)
    doc = {
        "format": COLLECTION_FORMAT,
        "format_version": FORMAT_VERSION,
        "id": cid,
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "software": f"Chess MythLab {mythlab.__version__}",
        "source": {
            "name": source_record.get("source_name", SOURCE_NAME),
            "url": source_record.get("source_url"),
            "licence": source_record.get("licence", SOURCE_LICENCE),
            "file": source_path.name,
            "size_bytes": source_record.get("size_bytes"),
            "sha256": sha,
            "retrieved_at": source_record.get("retrieved_at"),
        },
        "selection": selection_settings,
        "report": _report(read_stats, stats, chosen),
        "puzzles": [_record(item) for item in chosen],
    }
    folder = collections_root(settings) / cid
    folder.mkdir(parents=True, exist_ok=True)
    write_json_atomic(folder / "collection.json", doc)
    return doc


def _stages(read: ReadStats, stats: SelectionStats) -> dict[str, int]:
    """How many rows reached each stage, from reading the file to the final selection."""
    readable = read.rows - sum(read.rejected.values())
    return {
        "rows_read": read.rows,
        "readable": readable,
        **{s: stats.stages.get(s, 0) for s in STAGES},
    }


def stage_lines(stages: dict[str, int], report: dict[str, Any]) -> list[str]:
    """The stage funnel as text, each stage with the reasons rows stopped there."""
    stopped = {
        "readable": report.get("rows_unreadable", {}),
        "in_rating_range": {
            k: v for k, v in report.get("filtered", {}).items() if k == "rating_out_of_range"
        },
        "with_listed_motif": {
            k: v for k, v in report.get("filtered", {}).items() if k == "no_listed_motif"
        },
        "passed_quality_filters": {
            k: v
            for k, v in report.get("filtered", {}).items()
            if k not in {"rating_out_of_range", "no_listed_motif"}
        },
        "passed_rules_check": report.get("invalid_candidates", {}),
    }
    lines = []
    for name, count in stages.items():
        reasons = stopped.get(name) or {}
        detail = f"  (stopped: {json.dumps(reasons, sort_keys=True)})" if reasons else ""
        lines.append(f"  {name.replace('_', ' '):<28} {count:>10,}{detail}")
    return lines


def _report(read: ReadStats, stats: SelectionStats, chosen: list[Selected]) -> dict[str, Any]:
    by_band = Counter(item.band for item in chosen)
    cells = Counter(f"{item.band}/{item.motif}" for item in chosen)
    themes = Counter(t for item in chosen for t in item.checked.puzzle.themes)
    return {
        "stages": _stages(read, stats),
        "rows_read": read.rows,
        "rows_unreadable": dict(read.rejected),
        "filtered": dict(stats.filtered),
        "invalid_candidates": dict(stats.invalid),
        "duplicates_skipped": dict(stats.duplicates),
        "engine_rejected": dict(stats.engine_rejected),
        "selected": len(chosen),
        "by_band": {b.id: by_band.get(b.id, 0) for b in BANDS},
        "by_band_and_motif": dict(sorted(cells.items())),
        "themes": dict(themes.most_common()),
        "shortfall": stats.shortfall,
    }


def list_collections(settings: Settings) -> list[dict[str, Any]]:
    """Collections on the drive, newest first, without their puzzles."""
    root = collections_root(settings)
    found: list[dict[str, Any]] = []
    if not root.is_dir():
        return found
    for folder in root.iterdir():
        if not COLLECTION_ID.match(folder.name):
            continue
        try:
            doc = json.loads((folder / "collection.json").read_text())
        except (OSError, ValueError):
            continue
        if doc.get("format") != COLLECTION_FORMAT:
            continue
        found.append({k: v for k, v in doc.items() if k != "puzzles"})
    found.sort(key=lambda d: str(d.get("created_at")), reverse=True)
    return found


def load_collection(settings: Settings, cid: str | None = None) -> dict[str, Any]:
    """A collection by ID, or the newest one."""
    if cid is None:
        listed = list_collections(settings)
        if not listed:
            raise CollectionError("No puzzle collection has been built yet.")
        cid = str(listed[0]["id"])
    if not COLLECTION_ID.match(cid):
        raise CollectionError(f"{cid!r} is not a puzzle collection ID.")
    path = collections_root(settings) / cid / "collection.json"
    try:
        doc: dict[str, Any] = json.loads(path.read_text())
    except (OSError, ValueError) as exc:
        raise CollectionError(f"Puzzle collection {cid} was not found.") from exc
    if doc.get("format") != COLLECTION_FORMAT or doc.get("format_version") != FORMAT_VERSION:
        raise CollectionError(f"Puzzle collection {cid} has an unknown format.")
    return doc


def band_file(band_id: str) -> str:
    return f"{band_id}.json"


def pack_index(doc: dict[str, Any]) -> dict[str, Any]:
    """The public index: everything except the puzzles."""
    puzzles = doc["puzzles"]
    bands = []
    for band in BANDS:
        members = [p for p in puzzles if p["band"] == band.id]
        motif_counts = Counter(p["motif"] for p in members)
        bands.append(
            {
                "id": band.id,
                "label": band.label,
                "min_rating": band.low,
                "max_rating": band.high,
                "count": len(members),
                "file": band_file(band.id),
                "motifs": {m.id: motif_counts.get(m.id, 0) for m in MOTIFS},
            }
        )
    return {
        "format": PACK_FORMAT,
        "format_version": FORMAT_VERSION,
        "collection": doc["id"],
        "generated_at": doc["created_at"],
        "software": doc["software"],
        "attribution": ATTRIBUTION,
        "source": doc["source"],
        "selection": {
            "seed": doc["selection"]["seed"],
            "filters": doc["selection"]["filters"],
            "engine_check": doc["selection"].get("engine_check"),
        },
        "total": len(puzzles),
        "bands": bands,
        "motifs": [{"id": m.id, "label": m.label} for m in MOTIFS],
    }


def pack_band(doc: dict[str, Any], band_id: str) -> dict[str, Any]:
    if band_id not in {b.id for b in BANDS}:
        raise CollectionError(f"{band_id!r} is not a difficulty band.")
    return {
        "format": PACK_FORMAT,
        "format_version": FORMAT_VERSION,
        "collection": doc["id"],
        "band": band_id,
        "puzzles": [
            {
                "id": p["id"],
                "fen": p["fen"],
                "moves": p["moves"],
                "rating": p["rating"],
                "themes": p["themes"],
                "motif": p["motif"],
                "popularity": p["popularity"],
                "plays": p["plays"],
                "game_url": p["game_url"],
            }
            for p in doc["puzzles"]
            if p["band"] == band_id
        ],
    }


def _write_compact(path: Path, payload: dict[str, Any]) -> None:
    """Public pack files are compact JSON: visitors download them."""
    text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), sort_keys=False)
    write_bytes_atomic(path, (text + "\n").encode())


def publish_pack(doc: dict[str, Any], output: Path) -> list[Path]:
    """Write the index and band files under ``output/puzzles``; remove band files no longer used."""
    folder = output / PACK_DIR
    folder.mkdir(parents=True, exist_ok=True)
    written = []
    for band in BANDS:
        path = folder / band_file(band.id)
        _write_compact(path, pack_band(doc, band.id))
        written.append(path)
    keep = {p.name for p in written} | {INDEX_FILE}
    for stale in folder.glob("*.json"):
        if stale.name not in keep:
            stale.unlink()
    index = folder / INDEX_FILE
    _write_compact(index, pack_index(doc))  # last, so it never points at missing files
    written.append(index)
    return written

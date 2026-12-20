# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""``mythlab puzzles``: download, select and publish puzzles (local lab).

    mythlab puzzles download             # once: the Lichess file onto the data drive
    mythlab puzzles build                # a balanced, checked collection on the drive
    mythlab puzzles list | show [ID]
    mythlab puzzles publish [ID] --output frontend/public/research

Nothing is uploaded or deployed from here. Published files are reviewed and
committed by the lab owner.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from mythlab.config import Settings

ExitCode = int


def _mb(n: int | None) -> str:
    return "unknown size" if n is None else f"{n / 1024**2:,.1f} MB"


def cmd_download(args: argparse.Namespace, settings: Settings) -> ExitCode:
    from mythlab.puzzles.download import SOURCE_URL, DownloadError, download, source_paths  # noqa: PLC0415
    from mythlab.storage import DataDirError  # noqa: PLC0415

    try:
        final, partial, _ = source_paths(settings)
    except DataDirError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"Source:      {SOURCE_URL} (Lichess puzzle database, CC0)")
    print(f"Destination: {final}")
    if partial.exists():
        print(f"Resuming:    {_mb(partial.stat().st_size)} already downloaded")
    if not args.yes:
        if not sys.stdin.isatty():
            print("error: pass --yes to download without a prompt", file=sys.stderr)
            return 1
        if input("Download now? [y/N] ").strip().lower() not in {"y", "yes"}:
            print("Nothing downloaded.")
            return 0

    last = [-1]

    def progress(done: int, total: int | None) -> None:
        step = done // (25 * 1024**2)
        if step != last[0]:
            last[0] = step
            share = f" ({done / total:.0%})" if total else ""
            print(f"  {_mb(done)} of {_mb(total)}{share}", file=sys.stderr)

    try:
        record = download(
            settings, allow_same_device=args.allow_same_device, force=args.force, progress=progress
        )
    except KeyboardInterrupt:
        print("\nStopped. Run the same command again to continue the download.", file=sys.stderr)
        return 130
    except (DownloadError, DataDirError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if record.get("already_present"):
        print("The puzzle file is already on the data drive (use --force to download it again).")
    print(f"Done: {_mb(int(record['size_bytes']))}, SHA-256 {record['sha256']}")  # type: ignore[call-overload]
    print("Next: mythlab puzzles build")
    return 0


def _source(settings: Settings, path_arg: str | None) -> tuple[Path, dict[str, Any]]:
    from mythlab.puzzles.download import (  # noqa: PLC0415
        SOURCE_LICENCE,
        SOURCE_NAME,
        read_source_record,
        source_paths,
    )

    downloaded, _, _ = source_paths(settings)
    path = Path(path_arg).expanduser().resolve() if path_arg else downloaded
    if not path.is_file():
        raise FileNotFoundError(
            f"{path} does not exist. Run 'mythlab puzzles download' first, or pass --source."
        )
    record = read_source_record(settings) if path == downloaded else None
    if record is None or record.get("size_bytes") != path.stat().st_size:
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            while block := handle.read(1024 * 1024):
                digest.update(block)
        record = {
            "source_name": SOURCE_NAME,
            "source_url": None,
            "licence": SOURCE_LICENCE,
            "size_bytes": path.stat().st_size,
            "sha256": digest.hexdigest(),
            "retrieved_at": None,
        }
    return path, record


@contextlib.contextmanager
def _checker(args: argparse.Namespace, settings: Settings) -> Iterator[tuple[Any, str | None]]:
    if not args.engine:
        yield None, None
        return
    from mythlab.database import make_engine, make_session_factory, upgrade_database  # noqa: PLC0415
    from mythlab.puzzles.engine_check import open_checker  # noqa: PLC0415

    upgrade_database(settings)
    factory = make_session_factory(make_engine(settings))
    with open_checker(factory, settings, args.engine, args.profile) as (checker, label):
        yield checker, label


def cmd_build(args: argparse.Namespace, settings: Settings) -> ExitCode:
    from mythlab.puzzles.collections import CollectionError, build_collection  # noqa: PLC0415
    from mythlab.puzzles.lichess import PuzzleFileError  # noqa: PLC0415
    from mythlab.puzzles.selection import Filters  # noqa: PLC0415
    from mythlab.storage import DataDirError  # noqa: PLC0415

    if not 1 <= args.count <= 20_000:
        print("error: --count must be between 1 and 20,000", file=sys.stderr)
        return 1
    filters = Filters(
        max_rating_deviation=args.max_rating_deviation,
        min_popularity=args.min_popularity,
        min_plays=args.min_plays,
        max_solver_moves=args.max_moves,
    )
    try:
        path, record = _source(settings, args.source)
        print(f"Reading {path} (this takes a few minutes for the full database)", file=sys.stderr)
        with _checker(args, settings) as (checker, label):
            if label:
                print(f"Engine check: {label}", file=sys.stderr)
            doc = build_collection(
                settings,
                path,
                record,
                total=args.count,
                seed=args.seed,
                filters=filters,
                verifier=checker,
                verifier_label=label,
                progress=lambda n: print(f"  {n:,} rows read", file=sys.stderr),
            )
    except KeyboardInterrupt:
        print("\nCancelled: nothing was written.", file=sys.stderr)
        return 130
    except (FileNotFoundError, PuzzleFileError, CollectionError, DataDirError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    _print_summary(doc)
    print(f"Next: mythlab puzzles publish {doc['id']} --output frontend/public/research")
    return 0


def _print_summary(doc: dict[str, Any]) -> None:
    report = doc["report"]
    print(
        f"Collection {doc['id']}: {report['selected']:,} puzzles from {report['rows_read']:,} rows"
    )
    print("  by band:  " + ", ".join(f"{k} {v}" for k, v in report["by_band"].items()))
    if "stages" in report:
        from mythlab.puzzles.collections import stage_lines  # noqa: PLC0415

        print("  stages:")
        for line in stage_lines(report["stages"], report):
            print(f"  {line}")
    for label in ("filtered", "invalid_candidates", "duplicates_skipped", "engine_rejected"):
        if report[label]:
            print(f"  {label.replace('_', ' ')}: {json.dumps(report[label], sort_keys=True)}")
    if report["shortfall"]:
        print(f"  short of target: {json.dumps(report['shortfall'], sort_keys=True)}")


def cmd_list(_args: argparse.Namespace, settings: Settings) -> ExitCode:
    from mythlab.puzzles.collections import list_collections  # noqa: PLC0415
    from mythlab.storage import DataDirError  # noqa: PLC0415

    try:
        found = list_collections(settings)
    except DataDirError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if not found:
        print("No puzzle collections yet. Run 'mythlab puzzles build'.")
    for doc in found:
        print(
            f"{doc['id']}  {doc['created_at']}  {doc['report']['selected']:,} puzzles  seed {doc['selection']['seed']}"
        )
    return 0


def cmd_show(args: argparse.Namespace, settings: Settings) -> ExitCode:
    from mythlab.puzzles.collections import CollectionError, load_collection  # noqa: PLC0415
    from mythlab.storage import DataDirError  # noqa: PLC0415

    try:
        doc = load_collection(settings, args.collection)
    except (CollectionError, DataDirError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps({k: v for k, v in doc.items() if k != "puzzles"}, indent=2))
    else:
        _print_summary(doc)
        print(f"  source: {doc['source']['file']} sha256 {doc['source']['sha256']}")
    return 0


def cmd_publish(args: argparse.Namespace, settings: Settings) -> ExitCode:
    from mythlab.puzzles.collections import (  # noqa: PLC0415
        CollectionError,
        load_collection,
        pack_index,
        publish_pack,
    )
    from mythlab.storage import DataDirError  # noqa: PLC0415

    output = Path(args.output).expanduser().resolve()
    if output.exists() and not output.is_dir():
        print(f"error: {output} is not a folder", file=sys.stderr)
        return 1
    try:
        doc = load_collection(settings, args.collection)
    except (CollectionError, DataDirError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    index = pack_index(doc)
    print(f"Collection {doc['id']}: {index['total']:,} puzzles")
    for band in index["bands"]:
        print(f"  {band['file']:<8} {band['label']:<12} {band['count']:>5} puzzles")
    if args.dry_run:
        print("Dry run: nothing written.")
        return 0
    for path in publish_pack(doc, output):
        print(f"Wrote {path}")
    print("Review the files before committing them; they become public when the site is deployed.")
    return 0


def add_puzzle_commands(sub: Any) -> None:
    puzzles = sub.add_parser(
        "puzzles", help="Lichess puzzle selection for the training pages (local lab)"
    ).add_subparsers(dest="puzzles_command", required=True)

    p = puzzles.add_parser(
        "download",
        help="download the Lichess puzzle database onto the data drive (resumable)",
        description="Downloads lichess_db_puzzle.csv.zst (CC0) into <data dir>/imports/lichess-puzzles.",
    )
    p.add_argument("--yes", action="store_true", help="download without asking")
    p.add_argument(
        "--force", action="store_true", help="download again even if the file is present"
    )
    p.add_argument(
        "--allow-same-device",
        action="store_true",
        help="allow a data directory on the same disk as the repository",
    )
    p.set_defaults(func=cmd_download)

    p = puzzles.add_parser("build", help="select a balanced, checked collection")
    p.add_argument(
        "--source", default=None, help="a .csv or .csv.zst file (default: the downloaded file)"
    )
    p.add_argument("--count", type=int, default=3000, help="puzzles to select (default 3000)")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--max-rating-deviation", type=int, default=90)
    p.add_argument("--min-popularity", type=int, default=80)
    p.add_argument("--min-plays", type=int, default=200)
    p.add_argument("--max-moves", type=int, default=5, help="most solving moves per puzzle")
    p.add_argument("--engine", default=None, help="engine ID: check every solving move with it")
    p.add_argument("--profile", default=None, help="engine profile for --engine (default profile)")
    p.set_defaults(func=cmd_build)

    puzzles.add_parser("list", help="collections on the data drive").set_defaults(func=cmd_list)

    p = puzzles.add_parser("show", help="a collection's provenance and balance")
    p.add_argument("collection", nargs="?", default=None, help="collection ID (default: newest)")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_show)

    p = puzzles.add_parser("publish", help="write the public puzzle packs (static JSON)")
    p.add_argument("collection", nargs="?", default=None, help="collection ID (default: newest)")
    p.add_argument("--output", required=True, help="e.g. frontend/public/research")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(func=cmd_publish)

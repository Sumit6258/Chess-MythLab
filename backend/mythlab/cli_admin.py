# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Administrator commands for the public server.

These run in a shell on the server, never through the web API:

* ``mythlab admin bootstrap``: idempotent start-up preparation (database,
  engine registration from CHESSMYTHLAB_STOCKFISH_PATH, public profiles).
* ``mythlab engine publish | unpublish | published``: which profiles visitors use.
* ``mythlab deletions list | purge | reapply``: the deletion ledger.
* ``mythlab users list``: accounts, for answering data requests.
* ``mythlab capacity``: measure analysis cost on this server before setting quotas.
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

from mythlab.config import Settings

if TYPE_CHECKING:
    from sqlalchemy.orm import Session, sessionmaker

ExitCode = int

# Reference positions for capacity measurement: an opening, a middlegame and an
# endgame, so the estimate is not tuned to one kind of position.
CAPACITY_FENS = (
    "r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3",
    "r2q1rk1/pp2bppp/2n1pn2/3p4/3P4/2NBPN2/PP3PPP/R2Q1RK1 w - - 0 10",
    "8/5pk1/6p1/3R4/5P2/6PK/r7/8 b - - 0 45",
)


def _factory(settings: Settings) -> sessionmaker[Session]:
    from mythlab.database import make_engine, make_session_factory, upgrade_database  # noqa: PLC0415

    upgrade_database(settings)
    return make_session_factory(make_engine(settings))


def _fail(message: object) -> ExitCode:
    print(f"error: {message}", file=sys.stderr)
    return 1


# ------------------------------------------------------------------ bootstrap


def cmd_bootstrap(_args: argparse.Namespace, settings: Settings) -> ExitCode:
    """Prepare a server: safe to run at every container start."""
    from sqlalchemy import select  # noqa: PLC0415

    from mythlab.database import EngineProfileRecord, session_scope  # noqa: PLC0415
    from mythlab.engines.profiles import ProfileSpec, create_profile  # noqa: PLC0415
    from mythlab.engines.publishing import publish  # noqa: PLC0415
    from mythlab.engines.registry import EngineRegistryError, register_engine  # noqa: PLC0415
    from mythlab.storage import inspect_data_dir  # noqa: PLC0415

    factory = _factory(settings)
    status = inspect_data_dir(settings)
    print(f"Data directory: {status.state.value}.")
    if settings.stockfish_path is None:
        print("No CHESSMYTHLAB_STOCKFISH_PATH set; engine registration skipped.")
        return 0
    wanted = (
        ("public-quick", settings.analysis_anonymous_max_nodes, 64, "anonymous"),
        ("public-standard", settings.analysis_user_max_nodes, 128, "signed_in"),
    )
    try:
        with session_scope(factory) as session:
            engine, created = register_engine(session, settings, str(settings.stockfish_path))
            print(
                f"Engine {engine.id} ({engine.uci_id_name}): {'registered' if created else 'already registered'}."
            )
            for name, nodes, hash_mb, tier in wanted:
                profile = session.scalars(
                    select(EngineProfileRecord).where(
                        EngineProfileRecord.engine_id == engine.id, EngineProfileRecord.name == name
                    )
                ).one_or_none()
                if profile is None:
                    spec = ProfileSpec(
                        name=name,
                        threads=1,
                        hash_mb=hash_mb,
                        limit_type="nodes",
                        limit_value=nodes,
                        multipv=1,
                    )
                    profile = create_profile(session, settings, engine, spec)
                    print(f"Created profile {name} ({nodes:,} nodes, Hash {hash_mb} MB).")
                cap = (
                    settings.analysis_anonymous_max_nodes
                    if tier == "anonymous"
                    else settings.analysis_user_max_nodes
                )
                try:
                    publish(session, profile.id, tier, cap)  # type: ignore[arg-type]
                    print(f"Profile {name} available to: {tier.replace('_', ' ')} visitors.")
                except EngineRegistryError as exc:
                    print(f"Profile {name} not published: {exc}")
    except EngineRegistryError as exc:
        return _fail(exc)
    return 0


# ------------------------------------------------------------------ publishing


def cmd_publish(args: argparse.Namespace, settings: Settings) -> ExitCode:
    from mythlab.database import session_scope  # noqa: PLC0415
    from mythlab.engines.publishing import publish  # noqa: PLC0415
    from mythlab.engines.registry import EngineRegistryError  # noqa: PLC0415

    cap = (
        settings.analysis_anonymous_max_nodes
        if args.tier == "anonymous"
        else settings.analysis_user_max_nodes
    )
    try:
        with session_scope(_factory(settings)) as session:
            publish(session, args.profile_id, args.tier, cap)
    except EngineRegistryError as exc:
        return _fail(exc)
    print(f"Profile {args.profile_id} is available to {args.tier.replace('_', ' ')} visitors.")
    return 0


def cmd_unpublish(args: argparse.Namespace, settings: Settings) -> ExitCode:
    from mythlab.database import session_scope  # noqa: PLC0415
    from mythlab.engines.publishing import unpublish  # noqa: PLC0415

    with session_scope(_factory(settings)) as session:
        removed = unpublish(session, args.profile_id)
    print(f"Profile {args.profile_id} {'withdrawn' if removed else 'was not published'}.")
    return 0


def cmd_published(_args: argparse.Namespace, settings: Settings) -> ExitCode:
    from mythlab.database import session_scope  # noqa: PLC0415
    from mythlab.engines.publishing import published_list  # noqa: PLC0415

    with session_scope(_factory(settings)) as session:
        rows = [
            {
                "profile_id": profile.id,
                "engine_id": profile.engine_id,
                "name": profile.name,
                "nodes": profile.limit_value,
                "min_tier": record.min_tier,
            }
            for record, profile in published_list(session)
        ]
    print(json.dumps(rows, indent=2))
    return 0


# ------------------------------------------------------------------ deletions


def cmd_deletions_list(_args: argparse.Namespace, settings: Settings) -> ExitCode:
    from sqlalchemy import select  # noqa: PLC0415

    from mythlab.database import DeletionLedgerRecord, session_scope  # noqa: PLC0415

    with session_scope(_factory(settings)) as session:
        rows = session.scalars(
            select(DeletionLedgerRecord).order_by(DeletionLedgerRecord.requested_at)
        ).all()
        for r in rows:
            state = "purged" if r.purged_at else "cancelled" if r.cancelled_at else "pending"
            print(
                f"{r.object_type:8} {r.object_id:28} {state:9} purge after {r.purge_after:%Y-%m-%d %H:%M}"
            )
    return 0


def cmd_deletions_purge(_args: argparse.Namespace, settings: Settings) -> ExitCode:
    from mythlab.access.deletion import DeletionError, purge_due  # noqa: PLC0415
    from mythlab.database import session_scope  # noqa: PLC0415

    try:
        with session_scope(_factory(settings)) as session:
            report = purge_due(session, settings)
    except DeletionError as exc:
        return _fail(exc)
    print(
        f"Permanently deleted: {len(report.purged)}. Waiting for a running job: {len(report.skipped)}."
    )
    return 0


def cmd_deletions_reapply(args: argparse.Namespace, settings: Settings) -> ExitCode:
    from mythlab.access.deletion import DeletionError, reapply_ledger  # noqa: PLC0415
    from mythlab.database import session_scope  # noqa: PLC0415

    extra = [Path(p) for p in args.ledger or []]
    missing = [str(p) for p in extra if not p.is_file()]
    if missing:
        return _fail(f"ledger file not found: {', '.join(missing)}")
    try:
        with session_scope(_factory(settings)) as session:
            report = reapply_ledger(session, settings, extra)
    except DeletionError as exc:
        return _fail(exc)
    print(
        f"Ledger entries added: {report.added}. Deleted again: {len(report.repurged)}. "
        f"Hidden again until their deletion date: {len(report.rescheduled)}. "
        f"Deleted now (grace period over): {len(report.purged)}."
    )
    return 0


# ------------------------------------------------------------------ users


def cmd_users_list(_args: argparse.Namespace, settings: Settings) -> ExitCode:
    from sqlalchemy import select  # noqa: PLC0415

    from mythlab.database import UserRecord, session_scope  # noqa: PLC0415

    with session_scope(_factory(settings)) as session:
        for user in session.scalars(select(UserRecord).order_by(UserRecord.created_at)):
            print(f"{user.id:28} {user.login:30} {user.status:17} since {user.created_at:%Y-%m-%d}")
    return 0


def cmd_users_signout_all(_args: argparse.Namespace, settings: Settings) -> ExitCode:
    from sqlalchemy import delete  # noqa: PLC0415

    from mythlab.database import SessionRecord, session_scope  # noqa: PLC0415

    with session_scope(_factory(settings)) as session:
        result = session.execute(delete(SessionRecord))
        count = int(getattr(result, "rowcount", 0) or 0)
    print(f"Ended {count} session(s). Accounts and their data are unchanged.")
    return 0


# ------------------------------------------------------------------ capacity


def cmd_capacity(args: argparse.Namespace, settings: Settings) -> ExitCode:
    """Time real analyses with the published profiles and suggest daily quotas.

    The engine slot serves one search at a time, so the number of searches a
    day the server can absorb is (seconds per day x target utilisation) /
    seconds per search. The suggestion splits that budget between the two
    visitor tiers; the owner decides the final numbers.
    """
    from mythlab.database import session_scope  # noqa: PLC0415
    from mythlab.engines.analysis import AnalysisRequest, analyse  # noqa: PLC0415
    from mythlab.engines.publishing import published_list  # noqa: PLC0415

    factory = _factory(settings)
    with session_scope(factory) as session:
        targets = [
            (r.min_tier, p.engine_id, p.id, p.name, p.limit_value)
            for r, p in published_list(session)
        ]
    if not targets:
        return _fail(
            "No published profiles. Run 'mythlab admin bootstrap' or 'mythlab engine publish' first."
        )
    results: dict[str, Any] = {}
    for tier, engine_id, profile_id, name, nodes in targets:
        timings: list[float] = []
        for _ in range(args.rounds):
            for fen in CAPACITY_FENS:
                started = time.monotonic()
                analyse(
                    factory, settings, engine_id, AnalysisRequest(fen=fen, profile_id=profile_id)
                )
                timings.append(time.monotonic() - started)
        mean = statistics.fmean(timings)
        p95 = sorted(timings)[max(0, math.ceil(len(timings) * 0.95) - 1)]
        results[tier] = {
            "profile": name,
            "nodes": nodes,
            "searches": len(timings),
            "mean_seconds": round(mean, 3),
            "p95_seconds": round(p95, 3),
        }
    budget = 86_400 * args.utilisation
    anon = results.get("anonymous")
    user = results.get("signed_in")
    suggestion: dict[str, int] = {}
    if user:
        suggestion["user_searches_per_day_total"] = int(budget * 0.6 / user["mean_seconds"])
    if anon:
        suggestion["anonymous_searches_per_day_total"] = int(budget * 0.4 / anon["mean_seconds"])
    print(
        json.dumps(
            {"measured": results, "utilisation": args.utilisation, "server_budget": suggestion},
            indent=2,
        )
    )
    print(
        "\nThese totals are for all visitors of a tier together. Divide by the number of "
        "visitors expected per day to choose per-visitor quotas "
        "(CHESSMYTHLAB_ANALYSIS_*_PER_DAY), then restart the API."
    )
    return 0


# ------------------------------------------------------------------ backups


def _snapshot_dir(settings: Settings, given: str | None) -> Path:
    return Path(given) if given else settings.db_path.parent / "backups"


def cmd_backup_db(args: argparse.Namespace, settings: Settings) -> ExitCode:
    from mythlab.backup import BackupError, snapshot_database  # noqa: PLC0415

    try:
        snap = snapshot_database(settings.db_path, _snapshot_dir(settings, args.output))
    except BackupError as exc:
        return _fail(exc)
    print(
        f"{snap.path}  sha256 {snap.sha256}  {snap.size_bytes:,} bytes ({snap.raw_bytes:,} uncompressed)"
    )
    return 0


def cmd_backup_verify(args: argparse.Namespace, _settings: Settings) -> ExitCode:
    from mythlab.backup import BackupError, verify_snapshot  # noqa: PLC0415

    try:
        report = verify_snapshot(Path(args.snapshot))
    except BackupError as exc:
        return _fail(exc)
    print(json.dumps(report, indent=2))
    return 0


def cmd_backup_restore(args: argparse.Namespace, settings: Settings) -> ExitCode:
    from mythlab.backup import BackupError, restore_snapshot  # noqa: PLC0415

    target = Path(args.to) if args.to else settings.db_path
    try:
        restore_snapshot(Path(args.snapshot), target, force=args.force)
    except BackupError as exc:
        return _fail(exc)
    print(
        f"Restored {args.snapshot} to {target}. Next: apply the deletion ledger "
        "(mythlab deletions reapply) before starting the services."
    )
    return 0


def _data_root(settings: Settings, given: str | None) -> Path:
    if given:
        return Path(given)
    if settings.data_dir is None:
        raise SystemExit("error: no data directory configured (CHESSMYTHLAB_DATA_DIR)")
    return Path(settings.data_dir)


def cmd_backup_manifest(args: argparse.Namespace, settings: Settings) -> ExitCode:
    from datetime import UTC, datetime  # noqa: PLC0415

    from mythlab.backup import BackupError, write_manifest  # noqa: PLC0415

    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    output = (
        Path(args.output)
        if args.output
        else _snapshot_dir(settings, None) / f"data-manifest-{stamp}.sha256"
    )
    try:
        count = write_manifest(_data_root(settings, args.root), output)
    except BackupError as exc:
        return _fail(exc)
    print(f"{output}  {count} files")
    return 0


def cmd_backup_verify_data(args: argparse.Namespace, settings: Settings) -> ExitCode:
    from mythlab.backup import BackupError, verify_manifest  # noqa: PLC0415

    try:
        report = verify_manifest(_data_root(settings, args.root), Path(args.manifest))
    except BackupError as exc:
        return _fail(exc)
    print(
        f"Checked {report.checked} files: {len(report.missing)} missing, {len(report.mismatched)} changed."
    )
    for name in report.missing[:20]:
        print(f"  missing  {name}")
    for name in report.mismatched[:20]:
        print(f"  changed  {name}")
    return 0 if report.ok else 1


def cmd_backup_prune(args: argparse.Namespace, settings: Settings) -> ExitCode:
    from mythlab.backup import prune_local  # noqa: PLC0415

    removed = prune_local(_snapshot_dir(settings, args.dir), args.keep_days)
    print(f"Removed {len(removed)} local snapshot file(s) older than {args.keep_days} days.")
    return 0


def cmd_backup_status(args: argparse.Namespace, settings: Settings) -> ExitCode:
    from mythlab.backup import latest_snapshot_age_hours  # noqa: PLC0415

    age = latest_snapshot_age_hours(_snapshot_dir(settings, args.dir))
    if age is None:
        print("No database snapshot found.", file=sys.stderr)
        return 1
    print(f"Newest database snapshot: {age:.1f} hours old.")
    return 0 if age <= args.max_age_hours else 1


# ------------------------------------------------------------------ PGN sampling


def cmd_pgn_sample(args: argparse.Namespace, _settings: Settings) -> ExitCode:
    from mythlab.position_foundry.pgn_sample import sample_pgn  # noqa: PLC0415
    from mythlab.position_foundry.sources import SourceError  # noqa: PLC0415

    try:
        if args.input == "-":
            report = sample_pgn(
                sys.stdin.buffer, Path(args.output), games=args.games, source_url=args.source_url
            )
        else:
            with Path(args.input).open("rb") as handle:
                report = sample_pgn(
                    handle, Path(args.output), games=args.games, source_url=args.source_url
                )
    except (SourceError, OSError) as exc:
        return _fail(exc)
    print(
        f"Wrote {report.games_written:,} complete games ({report.output_bytes:,} bytes, sha256 "
        f"{report.output_sha256}); skipped {report.games_skipped} {report.skipped_reasons or ''}. "
        f"Report: {args.output}.sample.json"
    )
    if report.reached_end_of_input and report.games_written < args.games:
        print(f"The input ended after {report.games_written:,} valid games.", file=sys.stderr)
    return 0


# ------------------------------------------------------------------ parser


def add_admin_commands(sub: Any) -> None:
    admin = sub.add_parser(
        "admin", help="server administration (public deployment)"
    ).add_subparsers(dest="admin_command", required=True)
    admin.add_parser(
        "bootstrap", help="prepare the server: database, engine registration, public profiles"
    ).set_defaults(func=cmd_bootstrap)

    deletions = sub.add_parser(
        "deletions", help="permanent deletion ledger (public mode)"
    ).add_subparsers(dest="deletions_command", required=True)
    deletions.add_parser("list", help="all deletion requests").set_defaults(func=cmd_deletions_list)
    deletions.add_parser(
        "purge", help="delete everything whose grace period has ended"
    ).set_defaults(func=cmd_deletions_purge)
    p = deletions.add_parser(
        "reapply", help="after a restore: delete again whatever the ledger says is deleted"
    )
    p.add_argument("--ledger", action="append", help="extra ledger copy (.jsonl), repeatable")
    p.set_defaults(func=cmd_deletions_reapply)

    users = sub.add_parser("users", help="accounts (public mode)").add_subparsers(
        dest="users_command", required=True
    )
    users.add_parser("list", help="all accounts").set_defaults(func=cmd_users_list)
    users.add_parser("signout-all", help="end every sign-in session").set_defaults(
        func=cmd_users_signout_all
    )

    backup = sub.add_parser(
        "backup", help="verifiable database and data-directory backups"
    ).add_subparsers(dest="backup_command", required=True)
    p = backup.add_parser("db", help="consistent, verified, compressed database snapshot")
    p.add_argument("--output", default=None, help="folder (default: backups/ beside the database)")
    p.set_defaults(func=cmd_backup_db)
    p = backup.add_parser("verify", help="check a snapshot's hash and integrity")
    p.add_argument("snapshot")
    p.set_defaults(func=cmd_backup_verify)
    p = backup.add_parser(
        "restore-db", help="install a verified snapshot as the database (services stopped)"
    )
    p.add_argument("snapshot")
    p.add_argument("--to", default=None, help="target database path (default: the configured one)")
    p.add_argument(
        "--force", action="store_true", help="replace an existing database (kept as .replaced-*)"
    )
    p.set_defaults(func=cmd_backup_restore)
    p = backup.add_parser("manifest", help="SHA-256 manifest of the data directory")
    p.add_argument("--root", default=None)
    p.add_argument("--output", default=None)
    p.set_defaults(func=cmd_backup_manifest)
    p = backup.add_parser("verify-data", help="check a data directory against a manifest")
    p.add_argument("manifest")
    p.add_argument("--root", default=None)
    p.set_defaults(func=cmd_backup_verify_data)
    p = backup.add_parser("prune", help="remove old local snapshot files (never user data)")
    p.add_argument("--dir", default=None)
    p.add_argument("--keep-days", type=int, default=7)
    p.set_defaults(func=cmd_backup_prune)
    p = backup.add_parser("status", help="exit 0 if the newest snapshot is recent enough")
    p.add_argument("--dir", default=None)
    p.add_argument("--max-age-hours", type=float, default=30.0)
    p.set_defaults(func=cmd_backup_status)

    pgn = sub.add_parser("pgn", help="PGN utilities").add_subparsers(
        dest="pgn_command", required=True
    )
    p = pgn.add_parser(
        "sample", help="first N complete, valid games of a PGN stream (.pgn or .pgn.zst)"
    )
    p.add_argument("--games", type=int, required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--input", default="-", help="file, or - for standard input (default)")
    p.add_argument("--source-url", default=None, help="recorded in the sample report")
    p.set_defaults(func=cmd_pgn_sample)

    p = sub.add_parser("capacity", help="measure analysis cost on this server and suggest quotas")
    p.add_argument("--rounds", type=int, default=3, help="repetitions of the reference positions")
    p.add_argument(
        "--utilisation", type=float, default=0.5, help="share of the day the engine may be busy"
    )
    p.set_defaults(func=cmd_capacity)


def add_publish_commands(engine: Any) -> None:
    p = engine.add_parser("publish", help="make a profile available to public visitors")
    p.add_argument("profile_id")
    p.add_argument("--tier", choices=["anonymous", "signed_in"], required=True)
    p.set_defaults(func=cmd_publish)
    p = engine.add_parser("unpublish", help="withdraw a profile from public visitors")
    p.add_argument("profile_id")
    p.set_defaults(func=cmd_unpublish)
    engine.add_parser("published", help="profiles available to public visitors").set_defaults(
        func=cmd_published
    )

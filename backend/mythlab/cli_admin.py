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

# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""``mythlab engine ...`` commands: register, inspect, profile, check and analyse engines."""

from __future__ import annotations

import argparse
import json
import sys
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from mythlab.config import Settings

ExitCode = int


def _factory(settings: Settings) -> Any:
    from mythlab.cli import _session_factory  # noqa: PLC0415

    return _session_factory(settings)


def _fail(exc: BaseException) -> ExitCode:
    print(f"error: {exc}", file=sys.stderr)
    return 1


def _engine_errors() -> tuple[type[BaseException], ...]:
    from pydantic import ValidationError  # noqa: PLC0415

    from mythlab.database import ProfileImmutableError  # noqa: PLC0415
    from mythlab.engines.analysis import AnalysisError  # noqa: PLC0415
    from mythlab.engines.registry import EngineBinaryChangedError, EngineRegistryError  # noqa: PLC0415
    from mythlab.engines.slot import EngineBusyError  # noqa: PLC0415
    from mythlab.engines.uci import EngineCrashedError, EngineStartError  # noqa: PLC0415

    return (
        ValidationError,
        EngineRegistryError,
        EngineBinaryChangedError,
        EngineBusyError,
        EngineStartError,
        EngineCrashedError,
        AnalysisError,
        ProfileImmutableError,
    )


def cmd_detect(_args: argparse.Namespace, settings: Settings) -> ExitCode:
    from mythlab.engines.registry import candidates  # noqa: PLC0415

    found = candidates(settings)
    if not found:
        print("No engine found in the configured path, on PATH or in the usual install locations.")
        print("Install Stockfish (for example: brew install stockfish), then run:")
        print("  mythlab engine register /opt/homebrew/bin/stockfish")
        return 0
    for item in found:
        flag = "" if item["executable"] else "  (not executable)"
        print(f"{item['path']}  [{item['source']}]{flag}")
    print("Register one with: mythlab engine register PATH")
    return 0


def cmd_register(args: argparse.Namespace, settings: Settings) -> ExitCode:
    from mythlab.database import session_scope  # noqa: PLC0415
    from mythlab.engines.registry import engine_to_dict, register_engine  # noqa: PLC0415

    try:
        with session_scope(_factory(settings)) as session:
            engine, created = register_engine(session, settings, args.path, display_name=args.name)
            info = engine_to_dict(session, engine)
    except _engine_errors() as exc:
        return _fail(exc)
    verb = "Registered" if created else "Already registered:"
    print(f"{verb} {info['display_name']} as {info['id']}")
    print(f"  UCI name : {info['uci_id_name']}")
    print(f"  SHA-256  : {info['binary_sha256']}")
    for profile in info["profiles"]:
        print(f"  profile  : {profile['name']} ({profile['id']})")
    return 0


def cmd_list(args: argparse.Namespace, settings: Settings) -> ExitCode:
    from mythlab.database import session_scope  # noqa: PLC0415
    from mythlab.engines.registry import list_engines  # noqa: PLC0415

    with session_scope(_factory(settings)) as session:
        engines = list_engines(session, include_retired=args.all)
        rows = [(e.id, e.status, e.display_name, e.binary_path) for e in engines]
    if not rows:
        print("No engines registered. Run 'mythlab engine detect' to look for one.")
    for row in rows:
        print("  ".join(row))
    return 0


def cmd_show(args: argparse.Namespace, settings: Settings) -> ExitCode:
    from mythlab.database import session_scope  # noqa: PLC0415
    from mythlab.engines.registry import engine_to_dict, get_engine  # noqa: PLC0415

    try:
        with session_scope(_factory(settings)) as session:
            info = engine_to_dict(session, get_engine(session, args.engine_id), details=True)
    except _engine_errors() as exc:
        return _fail(exc)
    print(json.dumps(info, indent=2, default=str))
    return 0


def cmd_retire(args: argparse.Namespace, settings: Settings) -> ExitCode:
    from mythlab.database import session_scope  # noqa: PLC0415
    from mythlab.engines.registry import retire_engine  # noqa: PLC0415

    if not args.yes:
        print(
            "Retiring hides the engine from use; its profiles and checks are kept. Add --yes to confirm."
        )
        return 1
    try:
        with session_scope(_factory(settings)) as session:
            engine = retire_engine(session, args.engine_id)
            name = engine.display_name
    except _engine_errors() as exc:
        return _fail(exc)
    print(f"Retired {name}.")
    return 0


def cmd_profile(args: argparse.Namespace, settings: Settings) -> ExitCode:
    from mythlab.database import session_scope  # noqa: PLC0415
    from mythlab.engines.profiles import ProfileSpec, create_profile, profile_to_dict  # noqa: PLC0415
    from mythlab.engines.registry import get_engine  # noqa: PLC0415

    limits = [
        (k, v)
        for k, v in (("nodes", args.nodes), ("depth", args.depth), ("time", args.movetime))
        if v
    ]
    if len(limits) > 1:
        return _fail(ValueError("Choose one limit: --nodes, --depth or --movetime."))
    kind, value = limits[0] if limits else ("nodes", 200_000)
    try:
        extra = {}
        for item in args.option or []:
            name, _, raw = item.partition("=")
            extra[name.strip()] = _option_value(raw.strip())
        spec = ProfileSpec(
            name=args.name,
            threads=args.threads,
            hash_mb=args.hash,
            limit_type=kind,
            limit_value=value,
            multipv=args.multipv,
            extra_options=extra,
        )
        with session_scope(_factory(settings)) as session:
            engine = get_engine(session, args.engine_id)
            info = profile_to_dict(create_profile(session, settings, engine, spec), engine)
    except _engine_errors() as exc:
        return _fail(exc)
    print(json.dumps(info, indent=2))
    if not info["reproducible"]:
        print("note: " + " ".join(info["reproducibility_notes"]), file=sys.stderr)
    return 0


def _option_value(raw: str) -> str | int | bool:
    if raw.lower() in ("true", "false"):
        return raw.lower() == "true"
    try:
        return int(raw)
    except ValueError:
        return raw


def cmd_check(args: argparse.Namespace, settings: Settings) -> ExitCode:
    from mythlab.database import session_scope  # noqa: PLC0415
    from mythlab.engines.checks import CheckRequest, queue_check  # noqa: PLC0415
    from mythlab.jobs import run_job_now  # noqa: PLC0415
    from mythlab.jobs.queue import get_job  # noqa: PLC0415

    kind = "bench" if args.engine_command == "bench" else "determinism"
    try:
        request = CheckRequest(
            kind=kind,
            profile_id=args.profile,
            nodes=getattr(args, "nodes", None) or 500_000,
            repetitions=getattr(args, "repeat", 3),
        )
        factory = _factory(settings)
        with session_scope(factory) as session:
            job_id = queue_check(session, args.engine_id, request)
    except _engine_errors() as exc:
        return _fail(exc)
    print(f"Job {job_id} queued.")
    if not args.now:
        print("Start 'mythlab worker' (or 'mythlab serve --worker') to run it.")
        return 0
    status = run_job_now(settings, job_id, handle_signals=True)
    with session_scope(factory) as session:
        job = get_job(session, job_id)
        result = json.loads(job.result_json) if job and job.result_json else None
        reason = job.status_reason if job else None
    print(f"Job {job_id}: {status}")
    if result:
        print(result["summary"])
    elif reason:
        print(reason, file=sys.stderr)
    return 0 if status == "completed" and (result or {}).get("passed") is not False else 1


def cmd_analyse(args: argparse.Namespace, settings: Settings) -> ExitCode:
    from mythlab.engines.analysis import AnalysisRequest, analyse  # noqa: PLC0415

    try:
        request = AnalysisRequest(
            fen=args.fen, profile_id=args.profile, nodes=args.nodes, multipv=args.multipv
        )
        result = analyse(_factory(settings), settings, args.engine_id, request)
    except _engine_errors() as exc:
        return _fail(exc)
    if args.json:
        print(json.dumps(result, indent=2))
        return 0
    limit = result["limit"]
    print(
        f"{result['engine']['uci_id_name']}  {limit['type']} {limit['value']:,}  ({result['wall_ms']} ms)"
    )
    for line in result["lines"]:
        score = (
            f"#{line['white_mate']}"
            if line["white_mate"] is not None
            else f"{line['white_cp'] / 100:+.2f}"
        )
        expected = f"{line['expected_score']:.3f}" if line["expected_score"] is not None else "n/a"
        print(
            f"  {line['multipv']}. {score:>7}  E={expected}  d{line['depth']}  {' '.join(line['pv_san'])}"
        )
    print("  (scores from White's side; E is the expected score for the side to move)")
    for note in result["notes"] + (
        [] if result["reproducible"] else result["reproducibility_notes"]
    ):
        print(f"note: {note}", file=sys.stderr)
    return 0


def cmd_log(args: argparse.Namespace, settings: Settings) -> ExitCode:
    from mythlab.engines.logs import log_path, tail  # noqa: PLC0415

    lines = tail(log_path(settings, args.engine_id), args.lines)
    if not lines:
        print("No log yet for this engine.")
    for line in lines:
        print(line)
    return 0


def add_engine_commands(sub: Any) -> None:  # noqa: PLR0915 - declarative parser setup
    engine = sub.add_parser("engine", help="local UCI engines (Stockfish)").add_subparsers(
        dest="engine_command", required=True
    )
    engine.add_parser("detect", help="look for installed engines (starts nothing)").set_defaults(
        func=cmd_detect
    )
    p = engine.add_parser("register", help="register an engine program by path")
    p.add_argument("path")
    p.add_argument("--name", default=None, help="display name (default: the engine's UCI name)")
    p.set_defaults(func=cmd_register)
    p = engine.add_parser("list", help="registered engines")
    p.add_argument("--all", action="store_true", help="include retired engines")
    p.set_defaults(func=cmd_list)
    p = engine.add_parser("show", help="engine details, options, profiles and checks as JSON")
    p.add_argument("engine_id")
    p.set_defaults(func=cmd_show)
    p = engine.add_parser("retire", help="hide an engine from use (kept for provenance)")
    p.add_argument("engine_id")
    p.add_argument("--yes", action="store_true")
    p.set_defaults(func=cmd_retire)
    p = engine.add_parser("profile", help="create a new (immutable) engine profile")
    p.add_argument("engine_id")
    p.add_argument("--name", required=True)
    p.add_argument("--threads", type=int, default=1)
    p.add_argument("--hash", type=int, default=128, help="hash table size in MB")
    p.add_argument("--nodes", type=int, default=None)
    p.add_argument("--depth", type=int, default=None)
    p.add_argument("--movetime", type=int, default=None, help="milliseconds (not reproducible)")
    p.add_argument("--multipv", type=int, default=1)
    p.add_argument("--option", action="append", help="extra UCI option, NAME=VALUE (repeatable)")
    p.set_defaults(func=cmd_profile)
    p = engine.add_parser("bench", help="measure engine speed and memory on this machine")
    p.add_argument("engine_id")
    p.add_argument(
        "--profile", default=None, help="profile ID (default: the engine's default profile)"
    )
    p.add_argument("--nodes", type=int, default=500_000, help="nodes per reference position")
    p.add_argument("--now", action="store_true", help="run in this terminal instead of queueing")
    p.set_defaults(func=cmd_check)
    p = engine.add_parser(
        "check", help="verify that a profile gives identical results on repeated runs"
    )
    p.add_argument("engine_id")
    p.add_argument("--profile", default=None)
    p.add_argument("--repeat", type=int, default=3, help="searches per position in one process")
    p.add_argument("--now", action="store_true")
    p.set_defaults(func=cmd_check)
    p = engine.add_parser("analyse", help="analyse one position (capped)")
    p.add_argument("engine_id")
    p.add_argument("fen")
    p.add_argument("--profile", default=None)
    p.add_argument("--nodes", type=int, default=None)
    p.add_argument("--multipv", type=int, default=None)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_analyse)
    p = engine.add_parser("log", help="show the end of an engine's log")
    p.add_argument("engine_id")
    p.add_argument("--lines", type=int, default=50)
    p.set_defaults(func=cmd_log)

    from mythlab.cli_admin import add_publish_commands  # noqa: PLC0415

    add_publish_commands(engine)

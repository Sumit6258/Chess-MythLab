# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Every mythlab command in the deployment guide and scripts exists, with the options used."""

from __future__ import annotations

import argparse
import re
import shlex
from pathlib import Path

import pytest

from mythlab.cli import build_parser

REPO = Path(__file__).resolve().parents[2]
SOURCES = [
    REPO / "docs" / "setup" / "DEPLOYMENT.md",
    REPO / "deploy" / "backup" / "nightly.sh",
    REPO / "deploy" / "backup" / "restore.sh",
    REPO / "deploy" / "backup" / "drill.sh",
    REPO / "deploy" / "docker" / "entrypoint.sh",
]
# "mythlab <args>" or the container entry point: "run --rm [--no-deps] api <args>"
PATTERNS = [
    re.compile(r"(?:^|[\s(])mythlab ([a-z][a-z-]*(?: [^|&;#\n]*)?)"),
    re.compile(r"run --rm (?:--no-deps )?api ([a-z][a-z-]*(?: [^|&;#\n]*)?)"),
    re.compile(r"\$\{MYTHLAB\} ([a-z][a-z-]*(?: [^|&;#\n]*)?)"),  # the backup scripts
]
ENTRYPOINT_WORDS = {"server", "worker"}
PLACEHOLDER = re.compile(r"<[^>]+>|\$\{?[A-Za-z_]+\}?|\$\([^)]*\)")


def _code(source: Path) -> str:
    """Only commands: fenced code blocks in Markdown, non-comment lines in scripts."""
    text = source.read_text(encoding="utf-8")
    if source.suffix == ".md":
        text = "\n".join(re.findall(r"```(?:bash)?\n(.*?)```", text, flags=re.S))
    else:
        text = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))
    return re.sub(r"\\\n\s*", " ", text)  # join continued lines


def _invocations() -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    for source in SOURCES:
        for line in _code(source).splitlines():
            if line.lstrip().startswith(("echo", "printf", "for ")):
                continue
            for pattern in PATTERNS:
                for match in pattern.finditer(line):
                    args = match.group(1).strip().rstrip(")\"'")
                    if args.split()[0] in ENTRYPOINT_WORDS or args.startswith('"$@'):
                        continue
                    found.append((source.name, args))
    return sorted(set(found))


INVOCATIONS = _invocations()


def test_found_the_commands() -> None:
    names = {args.split()[0] for _, args in INVOCATIONS}
    assert {"admin", "backup", "deletions", "engine", "foundry", "pgn", "storage"} <= names
    from_scripts = {
        args.split()[1]
        for source, args in INVOCATIONS
        if source.endswith(".sh") and args.startswith("backup")
    }
    assert {"db", "manifest", "prune", "restore-db", "verify-data"} <= from_scripts


@pytest.mark.parametrize(
    ("source", "args"), INVOCATIONS, ids=[f"{s}: {a[:60]}" for s, a in INVOCATIONS]
)
def test_command_parses(source: str, args: str) -> None:
    cleaned = PLACEHOLDER.sub("1", args)  # "1" fits paths, IDs and numbers alike
    if cleaned.count('"') % 2:  # the closing quote was trimmed with the end of a $(...)
        cleaned += '"'
    words = shlex.split(cleaned, posix=True)
    parser = build_parser()
    try:
        parser.parse_args(words)
    except SystemExit as exc:  # argparse reports problems by exiting
        pytest.fail(f"{source}: 'mythlab {args}' does not parse (exit {exc.code})")
    assert isinstance(parser, argparse.ArgumentParser)

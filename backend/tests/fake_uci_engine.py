# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""A scripted UCI engine for tests, so the suite never needs Stockfish.

Scores are a hash of the position and the node limit, so the engine is
deterministic unless told otherwise. ``--mode`` selects a behaviour:

* ``normal``: deterministic answers
* ``noisy``: random scores (a non-deterministic engine)
* ``crash_on_go``: exits whenever a search starts
* ``crash_once``: exits on the first search of the first process, then behaves
  (``--state`` names the marker file that remembers the crash)
* ``hang_on_go``: never answers a search
* ``bad_handshake``: prints nonsense and exits instead of ``uciok``
* ``silent``: reads input but never answers, like a program that is not an engine
* ``no_options``: a minimal engine without Threads, Hash or MultiPV
* ``slow``: deterministic answers after 50 ms per search (to interrupt runs mid-way)
"""

from __future__ import annotations

import argparse
import hashlib
import random
import sys
import time
from pathlib import Path

import chess

OPTIONS = (
    "option name Threads type spin default 1 min 1 max 512",
    "option name Hash type spin default 16 min 1 max 4096",
    "option name MultiPV type spin default 1 min 1 max 256",
    "option name UCI_ShowWDL type check default false",
    "option name Clear Hash type button",
    "option name Style type combo default Normal var Solid var Normal var Risky",
    "option name Contempt type spin default 0 min -100 max 100",
)


def say(line: str) -> None:
    sys.stdout.write(line + "\n")
    sys.stdout.flush()


def score_for(text: str, noisy: bool) -> int:
    if noisy:
        return random.randint(-300, 300)
    return int(hashlib.sha256(text.encode()).hexdigest()[:8], 16) % 401 - 200


def search(board: chess.Board, tokens: list[str], multipv: int, wdl: bool, noisy: bool) -> None:
    nodes, depth = 100_000, 8
    if "nodes" in tokens:
        nodes = int(tokens[tokens.index("nodes") + 1])
    if "depth" in tokens:
        depth = int(tokens[tokens.index("depth") + 1])
        nodes = depth * 10_000
    if "movetime" in tokens and "nodes" not in tokens and "depth" not in tokens:
        nodes = int(tokens[tokens.index("movetime") + 1]) * 1000
    moves = sorted(
        board.legal_moves, key=lambda m: hashlib.sha256(f"{board.fen()}{m}".encode()).hexdigest()
    )
    lines = moves[: max(1, min(multipv, len(moves)))]
    final_depth = min(depth, 12)
    for d in range(1, final_depth + 1):
        for rank, move in enumerate(lines, start=1):
            cp = score_for(f"{board.fen()}|{nodes}|{move}", noisy) - (rank - 1) * 15
            probe = board.copy(stack=False)
            probe.push(move)
            follow = next(iter(probe.legal_moves), None)
            pv = move.uci() + (f" {follow.uci()}" if follow else "")
            win = max(0, min(1000, 500 + cp * 2))
            extra = (
                f" wdl {win // 2} {1000 - win // 2 - (1000 - win) // 2} {(1000 - win) // 2}"
                if wdl
                else ""
            )
            done = nodes if d == final_depth else nodes * d // final_depth
            say(
                f"info depth {d} seldepth {d + 2} multipv {rank} score cp {cp}{extra} "
                f"nodes {done} nps 1000000 time {max(1, done // 1000)} pv {pv}"
            )
    say(f"bestmove {lines[0].uci()}" if lines else "bestmove 0000")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", default="normal")
    parser.add_argument("--state", default=None)
    args = parser.parse_args()
    board = chess.Board()
    multipv, wdl = 1, False
    for raw in sys.stdin:
        tokens = raw.split()
        if not tokens:
            continue
        cmd = tokens[0]
        if args.mode == "silent":
            continue
        if cmd == "uci":
            if args.mode == "bad_handshake":
                say("this is not a chess engine")
                return
            say("id name FakeFish 1.0")
            say("id author Chess MythLab tests")
            if args.mode != "no_options":
                for option in OPTIONS:
                    say(option)
            say("uciok")
        elif cmd == "isready":
            say("readyok")
        elif cmd == "setoption":
            text = raw.strip()
            name = text.split(" name ", 1)[1].split(" value ", 1)[0].strip()
            value = text.split(" value ", 1)[1].strip() if " value " in text else ""
            if name == "MultiPV":
                multipv = int(value)
            if name == "UCI_ShowWDL":
                wdl = value == "true"
        elif cmd == "ucinewgame":
            board = chess.Board()
        elif cmd == "position":
            if tokens[1] == "startpos":
                board = chess.Board()
                rest = tokens[2:]
            else:
                end = tokens.index("moves") if "moves" in tokens else len(tokens)
                board = chess.Board(" ".join(tokens[2:end]))
                rest = tokens[end:]
            for uci in rest[1:] if rest and rest[0] == "moves" else []:
                board.push_uci(uci)
        elif cmd == "go":
            if args.mode == "crash_on_go":
                sys.exit(3)
            if args.mode == "crash_once" and args.state and not Path(args.state).exists():
                Path(args.state).write_text("crashed")
                sys.exit(3)
            if args.mode == "hang_on_go":
                time.sleep(3600)
            if args.mode == "slow":
                time.sleep(0.05)
            search(board, tokens, multipv, wdl, args.mode == "noisy")
        elif cmd == "quit":
            return


if __name__ == "__main__":
    main()

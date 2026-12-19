// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Reading the engine's UCI output. Pure functions, no engine needed to test them.

/** A score as the engine reports it, from the point of view of the side to move. */
export type Score = { kind: "cp"; value: number } | { kind: "mate"; value: number };

export interface InfoLine {
  depth: number;
  multipv: number;
  score: Score;
  /** Set when the score is only a bound from an interrupted search iteration. */
  bound: "lower" | "upper" | null;
  nodes: number | null;
  timeMs: number | null;
  pv: string[];
}

const UCI_MOVE = /^[a-h][1-8][a-h][1-8][qrbn]?$/;

/** Parse an "info" line that carries a score and a principal variation; anything else gives null. */
export function parseInfo(line: string): InfoLine | null {
  const tokens = line.trim().split(/\s+/);
  if (tokens[0] !== "info") return null;
  let depth: number | null = null;
  let multipv = 1;
  let score: Score | null = null;
  let bound: InfoLine["bound"] = null;
  let nodes: number | null = null;
  let timeMs: number | null = null;
  let pv: string[] = [];
  for (let i = 1; i < tokens.length; i++) {
    const token = tokens[i];
    const next = tokens[i + 1];
    switch (token) {
      case "depth":
        depth = Number(next);
        i++;
        break;
      case "multipv":
        multipv = Number(next);
        i++;
        break;
      case "nodes":
        nodes = Number(next);
        i++;
        break;
      case "time":
        timeMs = Number(next);
        i++;
        break;
      case "score": {
        const kind = next;
        const value = Number(tokens[i + 2]);
        if ((kind === "cp" || kind === "mate") && Number.isFinite(value)) score = { kind, value };
        i += 2;
        break;
      }
      case "lowerbound":
        bound = "lower";
        break;
      case "upperbound":
        bound = "upper";
        break;
      case "pv":
        pv = tokens.slice(i + 1).filter((t) => UCI_MOVE.test(t));
        i = tokens.length;
        break;
      case "string":
        // Free text to the end of the line.
        i = tokens.length;
        break;
      default:
        break;
    }
  }
  if (depth === null || !Number.isFinite(depth) || score === null || pv.length === 0) return null;
  return { depth, multipv: Number.isFinite(multipv) && multipv > 0 ? multipv : 1, score, bound, nodes, timeMs, pv };
}

/** Parse "bestmove e2e4 ponder e7e5". The move is null for "bestmove (none)" (no legal move). */
export function parseBestMove(line: string): { move: string | null } | null {
  const tokens = line.trim().split(/\s+/);
  if (tokens[0] !== "bestmove") return null;
  const move = tokens[1] ?? "";
  return { move: UCI_MOVE.test(move) ? move : null };
}

/** Keep, for each line number, the deepest exact result; a bound only until an exact one arrives. */
export function mergeInfo(current: Map<number, InfoLine>, info: InfoLine): void {
  const previous = current.get(info.multipv);
  const replace =
    !previous ||
    (info.bound === null ? info.depth >= previous.depth || previous.bound !== null : previous.bound !== null && info.depth >= previous.depth);
  if (replace) current.set(info.multipv, info);
}

/** The score from the other side's point of view. */
export function negate(score: Score): Score {
  return { kind: score.kind, value: -score.value };
}

// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Full-game review: evaluate every position of a game with the engine and
// judge each move by how much of its expected score it gave away.
//
// The measure is the standard Elo expected score, E = 1 / (1 + 10^(-cp / 400)),
// from the mover's side; a forced mate counts as 1 or 0. A move's loss is the
// expected score of the engine's best move minus that of the move played. The
// thresholds below are Chess MythLab's own and are documented in
// docs/architecture/ARCHITECTURE.md. Engine evaluations are estimates at a
// limited depth, not proof, and the interface says so.

import { Chess } from "chess.js";

import type { PlayedMove } from "../types/api";
import type { SearchLimits, SearchPosition, SearchResult } from "./engine";
import { type Score, negate } from "./uci";

export type Classification = "best" | "good" | "inaccuracy" | "mistake" | "blunder" | "forced";
export type Missed = "mate" | "win" | null;
type Side = "white" | "black";

/** Expected-score loss at which a move becomes an inaccuracy, a mistake or a blunder. */
export const THRESHOLDS = { inaccuracy: 0.08, mistake: 0.15, blunder: 0.25 } as const;
/** A missed win: the best move kept at least this expected score and the move played fell below the next. */
export const MISSED_WIN = { available: 0.85, kept: 0.7 } as const;
/** Centipawn cap for the average centipawn loss, so one lost mate does not dominate it. */
const CP_CAP = 1000;

export interface PvMove {
  uci: string;
  san: string;
  /** FEN after this move, for previews. */
  fen: string;
}

export interface Alternative {
  rank: number;
  /** Score from White's side. */
  score: Score;
  moves: PvMove[];
}

export interface PositionEval {
  ply: number;
  fen: string;
  turn: Side;
  /** White's expected score, 0 to 1. Null until the position is analysed. */
  white: number | null;
  /** Score from White's side, for display. */
  score: Score | null;
  depth: number;
  alternatives: Alternative[];
  legalMoves: number;
  terminal: "checkmate" | "stalemate" | "draw" | null;
}

export interface MoveReview {
  /** 1 for the first move of the game. */
  ply: number;
  san: string;
  uci: string;
  mover: Side;
  classification: Classification;
  /** Expected score given away, 0 to 1. */
  loss: number;
  /** Centipawns given away, capped, for the average centipawn loss. */
  cpLoss: number;
  best: PvMove | null;
  missed: Missed;
}

export interface SideSummary {
  moves: number;
  inaccuracies: number;
  mistakes: number;
  blunders: number;
  missed: number;
  /** Average centipawn loss over the side's judged moves. */
  acpl: number | null;
}

export interface GameReview {
  startFen: string;
  uci: string[];
  positions: PositionEval[];
  moves: MoveReview[];
  summary: Record<Side, SideSummary>;
  complete: boolean;
}

/** Elo expected score for a score from the side to move's point of view. */
export function expectedScore(score: Score): number {
  if (score.kind === "mate") return score.value > 0 ? 1 : 0;
  return 1 / (1 + 10 ** (-score.value / 400));
}

function capped(score: Score): number {
  if (score.kind === "mate") return score.value > 0 ? CP_CAP : -CP_CAP;
  return Math.max(-CP_CAP, Math.min(CP_CAP, score.value));
}

/** A score from the side to move's view turned into White's view. */
export function whiteScore(score: Score, turn: Side): Score {
  return turn === "white" ? score : negate(score);
}

function sideOf(game: Chess): Side {
  return game.turn() === "w" ? "white" : "black";
}

/** Convert an engine line in UCI into SAN with the position after each move; stops at the first move that does not fit. */
export function pvToSan(fen: string, pv: string[], limit = 12): PvMove[] {
  const game = new Chess(fen);
  const out: PvMove[] = [];
  for (const uci of pv.slice(0, limit)) {
    try {
      const move = game.move({ from: uci.slice(0, 2), to: uci.slice(2, 4), promotion: uci.slice(4) || undefined });
      out.push({ uci, san: move.san, fen: game.fen() });
    } catch {
      break;
    }
  }
  return out;
}

/** The positions of a game, with what chess.js says about each one before any engine runs. */
export function positionsOf(startFen: string, moves: PlayedMove[]): PositionEval[] {
  const fens = [startFen, ...moves.map((m) => m.fen_after)];
  return fens.map((fen, ply) => {
    const game = new Chess(fen);
    const legalMoves = game.moves().length;
    const terminal = game.isCheckmate() ? "checkmate" : game.isStalemate() ? "stalemate" : game.isInsufficientMaterial() ? "draw" : null;
    const turn = sideOf(game);
    // Positions with no choice left are scored without the engine.
    const white = terminal === "checkmate" ? (turn === "white" ? 0 : 1) : terminal ? 0.5 : null;
    // A finished mate is stored as a mate in one for the winner; `terminal` says the game is over.
    const score: Score | null =
      terminal === "checkmate" ? { kind: "mate", value: turn === "white" ? -1 : 1 } : terminal ? { kind: "cp", value: 0 } : null;
    return { ply, fen, turn, white, score, depth: 0, alternatives: [], legalMoves, terminal };
  });
}

/** Fill a position in from an engine result. */
export function withResult(position: PositionEval, result: SearchResult): PositionEval {
  const alternatives = result.lines.map((line) => ({
    rank: line.multipv,
    score: whiteScore(line.score, position.turn),
    moves: pvToSan(position.fen, line.pv),
  }));
  const best = result.lines[0];
  if (!best) return { ...position, depth: result.depth };
  return {
    ...position,
    white: expectedScore(whiteScore(best.score, position.turn)),
    score: whiteScore(best.score, position.turn),
    depth: result.depth,
    alternatives: alternatives.filter((a) => a.moves.length > 0),
  };
}

/** The mover's expected score from a White-side score. */
function forMover(white: Score, mover: Side): number {
  return expectedScore(mover === "white" ? white : negate(white));
}

function cpForMover(white: Score, mover: Side): number {
  return capped(mover === "white" ? white : negate(white));
}

function classify(loss: number): Classification {
  if (loss >= THRESHOLDS.blunder) return "blunder";
  if (loss >= THRESHOLDS.mistake) return "mistake";
  if (loss >= THRESHOLDS.inaccuracy) return "inaccuracy";
  return "good";
}

/** Judge one move from the analysed positions before and after it. Null while either is missing. */
export function judgeMove(move: PlayedMove, before: PositionEval, after: PositionEval): MoveReview | null {
  const mover = before.turn;
  const base = { ply: move.ply, san: move.san, uci: move.uci, mover };
  if (before.legalMoves === 1) {
    return { ...base, classification: "forced", loss: 0, cpLoss: 0, best: null, missed: null };
  }
  const bestLine = before.alternatives[0];
  if (!bestLine || after.score === null) return null;
  const best = bestLine.moves[0] ?? null;

  // The move's own line from the same search when it was among the alternatives, else the next position's evaluation.
  const ownLine = before.alternatives.find((a) => a.moves[0]?.uci === move.uci);
  const playedScore = ownLine ? ownLine.score : after.score;
  const bestExpected = forMover(bestLine.score, mover);
  const playedExpected = best?.uci === move.uci ? bestExpected : forMover(playedScore, mover);
  const loss = Math.max(0, bestExpected - playedExpected);
  const cpLoss = best?.uci === move.uci ? 0 : Math.max(0, cpForMover(bestLine.score, mover) - cpForMover(playedScore, mover));

  const moverMate = (score: Score) => score.kind === "mate" && (mover === "white" ? score.value > 0 : score.value < 0);
  let missed: Missed = null;
  if (best?.uci !== move.uci) {
    if (moverMate(bestLine.score) && !moverMate(playedScore)) missed = "mate";
    else if (bestExpected >= MISSED_WIN.available && playedExpected < MISSED_WIN.kept) missed = "win";
  }
  const classification: Classification = best?.uci === move.uci ? "best" : classify(loss);
  return { ...base, classification, loss, cpLoss, best, missed };
}

function summarise(moves: MoveReview[], side: Side): SideSummary {
  const own = moves.filter((m) => m.mover === side);
  const judged = own.filter((m) => m.classification !== "forced");
  return {
    moves: own.length,
    inaccuracies: own.filter((m) => m.classification === "inaccuracy").length,
    mistakes: own.filter((m) => m.classification === "mistake").length,
    blunders: own.filter((m) => m.classification === "blunder").length,
    missed: own.filter((m) => m.missed !== null).length,
    acpl: judged.length ? Math.round(judged.reduce((total, m) => total + m.cpLoss, 0) / judged.length) : null,
  };
}

/** Build the review from whatever positions are analysed so far. */
export function buildReview(startFen: string, moves: PlayedMove[], positions: PositionEval[]): GameReview {
  const judged: MoveReview[] = [];
  moves.forEach((move, index) => {
    const before = positions[index];
    const after = positions[index + 1];
    const review = before && after ? judgeMove(move, before, after) : null;
    if (review) judged.push(review);
  });
  return {
    startFen,
    uci: moves.map((m) => m.uci),
    positions,
    moves: judged,
    summary: { white: summarise(judged, "white"), black: summarise(judged, "black") },
    complete: positions.every((p) => p.white !== null),
  };
}

export type Analyse = (position: SearchPosition, limits: SearchLimits, signal?: AbortSignal) => Promise<SearchResult>;

export interface ReviewOptions {
  limits: SearchLimits;
  signal?: AbortSignal;
  onProgress?: (done: number, total: number, review: GameReview) => void;
  /** Resolves when analysis may continue, for example once the page is visible again. */
  whenAllowed?: () => Promise<void>;
  cache?: Map<string, SearchResult>;
}

/** Analyse every position of the game in order and judge every move. */
export async function reviewGame(startFen: string, moves: PlayedMove[], analyse: Analyse, options: ReviewOptions): Promise<GameReview> {
  const positions = positionsOf(startFen, moves);
  const toAnalyse = positions.filter((p) => p.terminal === null).length;
  let done = 0;
  options.onProgress?.(done, toAnalyse, buildReview(startFen, moves, positions));
  for (const position of positions) {
    if (position.terminal !== null) continue;
    if (options.signal?.aborted) throw new DOMException("The analysis was cancelled.", "AbortError");
    await options.whenAllowed?.();
    const prefix = moves.slice(0, position.ply).map((m) => m.uci);
    const key = `${options.limits.depth}/${options.limits.movetimeMs}/${options.limits.multipv}|${startFen}|${prefix.join(" ")}`;
    let result = options.cache?.get(key);
    if (!result) {
      result = await analyse({ startFen, moves: prefix }, options.limits, options.signal);
      options.cache?.set(key, result);
    }
    positions[position.ply] = withResult(position, result);
    done += 1;
    options.onProgress?.(done, toAnalyse, buildReview(startFen, moves, positions));
  }
  return buildReview(startFen, moves, positions);
}

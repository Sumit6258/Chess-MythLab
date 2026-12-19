// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Words and symbols for review results.

import type { Classification, MoveReview, PositionEval } from "./review";
import type { Score } from "./uci";

export const SYMBOLS: Partial<Record<Classification, string>> = { inaccuracy: "?!", mistake: "?", blunder: "??" };

export const LABELS: Record<Classification, string> = {
  best: "Best move",
  good: "Good move",
  inaccuracy: "Inaccuracy",
  mistake: "Mistake",
  blunder: "Blunder",
  forced: "Only move",
};

/** A White-side score as "+0.35", "−1.20", "#3" (White mates) or "#−2" (Black mates). */
export function formatScore(score: Score | null): string {
  if (score === null) return "…";
  if (score.kind === "mate") return score.value > 0 ? `#${score.value}` : `#−${Math.abs(score.value)}`;
  const pawns = score.value / 100;
  if (pawns === 0) return "0.00";
  return `${pawns > 0 ? "+" : "−"}${Math.abs(pawns).toFixed(2)}`;
}

/** The evaluation of a position in words for the graph and the details. */
export function positionText(position: PositionEval): string {
  if (position.terminal === "checkmate") return position.turn === "white" ? "Black has mated" : "White has mated";
  if (position.terminal === "stalemate") return "Stalemate";
  if (position.terminal === "draw") return "Draw, not enough material";
  return formatScore(position.score);
}

/** "12." for White's twelfth move, "12…" for Black's, from the position the move was played in. */
export function moveNumber(position: PositionEval): string {
  const fullmove = Number(position.fen.split(" ")[5] ?? "1") || 1;
  return position.turn === "white" ? `${fullmove}.` : `${fullmove}…`;
}

export function percent(value: number): string {
  return `${Math.round(value * 100)}%`;
}

export function judgementText(move: MoveReview): string {
  const label = LABELS[move.classification];
  if (move.classification === "best" || move.classification === "forced") return label;
  return `${label}, ${percent(move.loss)} of the expected score lost`;
}

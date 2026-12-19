// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Plain-language explanation of a flagged move: what was played, what the
// engine preferred, and why the difference matters. It only reads the review's
// existing results; it does not judge moves itself.

import { formatScore, positionText } from "./format";
import type { MoveReview, PositionEval, PvMove } from "./review";
import type { Score } from "./uci";

export interface Explanation {
  played: { san: string; evaluation: string };
  best: { move: PvMove; evaluation: string } | null;
  /** The opponent's strongest answer to the move played, first few moves. */
  reply: PvMove[];
  reason: string;
}

const sideName = (side: "white" | "black") => (side === "white" ? "White" : "Black");

/** Mate distance for `side` in a White-side score, or null when it is not a forced mate for that side. */
function mateFor(score: Score | null | undefined, side: "white" | "black"): number | null {
  if (!score || score.kind !== "mate") return null;
  const forWhite = score.value > 0;
  return forWhite === (side === "white") ? Math.abs(score.value) : null;
}

function lineText(moves: PvMove[]): string {
  return moves.map((m) => m.san).join(" ");
}

/** Explain an inaccuracy, mistake, blunder or missed chance. Null for moves that need no explanation. */
export function explainMove(move: MoveReview, before: PositionEval, after: PositionEval): Explanation | null {
  const flagged = move.classification === "inaccuracy" || move.classification === "mistake" || move.classification === "blunder";
  if (!flagged && move.missed === null) return null;

  const opponent = move.mover === "white" ? "black" : "white";
  const bestLine = before.alternatives[0];
  const bestMove = bestLine?.moves[0] ?? null;
  const best = bestMove && bestLine ? { move: bestMove, evaluation: formatScore(bestLine.score) } : null;
  const replyLine = after.alternatives[0];
  const reply = replyLine?.moves.slice(0, 3) ?? [];
  const played = { san: move.san, evaluation: positionText(after) };
  const bestSan = best?.move.san ?? "the engine's move";

  let reason: string;
  const opponentMate = mateFor(replyLine?.score, opponent);
  const missedMate = mateFor(bestLine?.score, move.mover);
  if (after.terminal === "stalemate" || after.terminal === "draw") {
    reason = `${move.san} ends the game in a draw (${after.terminal === "stalemate" ? "stalemate" : "not enough material"}), while ${bestSan} kept the game going.`;
  } else if (opponentMate !== null && reply.length) {
    reason = `${move.san} allows a forced mate: ${sideName(opponent)} plays ${lineText(reply)}${
      opponentMate > 1 ? `, mate in ${opponentMate}` : ", mate"
    }.`;
  } else if (move.missed === "mate" && missedMate !== null) {
    reason = `${bestSan} started a forced mate in ${missedMate}; after ${move.san} there is no forced mate.`;
  } else if (move.missed === "win" && best) {
    reason = `${bestSan} kept a winning position (${best.evaluation}); after ${move.san} the advantage is gone (${played.evaluation}).`;
  } else {
    const answer = reply.length ? `${sideName(opponent)}'s best answer is ${lineText(reply)}. ` : "";
    reason = best
      ? `${answer}The evaluation goes from ${best.evaluation} with ${bestSan} to ${played.evaluation} after ${move.san}.`
      : `${answer}The position after ${move.san} is evaluated at ${played.evaluation}.`;
  }
  return { played, best, reply, reason };
}

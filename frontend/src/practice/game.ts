// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Practice game rules that do not need the board: whose move a ply is, what a
// take-back removes, how the result reads, and the exported PGN's headers.

import { Chess } from "chess.js";

import type { BoardState, Colour } from "../types/api";
import { levelById } from "./levels";
import type { PracticeSession } from "./session";

export function startingSide(startFen: string): Colour {
  return startFen.trim().split(/\s+/)[1] === "b" ? "black" : "white";
}

/** The side to move after ``plies`` moves from the start position. */
export function sideAfter(startFen: string, plies: number): Colour {
  const first = startingSide(startFen);
  if (plies % 2 === 0) return first;
  return first === "white" ? "black" : "white";
}

/** Whether the player has made a move that a take-back could remove. */
export function canTakeBack(session: PracticeSession): boolean {
  return session.moves.some((_, i) => sideAfter(session.startFen, i) === session.player);
}

/**
 * The moves left after a take-back: the player's last move goes, with the
 * engine's reply to it, so it is the player's turn again.
 */
export function takeBack(session: PracticeSession): string[] {
  const moves = [...session.moves];
  if (!canTakeBack(session)) return moves;
  moves.pop();
  while (moves.length > 0 && sideAfter(session.startFen, moves.length) !== session.player) moves.pop();
  return moves;
}

export interface Result {
  score: string;
  text: string;
}

const REASONS: Record<string, string> = {
  checkmate: "checkmate",
  stalemate: "stalemate",
  insufficient_material: "insufficient material",
  seventyfive_moves: "the seventy-five-move rule",
  fivefold_repetition: "fivefold repetition",
};

/** The game's result, or null while it is still going. */
export function result(session: PracticeSession, state: BoardState | null): Result | null {
  const engineSide = session.player === "white" ? "Black" : "White";
  if (session.ended === "resigned") {
    return {
      score: session.player === "white" ? "0-1" : "1-0",
      text: `The player resigned. ${engineSide} (Stockfish) wins.`,
    };
  }
  if (session.ended === "draw") return { score: "1/2-1/2", text: "Draw claimed by the player." };
  const outcome = state?.outcome;
  if (!outcome) return null;
  const reason = REASONS[outcome.termination] ?? outcome.termination.replaceAll("_", " ");
  if (!outcome.winner) return { score: outcome.result, text: `Draw by ${reason}.` };
  const winner = outcome.winner === "white" ? "White" : "Black";
  const who = outcome.winner === session.player ? "the player" : "Stockfish";
  return { score: outcome.result, text: `${winner} (${who}) wins by ${reason}.` };
}

/** Rewrite an exported PGN's headers for a practice game. */
export function practicePgn(pgn: string, session: PracticeSession, score: string | null, date = new Date()): string {
  const chess = new Chess();
  try {
    chess.loadPgn(pgn);
  } catch {
    return pgn;
  }
  const engine = `Stockfish (practice ${levelById(session.level).label.toLowerCase()})`;
  const pad = (n: number) => String(n).padStart(2, "0");
  chess.setHeader("Event", "Chess MythLab practice");
  chess.setHeader("Site", "Chess MythLab");
  chess.setHeader("Date", `${date.getFullYear()}.${pad(date.getMonth() + 1)}.${pad(date.getDate())}`);
  chess.setHeader("White", session.player === "white" ? "Player" : engine);
  chess.setHeader("Black", session.player === "black" ? "Player" : engine);
  chess.setHeader("Result", score ?? "*");
  const text = chess
    .pgn({ maxWidth: 79 })
    .split("\n")
    .map((line) => line.trim())
    .join("\n");
  return `${text}\n`;
}

/** A link that opens the game on the analysis board, where it can be reviewed. */
export function reviewLink(session: PracticeSession): string {
  const fen = `fen=${encodeURIComponent(session.startFen)}`;
  return session.moves.length ? `#/explorer?${fen}&moves=${session.moves.join(",")}` : `#/explorer?${fen}`;
}

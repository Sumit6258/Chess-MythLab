// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Pure game-history state and board helpers. No React, no network: unit-tested directly.

import type { LegalMove, PlayedMove } from "../types/api";

export const STARTING_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";

export interface GameState {
  startFen: string;
  moves: PlayedMove[];
  /** Number of plies currently shown: 0 is the start position, moves.length the latest. */
  cursor: number;
}

export type GameAction =
  | { type: "load"; startFen: string; moves: PlayedMove[] }
  | { type: "played"; moves: PlayedMove[] }
  | { type: "goto"; ply: number }
  | { type: "step"; delta: number }
  | { type: "reset" };

export const initialGame: GameState = { startFen: STARTING_FEN, moves: [], cursor: 0 };

export function gameReducer(state: GameState, action: GameAction): GameState {
  switch (action.type) {
    case "load":
      return { startFen: action.startFen, moves: action.moves, cursor: action.moves.length };
    case "played":
      // The server returns the authoritative history after the new move,
      // already truncated at the cursor if the move was played mid-game.
      return { ...state, moves: action.moves, cursor: action.moves.length };
    case "goto":
      return { ...state, cursor: clamp(action.ply, 0, state.moves.length) };
    case "step":
      return { ...state, cursor: clamp(state.cursor + action.delta, 0, state.moves.length) };
    case "reset":
      return initialGame;
  }
}

function clamp(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, value));
}

export function currentFen(state: GameState): string {
  return state.cursor === 0 ? state.startFen : (state.moves[state.cursor - 1]?.fen_after ?? state.startFen);
}

/** UCI moves up to the cursor: what the server must replay to reach the shown position. */
export function movesToCursor(state: GameState): string[] {
  return state.moves.slice(0, state.cursor).map((m) => m.uci);
}

export function positionKey(startFen: string, moves: string[]): string {
  return `${startFen}|${moves.join(" ")}`;
}

export function lastMove(state: GameState): { from: string; to: string } | null {
  const move = state.moves[state.cursor - 1];
  return move ? { from: move.uci.slice(0, 2), to: move.uci.slice(2, 4) } : null;
}

/** Parse the placement field of a FEN into a map of square -> piece letter. */
export function fenPieces(fen: string): Record<string, string> {
  const placement = fen.split(" ")[0] ?? "";
  const pieces: Record<string, string> = {};
  placement.split("/").forEach((row, rowIndex) => {
    let file = 0;
    for (const char of row) {
      if (/\d/.test(char)) {
        file += Number(char);
      } else {
        pieces[`${"abcdefgh"[file]}${8 - rowIndex}`] = char;
        file += 1;
      }
    }
  });
  return pieces;
}

export function movesFrom(legal: LegalMove[], square: string): LegalMove[] {
  return legal.filter((m) => m.from_square === square);
}

/** Candidate moves for a drag or click from one square to another (several when promoting). */
export function candidateMoves(legal: LegalMove[], from: string, to: string): LegalMove[] {
  return legal.filter((m) => m.from_square === from && m.to_square === to);
}

/** Group SAN moves into numbered rows for the move list. */
export function moveRows(
  moves: PlayedMove[],
  startFen: string,
): { number: number; white?: PlayedMove; black?: PlayedMove }[] {
  const fields = startFen.split(" ");
  const blackStarts = fields[1] === "b";
  let number = Number(fields[5] ?? "1") || 1;
  const rows: { number: number; white?: PlayedMove; black?: PlayedMove }[] = [];
  let index = 0;
  if (blackStarts && moves.length > 0) {
    rows.push({ number, black: moves[0] });
    index = 1;
    number += 1;
  }
  for (; index < moves.length; index += 2) {
    rows.push({ number, white: moves[index], black: moves[index + 1] });
    number += 1;
  }
  return rows;
}

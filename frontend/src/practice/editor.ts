// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// The position editor's rules, as pure functions: placing pieces, which
// castling rights a placement allows, building the FEN, and whether a position
// can be played. Legality checks use chess.js (BSD-2-Clause), as the rest of
// the browser board does.

import { Chess } from "chess.js";

import { RuleError, parseFen } from "../board/rules";
import { fenPieces } from "../chessboard/game";

export type Pieces = Record<string, string>;
export type Side = "w" | "b";
export type Tool = string; // a piece letter (K Q R B N P k q r b n p) or "erase"
export interface Castling {
  K: boolean;
  Q: boolean;
  k: boolean;
  q: boolean;
}
export interface EditorState {
  pieces: Pieces;
  turn: Side;
  castling: Castling;
}

export const PIECE_LETTERS = ["K", "Q", "R", "B", "N", "P", "k", "q", "r", "b", "n", "p"] as const;
export const PIECE_NAMES: Record<string, string> = {
  K: "White king",
  Q: "White queen",
  R: "White rook",
  B: "White bishop",
  N: "White knight",
  P: "White pawn",
  k: "Black king",
  q: "Black queen",
  r: "Black rook",
  b: "Black bishop",
  n: "Black knight",
  p: "Black pawn",
};
const FILES = "abcdefgh";
const NO_CASTLING: Castling = { K: false, Q: false, k: false, q: false };

export function isSquare(square: string): boolean {
  return /^[a-h][1-8]$/.test(square);
}

/** Place the tool's piece on a square; the same piece again, or the eraser, empties it. */
export function applyTool(pieces: Pieces, square: string, tool: Tool): Pieces {
  if (!isSquare(square)) return pieces;
  const next = { ...pieces };
  if (tool === "erase" || next[square] === tool) delete next[square];
  else if ((PIECE_LETTERS as readonly string[]).includes(tool)) next[square] = tool;
  return next;
}

/** Move a piece within the board, or off it (``to`` null) to remove it. */
export function movePiece(pieces: Pieces, from: string, to: string | null): Pieces {
  const piece = pieces[from];
  if (!piece || from === to) return pieces;
  const next = { ...pieces };
  delete next[from];
  if (to && isSquare(to)) next[to] = piece;
  return next;
}

/** Which castling rights the placement still allows (king and rook on their home squares). */
export function possibleCastling(pieces: Pieces): Castling {
  return {
    K: pieces.e1 === "K" && pieces.h1 === "R",
    Q: pieces.e1 === "K" && pieces.a1 === "R",
    k: pieces.e8 === "k" && pieces.h8 === "r",
    q: pieces.e8 === "k" && pieces.a8 === "r",
  };
}

export function placement(pieces: Pieces): string {
  const rows: string[] = [];
  for (let rank = 8; rank >= 1; rank -= 1) {
    let row = "";
    let empty = 0;
    for (const file of FILES) {
      const piece = pieces[`${file}${rank}`];
      if (piece) {
        if (empty) row += String(empty);
        row += piece;
        empty = 0;
      } else {
        empty += 1;
      }
    }
    rows.push(row + (empty ? String(empty) : ""));
  }
  return rows.join("/");
}

export function buildFen(state: EditorState): string {
  const allowed = possibleCastling(state.pieces);
  const rights = (["K", "Q", "k", "q"] as const).filter((r) => state.castling[r] && allowed[r]).join("");
  return `${placement(state.pieces)} ${state.turn} ${rights || "-"} - 0 1`;
}

/** An editor state from a FEN; the FEN's side to move and castling rights are kept. */
export function stateFromFen(fen: string): EditorState {
  const fields = fen.trim().split(/\s+/);
  const rights = fields[2] ?? "-";
  return {
    pieces: fenPieces(fen),
    turn: fields[1] === "b" ? "b" : "w",
    castling: { K: rights.includes("K"), Q: rights.includes("Q"), k: rights.includes("k"), q: rights.includes("q") },
  };
}

/** A pasted FEN for the editor, or a message saying what is wrong with it. */
export function readFen(text: string): EditorState | string {
  const fields = text.trim().split(/\s+/);
  const [board, turn = "w", rights = "-"] = fields;
  if (!board || text.length > 120) return "Paste a FEN: the piece placement, then w or b for the side to move.";
  const rows = board.split("/");
  if (rows.length !== 8) return "The placement needs 8 ranks separated by slashes.";
  for (const row of rows) {
    if (!/^[KQRBNPkqrbnp1-8]+$/.test(row)) return "The placement has a character that is not a piece or a digit.";
    const width = [...row].reduce((sum, c) => sum + (/\d/.test(c) ? Number(c) : 1), 0);
    if (width !== 8) return "Every rank of the placement must cover exactly 8 squares.";
  }
  if (turn !== "w" && turn !== "b") return "The side to move must be w or b.";
  if (!/^(-|K?Q?k?q?)$/.test(rights) || rights === "") return "The castling field must be - or letters from KQkq.";
  return stateFromFen(`${board} ${turn} ${rights}`);
}

export const EMPTY_STATE: EditorState = { pieces: {}, turn: "w", castling: NO_CASTLING };

function count(pieces: Pieces, letter: string): number {
  return Object.values(pieces).filter((p) => p === letter).length;
}

/**
 * Why the position cannot be played, or an empty list when it can: one king
 * each, no pawns on the first or last rank, plausible piece counts, the side
 * not to move not in check, the board's own position checks, and a game that
 * is not already over.
 */
export function problems(state: EditorState): string[] {
  const { pieces } = state;
  const out: string[] = [];
  for (const [colour, king] of [
    ["White", "K"],
    ["Black", "k"],
  ] as const) {
    const kings = count(pieces, king);
    if (kings !== 1) out.push(`${colour} needs exactly one king (${kings} on the board).`);
  }
  const backRank = Object.entries(pieces).filter(([sq, p]) => /[pP]/.test(p) && /[18]$/.test(sq));
  if (backRank.length)
    out.push(`Pawns cannot stand on the first or eighth rank (${backRank.map(([sq]) => sq).join(", ")}).`);
  for (const [colour, upper] of [
    ["White", true],
    ["Black", false],
  ] as const) {
    const own = Object.values(pieces).filter((p) => (p === p.toUpperCase()) === upper);
    if (own.length > 16) out.push(`${colour} has more than 16 pieces.`);
    if (own.filter((p) => p.toLowerCase() === "p").length > 8) out.push(`${colour} has more than 8 pawns.`);
  }
  if (out.length) return out;

  const fen = buildFen(state);
  let game: Chess;
  try {
    game = new Chess(fen);
  } catch (error) {
    return [`The position is not valid: ${(error as Error).message}`];
  }
  const other = fen.replace(/ [wb] /, state.turn === "w" ? " b " : " w ");
  try {
    if (new Chess(other).isCheck()) {
      return [`${state.turn === "w" ? "Black" : "White"} is in check but it is not their move.`];
    }
  } catch {
    // chess.js refuses some positions with the other side to move; the main load already passed.
  }
  // The board's own checks (the ones the analysis board applies), so a
  // position accepted here is one the game can start from.
  try {
    parseFen(fen);
  } catch (error) {
    if (error instanceof RuleError) return error.problems.map((p) => p.message);
    throw error;
  }
  if (game.isCheckmate()) return ["The side to move is already checkmated."];
  if (game.isStalemate()) return ["The side to move has no legal moves (stalemate)."];
  if (game.isInsufficientMaterial()) return ["Neither side has enough material to checkmate, so the game is already drawn."];
  return [];
}

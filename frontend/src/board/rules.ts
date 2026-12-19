// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Chess rules in the browser, for the public static site.
//
// The local research lab checks positions on the server. The public site has
// no server, so this module answers the same questions in the browser: FEN
// validation, legal moves, game endings, draw claims and the position ID.
// chess.js (BSD-2-Clause) does the chess: it generates moves and SAN, checks
// FEN syntax, kings, pawns and the en passant rank, detects checkmate,
// stalemate and insufficient material, and lists attackers. The few checks
// chess.js does not make are written here from the rules of chess. Answers
// are shaped like the backend API's so the page shows them the same way.

import { Chess, type PieceSymbol, type Square, validateFen } from "chess.js";

import type { BoardState, BoardStateResponse, FenProblem, LegalMove, PlayedMove } from "../types/api";

export const STARTING_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
export const MAX_FEN_LENGTH = 120;
export const MAX_PLIES = 1200;
export const MAX_PGN_CHARS = 1_000_000;

/** A rules failure, shaped like the backend's 422 answers so the page shows it the same way. */
export class RuleError extends Error {
  readonly type: string;
  readonly problems: FenProblem[];
  readonly index?: number;
  readonly move?: string;

  constructor(type: string, message: string, extra: { problems?: FenProblem[]; index?: number; move?: string } = {}) {
    super(message);
    this.name = "RuleError";
    this.type = type;
    this.problems = extra.problems ?? [];
    this.index = extra.index;
    this.move = extra.move;
  }
}

// Problem codes and messages are the backend API's (backend/mythlab/chess/positions.py).
const PROBLEM_MESSAGES: Record<string, string> = {
  empty_board: "The board has no pieces.",
  missing_king: "Each side needs exactly one king; at least one is missing.",
  too_many_kings: "A side has more than one king.",
  pawns_on_backrank: "Pawns cannot stand on the first or eighth rank.",
  invalid_castling_rights: "Castling rights do not match the king and rook squares.",
  invalid_ep_square: "The en passant square does not match a pawn that just moved two squares.",
  opposite_check: "The side that is not to move is in check, which no legal game can produce.",
  impossible_check: "The pieces giving check are arranged in a way no legal move could create.",
  too_much_material: "There is more material than promotions could explain.",
};

// chess.js validateFen messages that describe an impossible position rather than bad syntax.
const CHESSJS_PROBLEMS: [RegExp, string][] = [
  [/missing (white|black) king/i, "missing_king"],
  [/too many (white|black) kings/i, "too_many_kings"],
  [/pawns are on the edge rows/i, "pawns_on_backrank"],
  [/en-passant/i, "invalid_ep_square"],
];

type Colour = "w" | "b";
const opposite = (c: Colour): Colour => (c === "w" ? "b" : "w");

function syntaxError(message: string): RuleError {
  return new RuleError("fen_error", "The FEN is malformed.", { problems: [{ code: "syntax", message }] });
}

function impossible(codes: string[]): RuleError {
  return new RuleError("fen_error", "The FEN describes an impossible position.", {
    problems: codes.map((code) => ({ code, message: PROBLEM_MESSAGES[code] ?? code })),
  });
}

/** A FEN may leave out its last fields; they default to White to move, no castling, no en passant, 0 and 1. */
function completeFen(text: string): string {
  const fields = text.split(" ");
  const defaults = ["w", "-", "-", "0", "1"];
  return fields.length >= 6 ? text : [...fields, ...defaults.slice(fields.length - 1)].join(" ");
}

const pieceAt = (game: Chess, square: string) => game.get(square as Square);
const isPiece = (game: Chess, square: string, type: string, color: Colour) => {
  const piece = pieceAt(game, square);
  return piece !== undefined && piece !== null && piece.type === type && piece.color === color;
};

/** Checks chess.js does not make, written from the rules of chess. */
function positionProblems(game: Chess, fen: string): string[] {
  const [, turnField, castling = "-", ep = "-"] = fen.split(" ");
  const turn: Colour = turnField === "b" ? "b" : "w";
  const problems: string[] = [];

  // Each castling right needs the king and that rook on their starting squares.
  const needs: Record<string, [string, string, Colour]> = {
    K: ["e1", "h1", "w"],
    Q: ["e1", "a1", "w"],
    k: ["e8", "h8", "b"],
    q: ["e8", "a8", "b"],
  };
  if (castling !== "-") {
    for (const right of castling) {
      const need = needs[right];
      if (!need || !isPiece(game, need[0], "k", need[2]) || !isPiece(game, need[1], "r", need[2])) {
        problems.push("invalid_castling_rights");
        break;
      }
    }
  }

  // An en passant square is the square a pawn of the side that just moved skipped over.
  if (ep !== "-") {
    const file = ep[0] ?? "";
    const mover = opposite(turn);
    const [skipped, landed, origin] = turn === "w" ? ["6", "5", "7"] : ["3", "4", "2"];
    const valid =
      ep[1] === skipped &&
      isPiece(game, `${file}${landed}`, "p", mover) &&
      !pieceAt(game, `${file}${skipped}`) &&
      !pieceAt(game, `${file}${origin}`);
    if (!valid) problems.push("invalid_ep_square");
  }

  // The side that just moved cannot have left its own king in check.
  const flipped = [fen.split(" ")[0], opposite(turn), "-", "-", "0", "1"].join(" ");
  if (new Chess(flipped, { skipValidation: true }).inCheck()) problems.push("opposite_check");

  // One move can give check from at most two pieces (a discovered double check).
  const king = game.findPiece({ type: "k", color: turn })[0];
  if (king && game.attackers(king, opposite(turn)).length > 2) problems.push("impossible_check");

  // Each piece beyond the starting set must be a promoted pawn.
  for (const color of ["w", "b"] as const) {
    const count = (type: string) => game.findPiece({ type: type as PieceSymbol, color }).length;
    const promoted =
      Math.max(count("q") - 1, 0) + Math.max(count("r") - 2, 0) + Math.max(count("b") - 2, 0) + Math.max(count("n") - 2, 0);
    if (count("p") + promoted > 8) {
      problems.push("too_much_material");
      break;
    }
  }
  return problems;
}

// ------------------------------------------------------------------ positions

/** A validated position: chess.js for the moves, plus the keys of every position so far for repetition. */
export interface Position {
  game: Chess;
  history: string[];
}

function legalEp(game: Chess): string {
  const move = game.moves({ verbose: true }).find((m) => m.isEnPassant());
  return move ? move.to : "-";
}

/** The FEN as the API reports it: an en passant square only when a capture there is legal. */
export function fenOf(game: Chess): string {
  const [placement, turn, castling, , half, full] = game.fen().split(" ");
  return [placement, turn, castling, legalEp(game), half, full].join(" ");
}

/** What makes two positions the same for repetition: pieces, side to move, castling and en passant. */
export function positionKey(game: Chess): string {
  return fenOf(game).split(" ").slice(0, 4).join(" ");
}

/** The lab's position ID: "pos_" and the first 16 hex digits of SHA-256 of the position key. */
export async function positionId(key: string): Promise<string> {
  const subtle = globalThis.crypto?.subtle;
  if (!subtle) return "";
  const digest = await subtle.digest("SHA-256", new TextEncoder().encode(key));
  const hex = [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("");
  return `pos_${hex.slice(0, 16)}`;
}

/** Parse and validate a FEN. Problems are reported with the API's codes and messages. */
export function parseFen(fen: string): Position {
  const text = fen.split(/\s+/).filter(Boolean).join(" ");
  if (!text) throw new RuleError("fen_error", "The FEN is empty.", { problems: [{ code: "empty", message: "Enter a FEN string." }] });
  if (text.length > MAX_FEN_LENGTH) {
    throw new RuleError("fen_error", "The FEN is too long.", {
      problems: [{ code: "too_long", message: `A FEN is at most ${MAX_FEN_LENGTH} characters.` }],
    });
  }
  const full = completeFen(text);
  if (full.split(" ")[0] === "8/8/8/8/8/8/8/8") throw impossible(["empty_board"]);
  const check = validateFen(full);
  if (!check.ok) {
    const error = check.error ?? "The FEN could not be read.";
    const code = CHESSJS_PROBLEMS.find(([pattern]) => pattern.test(error))?.[1];
    if (code) throw impossible([code]);
    throw syntaxError(error.replace(/^Invalid FEN: /, ""));
  }
  const game = new Chess(full);
  const problems = positionProblems(game, full);
  if (problems.length) throw impossible(problems);
  return { game, history: [positionKey(game)] };
}

function halfmoveClock(game: Chess): number {
  return Number(game.fen().split(" ")[4] ?? 0);
}

function timesSeen(position: Position): number {
  const key = positionKey(position.game);
  return position.history.filter((k) => k === key).length;
}

/**
 * Endings that need no claim: checkmate, stalemate, insufficient material (as chess.js judges it),
 * 75 moves without a capture or pawn move, and the same position five times.
 */
function outcomeOf(position: Position): BoardState["outcome"] {
  const { game } = position;
  if (game.isCheckmate()) {
    const winner = opposite(game.turn());
    return { result: winner === "w" ? "1-0" : "0-1", termination: "checkmate", winner: winner === "w" ? "white" : "black" };
  }
  if (game.isStalemate()) return { result: "1/2-1/2", termination: "stalemate", winner: null };
  if (game.isInsufficientMaterial()) return { result: "1/2-1/2", termination: "insufficient_material", winner: null };
  if (halfmoveClock(game) >= 150) return { result: "1/2-1/2", termination: "seventyfive_moves", winner: null };
  if (timesSeen(position) >= 5) return { result: "1/2-1/2", termination: "fivefold_repetition", winner: null };
  return null;
}

function legalMoves(game: Chess): LegalMove[] {
  return game.moves({ verbose: true }).map((m) => ({
    uci: `${m.from}${m.to}${m.promotion ?? ""}`,
    san: m.san,
    from_square: m.from,
    to_square: m.to,
    promotion: m.promotion ?? null,
  }));
}

/** The board state the API returns for a position. */
export async function describe(position: Position): Promise<BoardState> {
  const { game } = position;
  const inCheck = game.inCheck();
  const turn = game.turn();
  const outcome = outcomeOf(position);
  return {
    fen: fenOf(game),
    position_id: await positionId(positionKey(game)),
    turn: turn === "w" ? "white" : "black",
    fullmove_number: game.moveNumber(),
    halfmove_clock: halfmoveClock(game),
    in_check: inCheck,
    check_square: inCheck ? (game.findPiece({ type: "k", color: turn })[0] ?? null) : null,
    legal_moves: legalMoves(game),
    outcome,
    // A draw may be claimed once a position has occurred three times, or after 50 moves without a capture or pawn move.
    can_claim_threefold: outcome === null && timesSeen(position) >= 3,
    can_claim_fifty_moves: outcome === null && halfmoveClock(game) >= 100,
  };
}

function playUci(position: Position, index: number, text: string): PlayedMove {
  const { game } = position;
  if (!/^[a-h][1-8][a-h][1-8][qrbn]?$/.test(text)) {
    throw new RuleError("move_error", `Move ${index + 1} ('${text}') is not valid UCI notation`, { index, move: text });
  }
  if (outcomeOf(position) !== null) {
    throw new RuleError("move_error", `Move ${index + 1} ('${text}') was played after the game had ended`, {
      index,
      move: text,
    });
  }
  const match = game.moves({ verbose: true }).find((m) => `${m.from}${m.to}${m.promotion ?? ""}` === text);
  if (!match) {
    throw new RuleError("move_error", `Move ${index + 1} ('${text}') is illegal in position ${fenOf(game)}`, {
      index,
      move: text,
    });
  }
  game.move({ from: match.from, to: match.to, promotion: match.promotion });
  position.history.push(positionKey(game));
  return { ply: index + 1, uci: text, san: match.san, fen_after: fenOf(game) };
}

/** Validate the start position, play every move in UCI, and describe the result. */
export async function replay(startFen: string, moves: string[]): Promise<BoardStateResponse> {
  if (moves.length > MAX_PLIES) {
    throw new RuleError("move_error", `Move ${MAX_PLIES + 1} exceeds the ${MAX_PLIES}-ply limit`, {
      index: MAX_PLIES,
      move: moves[MAX_PLIES],
    });
  }
  const position = parseFen(startFen);
  const start = fenOf(position.game);
  const played = moves.map((text, index) => playUci(position, index, text));
  return { start_fen: start, moves: played, state: await describe(position) };
}

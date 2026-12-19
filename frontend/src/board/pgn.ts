// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// PGN import and export in the browser, for the public static site.
//
// chess.js (BSD-2-Clause) reads and writes the PGN: headers, comments,
// annotations, the FEN and SetUp tags, and variations, of which it keeps the
// main line. This module adds what the analysis board needs around it: the
// first game of a file with several, a note when variations were left out,
// and a replay through rules.ts so the result has the same shape as the local
// lab's answer.

import { Chess } from "chess.js";

import type { PgnImportResponse } from "../types/api";
import { MAX_PGN_CHARS, RuleError, STARTING_FEN, replay } from "./rules";

const NO_GAME = "The text does not contain any PGN moves or headers.";

/** The first game of a PGN file: everything before a tag line that follows moves. */
function firstGame(text: string): string {
  const lines = text.replace(/\r\n?/g, "\n").split("\n");
  const kept: string[] = [];
  let seenMoves = false;
  for (const line of lines) {
    const trimmed = line.trim();
    if (trimmed.startsWith("[") && seenMoves) break;
    if (trimmed && !trimmed.startsWith("[") && !trimmed.startsWith("%")) seenMoves = true;
    kept.push(line);
  }
  return kept.join("\n");
}

/** Whether the movetext has a variation in parentheses, outside comments and tags. */
function hasVariations(game: string): boolean {
  const movetext = game
    .replace(/\{[^}]*\}/g, " ")
    .replace(/;[^\n]*/g, " ")
    .replace(/^\s*\[.*\]\s*$/gm, " ");
  return movetext.includes("(");
}

function looksLikePgn(game: string): boolean {
  return /^\s*\[/m.test(game) || /\d+\s*\./.test(game);
}

/** Read the first game, keep its main line, and replay it with the board rules. */
export async function importPgn(text: string): Promise<PgnImportResponse> {
  if (text.length > MAX_PGN_CHARS) {
    throw new RuleError("pgn_error", `PGN text is larger than ${MAX_PGN_CHARS.toLocaleString("en-US")} characters.`);
  }
  const game = firstGame(text);
  if (!game.trim()) throw new RuleError("pgn_error", NO_GAME);

  const chess = new Chess();
  try {
    chess.loadPgn(game, { strict: false });
  } catch (error) {
    if (!looksLikePgn(game)) throw new RuleError("pgn_error", NO_GAME);
    throw new RuleError("pgn_error", `The PGN could not be read: ${(error as Error).message}`);
  }
  const headers = chess.getHeaders();
  const moves = chess.history({ verbose: true }).map((m) => `${m.from}${m.to}${m.promotion ?? ""}`);
  const replayed = await replay(headers.FEN ?? STARTING_FEN, moves);
  return {
    headers,
    start_fen: replayed.start_fen,
    moves: replayed.moves,
    result: headers.Result ?? "*",
    errors: [],
    has_variations: hasVariations(game),
    state: replayed.state,
  };
}

/** Write the game as PGN, with the lab's standard tags and the result if the game has ended. */
export async function exportPgn(startFen: string, moves: string[], date = new Date()): Promise<{ pgn: string }> {
  const result = await replay(startFen, moves);
  const chess = new Chess(result.start_fen);
  for (const move of result.moves) {
    chess.move({ from: move.uci.slice(0, 2), to: move.uci.slice(2, 4), promotion: move.uci.slice(4) || undefined });
  }
  const pad = (n: number) => String(n).padStart(2, "0");
  chess.setHeader("Event", "Chess MythLab exploration");
  chess.setHeader("Date", `${date.getFullYear()}.${pad(date.getMonth() + 1)}.${pad(date.getDate())}`);
  chess.setHeader("Result", result.state.outcome ? result.state.outcome.result : "*");
  // chess.js can run one character past maxWidth, so 79 keeps every line within 80 columns.
  const text = chess
    .pgn({ maxWidth: 79 })
    .split("\n")
    .map((line) => line.trimEnd())
    .join("\n");
  return { pgn: `${text}\n` };
}

// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// One interface for the analysis board's rules, with two implementations:
// the local research lab's API (python-chess on the server) and the browser
// rules for the public static site (rules.ts and pgn.ts, built on chess.js;
// their move generation is compared with the backend's in tests). Both raise ApiError with the same detail shape, so
// the page shows errors the same way in either mode.

import { ApiError, api } from "../services/api";
import { isStatic } from "../services/mode";
import type { BoardStateResponse, FeaturesResponse, PgnImportResponse } from "../types/api";
import { exportPgn, importPgn } from "./pgn";
import { RuleError, replay } from "./rules";

export interface BoardService {
  boardState(startFen: string, moves: string[], signal?: AbortSignal): Promise<BoardStateResponse>;
  importPgn(pgn: string): Promise<PgnImportResponse>;
  exportPgn(startFen: string, moves: string[]): Promise<{ pgn: string }>;
  /** Position features (material, structure, mobility). Null when only the local lab computes them. */
  features: ((fen: string, signal?: AbortSignal) => Promise<FeaturesResponse>) | null;
}

export const serverBoard: BoardService = {
  boardState: (startFen, moves, signal) => api.boardState(startFen, moves, signal),
  importPgn: (pgn) => api.importPgn(pgn),
  exportPgn: (startFen, moves) => api.exportPgn(startFen, moves),
  features: (fen, signal) => api.features(fen, signal),
};

function abortError(): DOMException {
  return new DOMException("The operation was aborted.", "AbortError");
}

/** Run a browser rule as the API would answer: rule errors become ApiError 422, aborts reject. */
async function asApi<T>(run: () => Promise<T>, signal?: AbortSignal): Promise<T> {
  if (signal?.aborted) throw abortError();
  try {
    const result = await run();
    if (signal?.aborted) throw abortError();
    return result;
  } catch (error) {
    if (error instanceof RuleError) {
      throw new ApiError(422, {
        type: error.type,
        message: error.message,
        ...(error.problems.length ? { problems: error.problems } : {}),
        ...(error.index !== undefined ? { index: error.index, move: error.move } : {}),
      });
    }
    throw error;
  }
}

export const browserBoard: BoardService = {
  boardState: (startFen, moves, signal) => asApi(() => replay(startFen, moves), signal),
  importPgn: (pgn) => asApi(() => importPgn(pgn)),
  exportPgn: (startFen, moves) => asApi(() => exportPgn(startFen, moves)),
  features: null,
};

/** The rules for this build: the server in the local lab, the browser on the public site. */
export function boardService(): BoardService {
  return isStatic() ? browserBoard : serverBoard;
}

// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
import { describe, expect, it } from "vitest";

import type { LegalMove, PlayedMove } from "../types/api";
import {
  STARTING_FEN,
  candidateMoves,
  currentFen,
  fenPieces,
  gameReducer,
  initialGame,
  lastMove,
  moveRows,
  movesToCursor,
} from "./game";

const move = (ply: number, uci: string, san: string): PlayedMove => ({
  ply,
  uci,
  san,
  fen_after: `fen-after-${ply}`,
});

const history = [move(1, "e2e4", "e4"), move(2, "e7e5", "e5"), move(3, "g1f3", "Nf3")];

describe("gameReducer", () => {
  it("loads a game at its final position", () => {
    const state = gameReducer(initialGame, { type: "load", startFen: STARTING_FEN, moves: history });
    expect(state.cursor).toBe(3);
    expect(currentFen(state)).toBe("fen-after-3");
  });

  it("clamps navigation to the game", () => {
    const loaded = gameReducer(initialGame, { type: "load", startFen: STARTING_FEN, moves: history });
    expect(gameReducer(loaded, { type: "goto", ply: 99 }).cursor).toBe(3);
    expect(gameReducer(loaded, { type: "goto", ply: -5 }).cursor).toBe(0);
    expect(gameReducer(loaded, { type: "step", delta: -1 }).cursor).toBe(2);
  });

  it("shows the start position at cursor 0", () => {
    const loaded = gameReducer(initialGame, { type: "load", startFen: "custom", moves: history });
    const start = gameReducer(loaded, { type: "goto", ply: 0 });
    expect(currentFen(start)).toBe("custom");
    expect(movesToCursor(start)).toEqual([]);
    expect(lastMove(start)).toBeNull();
  });

  it("replays only the moves up to the cursor", () => {
    const loaded = gameReducer(initialGame, { type: "load", startFen: STARTING_FEN, moves: history });
    const mid = gameReducer(loaded, { type: "goto", ply: 2 });
    expect(movesToCursor(mid)).toEqual(["e2e4", "e7e5"]);
    expect(lastMove(mid)).toEqual({ from: "e7", to: "e5" });
  });

  it("replaces the history with the server's after a move", () => {
    const loaded = gameReducer(initialGame, { type: "load", startFen: STARTING_FEN, moves: history });
    const mid = gameReducer(loaded, { type: "goto", ply: 1 });
    const branched = gameReducer(mid, { type: "played", moves: [history[0]!, move(2, "c7c5", "c5")] });
    expect(branched.moves.map((m) => m.san)).toEqual(["e4", "c5"]);
    expect(branched.cursor).toBe(2);
  });

  it("resets to the starting position", () => {
    const loaded = gameReducer(initialGame, { type: "load", startFen: "x", moves: history });
    expect(gameReducer(loaded, { type: "reset" })).toEqual(initialGame);
  });
});

describe("board helpers", () => {
  it("parses FEN placement", () => {
    const pieces = fenPieces(STARTING_FEN);
    expect(pieces.e1).toBe("K");
    expect(pieces.d8).toBe("q");
    expect(pieces.e4).toBeUndefined();
    expect(Object.keys(pieces)).toHaveLength(32);
  });

  it("returns every promotion candidate for one drag", () => {
    const legal: LegalMove[] = ["q", "r", "b", "n"].map((p) => ({
      uci: `a7a8${p}`,
      san: `a8=${p.toUpperCase()}`,
      from_square: "a7",
      to_square: "a8",
      promotion: p,
    }));
    expect(candidateMoves(legal, "a7", "a8")).toHaveLength(4);
    expect(candidateMoves(legal, "a7", "b8")).toHaveLength(0);
  });

  it("numbers move rows, including games that start with Black to move", () => {
    expect(moveRows(history, STARTING_FEN).map((r) => r.number)).toEqual([1, 2]);
    const rows = moveRows(history, "4k3/8/8/8/8/8/8/4K3 b - - 0 12");
    expect(rows[0]).toMatchObject({ number: 12, black: history[0] });
    expect(rows[1]).toMatchObject({ number: 13, white: history[1], black: history[2] });
  });
});

// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// The explanation shown for a flagged move, from review results built by hand.

import { describe, expect, it } from "vitest";

import { explainMove } from "./explain";
import type { Alternative, MoveReview, PositionEval } from "./review";
import type { Score } from "./uci";

const cp = (value: number): Score => ({ kind: "cp", value });
const mate = (value: number): Score => ({ kind: "mate", value });
const line = (score: Score, ...sans: string[]): Alternative => ({
  rank: 1,
  score,
  moves: sans.map((san, i) => ({ uci: `m${i}`, san, fen: `fen-${san}` })),
});

function position(turn: "white" | "black", score: Score | null, alternatives: Alternative[], terminal: PositionEval["terminal"] = null): PositionEval {
  return { ply: 0, fen: "x w - - 0 7", turn, white: null, score, depth: 12, alternatives, legalMoves: 20, terminal };
}

function move(classification: MoveReview["classification"], missed: MoveReview["missed"] = null): MoveReview {
  return { ply: 14, san: "Nf6", uci: "g8f6", mover: "black", classification, loss: 0.3, cpLoss: 300, best: null, missed };
}

describe("explaining a flagged move", () => {
  it("compares the move played with the engine's best and names the best answer", () => {
    const before = position("black", cp(-20), [line(cp(-20), "Bc5", "Nc3")]);
    const after = position("white", cp(150), [line(cp(150), "Nxe5", "Qe7", "d4", "Nc6")]);
    const explanation = explainMove(move("mistake"), before, after);
    expect(explanation?.played).toEqual({ san: "Nf6", evaluation: "+1.50" });
    expect(explanation?.best?.move.san).toBe("Bc5");
    expect(explanation?.best?.evaluation).toBe("−0.20");
    expect(explanation?.reply.map((m) => m.san)).toEqual(["Nxe5", "Qe7", "d4"]);
    expect(explanation?.reason).toBe("White's best answer is Nxe5 Qe7 d4. The evaluation goes from −0.20 with Bc5 to +1.50 after Nf6.");
  });

  it("says when the move allows a forced mate", () => {
    const before = position("black", cp(-20), [line(cp(-20), "Bc5")]);
    const after = position("white", mate(1), [line(mate(1), "Qxf7#")]);
    expect(explainMove(move("blunder"), before, after)?.reason).toBe("Nf6 allows a forced mate: White plays Qxf7#, mate.");
    const longer = position("white", mate(3), [line(mate(3), "Qh5", "g6", "Qxf7+")]);
    expect(explainMove(move("blunder"), before, longer)?.reason).toBe("Nf6 allows a forced mate: White plays Qh5 g6 Qxf7+, mate in 3.");
  });

  it("explains a missed mate and a missed win", () => {
    const mating = position("black", mate(-2), [line(mate(-2), "Qh4+")]);
    const after = position("white", cp(-600), [line(cp(-600), "Kf1")]);
    expect(explainMove(move("good", "mate"), mating, after)?.reason).toBe("Qh4+ started a forced mate in 2; after Nf6 there is no forced mate.");
    const winning = position("black", cp(-450), [line(cp(-450), "Rxe1")]);
    const level = position("white", cp(10), [line(cp(10), "Bd2")]);
    expect(explainMove(move("blunder", "win"), winning, level)?.reason).toBe(
      "Rxe1 kept a winning position (−4.50); after Nf6 the advantage is gone (+0.10).",
    );
  });

  it("explains a move that throws the game away into a draw", () => {
    const winning = position("black", cp(-500), [line(cp(-500), "Qg2#")]);
    const stalemate = position("white", cp(0), [], "stalemate");
    expect(explainMove(move("blunder", "win"), winning, stalemate)?.reason).toBe(
      "Nf6 ends the game in a draw (stalemate), while Qg2# kept the game going.",
    );
  });

  it("has nothing to add for good, best or forced moves", () => {
    const before = position("black", cp(0), [line(cp(0), "Bc5")]);
    const after = position("white", cp(10), [line(cp(10), "Nc3")]);
    for (const c of ["good", "best", "forced"] as const) expect(explainMove(move(c), before, after)).toBeNull();
  });
});

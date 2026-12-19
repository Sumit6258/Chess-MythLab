// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Game review logic, with scripted engine answers so every judgement is checked against known numbers.

import { describe, expect, it, vi } from "vitest";

import { replay } from "../board/rules";
import type { SearchLimits, SearchPosition, SearchResult } from "./engine";
import { buildReview, expectedScore, judgeMove, positionsOf, pvToSan, reviewGame, withResult, whiteScore } from "./review";
import type { Score } from "./uci";

const START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
const LIMITS: SearchLimits = { depth: 12, movetimeMs: 500, multipv: 2 };
const cp = (value: number): Score => ({ kind: "cp", value });
const mate = (value: number): Score => ({ kind: "mate", value });

/** Engine answers by ply: lines as [first move of the line (and more), score from the side to move]. */
type Script = Record<number, [string[], Score][]>;

function scripted(script: Script) {
  const calls: SearchPosition[] = [];
  const analyse = vi.fn(async (position: SearchPosition): Promise<SearchResult> => {
    calls.push(position);
    const lines = (script[position.moves.length] ?? []).map(([pv, score], index) => ({ multipv: index + 1, depth: 12, score, pv }));
    return { bestMove: lines[0]?.pv[0] ?? null, depth: 12, lines };
  });
  return { analyse, calls };
}

// 1. e4 e5 2. Qh5 Nc6 3. Bc4 Nf6 4. Qxf7#
const SCHOLAR = ["e2e4", "e7e5", "d1h5", "b8c6", "f1c4", "g8f6", "h5f7"];
const SCHOLAR_SCRIPT: Script = {
  0: [[["e2e4", "e7e5"], cp(30)], [["d2d4"], cp(25)]],
  1: [[["e7e5"], cp(-30)], [["c7c5"], cp(-35)]],
  2: [[["g1f3", "b8c6"], cp(30)], [["d1h5"], cp(0)]],
  3: [[["b8c6"], cp(-10)], [["g7g6"], cp(-60)]],
  4: [[["f1c4"], cp(20)], [["h5e5"], cp(10)]],
  5: [[["g7g6"], cp(-20)], [["d8e7"], cp(-40)]],
  6: [[["h5f7"], mate(1)], [["c4f7"], cp(250)]],
};

async function scholarReview() {
  const game = await replay(START, SCHOLAR);
  const { analyse, calls } = scripted(SCHOLAR_SCRIPT);
  const review = await reviewGame(START, game.moves, analyse, { limits: LIMITS });
  return { review, calls, game };
}

describe("expected score", () => {
  it("follows the Elo curve and counts a forced mate as decided", () => {
    expect(expectedScore(cp(0))).toBe(0.5);
    expect(expectedScore(cp(400))).toBeCloseTo(10 / 11, 6);
    expect(expectedScore(cp(-400))).toBeCloseTo(1 / 11, 6);
    expect(expectedScore(mate(3))).toBe(1);
    expect(expectedScore(mate(-1))).toBe(0);
  });

  it("turns a side-to-move score into White's view", () => {
    expect(whiteScore(cp(50), "black")).toEqual(cp(-50));
    expect(whiteScore(mate(2), "white")).toEqual(mate(2));
  });
});

describe("engine lines", () => {
  it("converts UCI lines to SAN and stops at a move that does not fit", () => {
    expect(pvToSan(START, ["e2e4", "e7e5", "g1f3"]).map((m) => m.san)).toEqual(["e4", "e5", "Nf3"]);
    expect(pvToSan(START, ["e2e4", "e2e4"]).map((m) => m.san)).toEqual(["e4"]);
    expect(pvToSan("8/P7/8/8/8/8/8/k6K w - - 0 1", ["a7a8n"])[0]?.san).toBe("a8=N");
  });
});

describe("reviewing a game", () => {
  it("analyses every unfinished position once, with the game history", async () => {
    const { review, calls } = await scholarReview();
    expect(calls).toHaveLength(7);
    expect(calls[3]).toEqual({ startFen: START, moves: ["e2e4", "e7e5", "d1h5"] });
    expect(review.complete).toBe(true);
    expect(review.positions[7]?.terminal).toBe("checkmate");
    expect(review.positions[7]?.white).toBe(1);
  });

  it("judges each move by the expected score it gave away", async () => {
    const { review } = await scholarReview();
    const byPly = Object.fromEntries(review.moves.map((m) => [m.ply, m]));
    expect(byPly[1]?.classification).toBe("best");
    // Qh5 was the engine's second choice: 0.30 against 0.00 costs about 0.04.
    expect(byPly[3]?.classification).toBe("good");
    expect(byPly[3]?.loss).toBeCloseTo(expectedScore(cp(30)) - 0.5, 6);
    expect(byPly[3]?.best?.san).toBe("Nf3");
    // Nf6 allowed mate in one: a blunder, judged from the next position since it was not among the lines.
    expect(byPly[6]?.classification).toBe("blunder");
    expect(byPly[6]?.loss).toBeCloseTo(expectedScore(cp(-20)), 6);
    expect(byPly[6]?.cpLoss).toBe(1000 - 20);
    expect(byPly[7]?.classification).toBe("best");
  });

  it("summarises each side", async () => {
    const { review } = await scholarReview();
    expect(review.summary.white).toMatchObject({ moves: 4, inaccuracies: 0, mistakes: 0, blunders: 0, missed: 0 });
    expect(review.summary.black).toMatchObject({ moves: 3, blunders: 1 });
    expect(review.summary.white.acpl).toBe(Math.round(30 / 4));
    expect(review.summary.black.acpl).toBe(Math.round((1000 - 20) / 3));
  });

  it("records alternatives from White's side with SAN lines", async () => {
    const { review } = await scholarReview();
    const position = review.positions[1];
    expect(position?.alternatives.map((a) => [a.moves[0]?.san, a.score])).toEqual([
      ["e5", cp(30)],
      ["c5", cp(35)],
    ]);
    expect(position?.white).toBeCloseTo(expectedScore(cp(30)), 6);
  });

  it("reports progress and fills the review in as it goes", async () => {
    const game = await replay(START, SCHOLAR);
    const { analyse } = scripted(SCHOLAR_SCRIPT);
    const progress: [number, number, number][] = [];
    await reviewGame(START, game.moves, analyse, {
      limits: LIMITS,
      onProgress: (done, total, review) => progress.push([done, total, review.moves.length]),
    });
    expect(progress[0]).toEqual([0, 7, 0]);
    expect(progress.at(-1)).toEqual([7, 7, 7]);
    expect(progress.map((p) => p[2])).toEqual([0, 0, 1, 2, 3, 4, 5, 7]);
  });

  it("waits while analysis is paused and reuses cached positions", async () => {
    const game = await replay(START, SCHOLAR.slice(0, 2));
    const { analyse } = scripted(SCHOLAR_SCRIPT);
    const whenAllowed = vi.fn(async () => undefined);
    const cache = new Map<string, SearchResult>();
    await reviewGame(START, game.moves, analyse, { limits: LIMITS, whenAllowed, cache });
    expect(whenAllowed).toHaveBeenCalledTimes(3);
    await reviewGame(START, game.moves, analyse, { limits: LIMITS, cache });
    expect(analyse).toHaveBeenCalledTimes(3);
    await reviewGame(START, game.moves, analyse, { limits: { ...LIMITS, depth: 18 }, cache });
    expect(analyse).toHaveBeenCalledTimes(6);
  });

  it("stops when cancelled", async () => {
    const game = await replay(START, SCHOLAR);
    const controller = new AbortController();
    const { analyse } = scripted(SCHOLAR_SCRIPT);
    analyse.mockImplementationOnce(async () => {
      controller.abort();
      return { bestMove: null, depth: 1, lines: [{ multipv: 1, depth: 1, score: cp(0), pv: ["e2e4"] }] };
    });
    await expect(reviewGame(START, game.moves, analyse, { limits: LIMITS, signal: controller.signal })).rejects.toMatchObject({
      name: "AbortError",
    });
    expect(analyse).toHaveBeenCalledTimes(1);
  });
});

describe("judging single moves", () => {
  async function judge(fen: string, uci: string, before: [string[], Score][], afterScore: Score) {
    const game = await replay(fen, [uci]);
    const [p0, p1] = positionsOf(fen, game.moves);
    if (!p0 || !p1) throw new Error("positions");
    const analysedBefore = withResult(p0, { bestMove: null, depth: 12, lines: before.map(([pv, score], i) => ({ multipv: i + 1, depth: 12, score, pv })) });
    const analysedAfter = p1.terminal ? p1 : withResult(p1, { bestMove: null, depth: 12, lines: [{ multipv: 1, depth: 12, score: afterScore, pv: [] }] });
    // A line with no moves still carries the evaluation.
    const after = p1.terminal ? analysedAfter : { ...analysedAfter, score: whiteScore(afterScore, p1.turn), white: expectedScore(whiteScore(afterScore, p1.turn)) };
    const move = game.moves[0];
    if (!move) throw new Error("move");
    return judgeMove(move, analysedBefore, after);
  }

  it("marks a move with no alternative as forced", async () => {
    const review = await judge("7k/8/8/8/8/8/6q1/7K w - - 0 1", "h1g2", [[["h1g2"], cp(0)]], cp(0));
    expect(review).toMatchObject({ classification: "forced", loss: 0 });
  });

  it("grades inaccuracies, mistakes and blunders by the thresholds", async () => {
    const fen = "r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3";
    const grade = async (after: number) => (await judge(fen, "a2a3", [[["f1b5"], cp(50)]], cp(-after)))?.classification;
    expect(await grade(30)).toBe("good");
    expect(await grade(-10)).toBe("inaccuracy");
    expect(await grade(-60)).toBe("mistake");
    expect(await grade(-150)).toBe("blunder");
  });

  it("flags a missed mate and a missed win", async () => {
    const fen = "6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1";
    const missedMate = await judge(fen, "g2g3", [[["d1d8"], mate(1)]], cp(-500));
    expect(missedMate).toMatchObject({ missed: "mate", classification: "good" });
    const missedWin = await judge(fen, "g2g3", [[["d1d8"], cp(400)]], cp(-50));
    expect(missedWin).toMatchObject({ missed: "win", classification: "blunder" });
    const kept = await judge(fen, "d1d8", [[["d1d8"], mate(1)]], cp(0));
    expect(kept).toMatchObject({ classification: "best", missed: null });
  });

  it("waits for both positions before judging", async () => {
    const game = await replay(START, ["e2e4"]);
    const positions = positionsOf(START, game.moves);
    expect(buildReview(START, game.moves, positions).moves).toEqual([]);
    expect(buildReview(START, game.moves, positions).complete).toBe(false);
  });
});

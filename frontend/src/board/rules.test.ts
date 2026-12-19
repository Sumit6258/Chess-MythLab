// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// The browser rules of the public site. Move generation is compared with
// reference output from the backend (parity.fixture.json, written by
// backend/tests/board_parity.py). FEN validation, game endings, draw claims and
// PGN are tested here against the rules of chess.

import { describe, expect, it } from "vitest";

import fixture from "./parity.fixture.json";
import { exportPgn, importPgn } from "./pgn";
import { RuleError, STARTING_FEN, replay } from "./rules";

interface StateCase {
  start_fen: string;
  moves: string[];
  expect?: {
    start_fen: string;
    played: [string, string, string][];
    fen: string;
    position_id: string;
    turn: string;
    fullmove_number: number;
    halfmove_clock: number;
    in_check: boolean;
    check_square: string | null;
    legal: string[];
  };
  error?: { type: string; message: string };
}

async function failure(run: () => Promise<unknown>): Promise<RuleError> {
  try {
    await run();
  } catch (error) {
    if (error instanceof RuleError) return error;
    throw error;
  }
  throw new Error("expected a rules error");
}

const problemCodes = async (fen: string) => (await failure(() => replay(fen, []))).problems.map((p) => p.code);
const label = (c: StateCase) => `${c.start_fen.trim().slice(0, 44)} + ${c.moves.length} moves`;
const SHUFFLE = ["g1f3", "g8f6", "f3g1", "f6g8"];

describe("move generation matches the local lab", () => {
  it.each((fixture.states as unknown as StateCase[]).map((c) => [label(c), c] as const))("%s", async (_name, c) => {
    if (c.error) {
      const error = await failure(() => replay(c.start_fen, c.moves));
      expect(error.type).toBe(c.error.type);
      expect(error.message).toBe(c.error.message);
      return;
    }
    const want = c.expect;
    if (!want) throw new Error("fixture case without expectation");
    const got = await replay(c.start_fen, c.moves);
    expect(got.start_fen).toBe(want.start_fen);
    expect(got.moves.map((m) => [m.uci, m.san, m.fen_after])).toEqual(want.played);
    const s = got.state;
    expect({
      fen: s.fen,
      position_id: s.position_id,
      turn: s.turn,
      fullmove_number: s.fullmove_number,
      halfmove_clock: s.halfmove_clock,
      in_check: s.in_check,
      check_square: s.check_square,
    }).toEqual({
      fen: want.fen,
      position_id: want.position_id,
      turn: want.turn,
      fullmove_number: want.fullmove_number,
      halfmove_clock: want.halfmove_clock,
      in_check: want.in_check,
      check_square: want.check_square,
    });
    expect(s.legal_moves.map((m) => `${m.uci} ${m.san}`).sort()).toEqual(want.legal);
  });
});

describe("FEN validation", () => {
  it("accepts a FEN with its last fields left out", async () => {
    expect((await replay("8/8/8/8/8/8/8/K6k", [])).start_fen).toBe("8/8/8/8/8/8/8/K6k w - - 0 1");
    expect((await replay("8/8/8/8/8/8/8/K6k b", [])).state.turn).toBe("black");
  });

  it("reports empty, overlong and malformed input", async () => {
    expect(await problemCodes("   ")).toEqual(["empty"]);
    expect(await problemCodes("x".repeat(121))).toEqual(["too_long"]);
    for (const fen of [
      "rnbqkbnr/pppppppp/9/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
      "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP w KQkq - 0 1",
      "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR x KQkq - 0 1",
      "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w XYZ - 0 1",
      "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - -1 1",
      "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1 extra",
    ]) {
      const error = await failure(() => replay(fen, []));
      expect(error.message, fen).toBe("The FEN is malformed.");
      expect(error.problems[0]?.code, fen).toBe("syntax");
    }
  });

  it.each([
    ["an empty board", "8/8/8/8/8/8/8/8 w - - 0 1", "empty_board"],
    ["a missing king", "8/8/8/8/8/8/8/K7 w - - 0 1", "missing_king"],
    ["two kings on one side", "8/8/8/8/8/8/8/KK5k w - - 0 1", "too_many_kings"],
    ["a pawn on the first or eighth rank", "P7/8/8/8/8/8/8/K6k w - - 0 1", "pawns_on_backrank"],
    ["castling rights without the rooks", "4k3/8/8/8/8/8/8/4K3 w KQkq - 0 1", "invalid_castling_rights"],
    ["castling rights with the king moved", "4k3/8/8/8/8/8/8/R4K1R w K - 0 1", "invalid_castling_rights"],
    ["an en passant square on the wrong rank", "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR w KQkq e3 0 1", "invalid_ep_square"],
    ["an en passant square with no pawn behind it", "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq e6 0 1", "invalid_ep_square"],
    ["the side not to move in check", "4k3/4Q3/8/8/8/8/8/4K3 w - - 0 1", "opposite_check"],
    ["three pieces giving check", "k7/4r3/8/8/8/3n1n2/8/4K3 w - - 0 1", "impossible_check"],
    ["more pieces than promotions allow", "QQQQQQQQ/QQQQQQQQ/8/8/8/8/8/K6k w - - 0 1", "too_much_material"],
  ])("rejects %s", async (_name, fen, code) => {
    const error = await failure(() => replay(fen, []));
    expect(error.type).toBe("fen_error");
    expect(error.message).toBe("The FEN describes an impossible position.");
    expect(error.problems.map((p) => p.code)).toContain(code);
    expect(error.problems[0]?.message).toBeTruthy();
  });

  it("accepts legal positions with castling rights, en passant and promoted pieces", async () => {
    for (const fen of [
      STARTING_FEN,
      "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1",
      "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq e6 0 2",
      "4k3/8/8/8/8/8/8/QQ2K3 w - - 0 60",
      "4k3/8/8/8/8/2n5/8/4K3 w - - 0 1",
    ]) {
      await expect(replay(fen, []), fen).resolves.toBeTruthy();
    }
  });

  it("shows an en passant square only when the capture is legal", async () => {
    const opened = await replay(STARTING_FEN, ["e2e4", "a7a6", "e4e5", "d7d5"]);
    expect(opened.state.fen.split(" ")[3]).toBe("d6");
    expect(opened.state.legal_moves.map((m) => m.san)).toContain("exd6");
    const pinned = await replay("8/8/8/KPp4r/8/8/8/4k3 w - c6 0 1", []);
    expect(pinned.state.fen.split(" ")[3]).toBe("-");
  });
});

describe("moves", () => {
  it("rejects illegal moves, bad notation and moves after the end", async () => {
    expect((await failure(() => replay(STARTING_FEN, ["e2e5"]))).message).toMatch(/Move 1 \('e2e5'\) is illegal/);
    expect((await failure(() => replay(STARTING_FEN, ["e7e8k"]))).message).toMatch(/not valid UCI notation/);
    expect((await failure(() => replay(STARTING_FEN, ["f2f3", "e7e5", "g2g4", "d8h4", "a2a3"]))).message).toMatch(
      /Move 5 \('a2a3'\) was played after the game had ended/,
    );
  });

  it("plays castling, en passant and every promotion", async () => {
    const castled = await replay(STARTING_FEN, ["e2e4", "e7e5", "g1f3", "b8c6", "f1c4", "f8c5", "e1g1", "g8f6"]);
    expect(castled.moves[6]?.san).toBe("O-O");
    const ep = await replay(STARTING_FEN, ["e2e4", "a7a6", "e4e5", "d7d5", "e5d6"]);
    expect(ep.moves[4]?.san).toBe("exd6");
    const promotions = (await replay("8/P7/8/8/8/8/8/k6K w - - 0 1", [])).state.legal_moves
      .filter((m) => m.from_square === "a7")
      .map((m) => m.promotion)
      .sort();
    expect(promotions).toEqual(["b", "n", "q", "r"]);
  });
});

describe("game endings and draw claims", () => {
  const outcome = async (fen: string, moves: string[] = []) => (await replay(fen, moves)).state.outcome;

  it("ends the game on checkmate and stalemate", async () => {
    expect(await outcome(STARTING_FEN, ["f2f3", "e7e5", "g2g4", "d8h4"])).toEqual({
      result: "0-1",
      termination: "checkmate",
      winner: "black",
    });
    expect(await outcome("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1")).toMatchObject({ result: "1/2-1/2", termination: "stalemate" });
  });

  it("ends the game when neither side can mate", async () => {
    for (const fen of ["8/8/8/4k3/8/8/8/4K3 w - - 0 1", "8/8/8/4k3/8/8/8/2B1K3 w - - 0 1", "8/8/8/4k3/8/8/8/1N2K3 w - - 0 1"]) {
      expect(await outcome(fen), fen).toMatchObject({ termination: "insufficient_material" });
    }
    expect(await outcome("8/8/8/4k3/8/8/4P3/4K3 w - - 0 1")).toBeNull();
    expect(await outcome("8/8/8/4kq2/8/8/8/1N2K3 w - - 0 1")).toBeNull();
  });

  it("allows a claim at 50 moves and ends the game at 75", async () => {
    const fifty = await replay("8/8/8/4k3/8/8/4P3/R3K3 w - - 99 80", ["a1a2"]);
    expect(fifty.state.can_claim_fifty_moves).toBe(true);
    expect(fifty.state.outcome).toBeNull();
    expect((await replay("8/8/8/4k3/8/8/4P3/R3K3 w - - 98 80", ["a1a2"])).state.can_claim_fifty_moves).toBe(false);
    expect(await outcome("8/8/8/4k3/8/8/4P3/R3K3 w - - 149 120", ["a1a2"])).toMatchObject({ termination: "seventyfive_moves" });
    expect(await outcome("8/8/8/4k3/8/8/4P3/R3K3 w - - 149 120", ["e2e3"])).toBeNull();
  });

  it("allows a claim on the third repetition and ends the game on the fifth", async () => {
    const twice = await replay(STARTING_FEN, SHUFFLE);
    expect(twice.state.can_claim_threefold).toBe(false);
    const thrice = await replay(STARTING_FEN, [...SHUFFLE, ...SHUFFLE]);
    expect(thrice.state.can_claim_threefold).toBe(true);
    expect(thrice.state.outcome).toBeNull();
    expect((await replay(STARTING_FEN, [...SHUFFLE, ...SHUFFLE, ...SHUFFLE, ...SHUFFLE])).state.outcome).toMatchObject({
      termination: "fivefold_repetition",
    });
  });
});

describe("PGN import", () => {
  it("reads an ordinary game with its headers and result", async () => {
    const game = await importPgn(
      '[Event "Club"]\n[White "A"]\n[Black "B"]\n[Result "1-0"]\n\n1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 1-0',
    );
    expect(game.moves.map((m) => m.san)).toEqual(["e4", "e5", "Nf3", "Nc6", "Bb5", "a6"]);
    expect(game.headers).toMatchObject({ Event: "Club", White: "A", Black: "B", Result: "1-0" });
    expect(game.result).toBe("1-0");
    expect(game.start_fen).toBe(STARTING_FEN);
    expect(game.has_variations).toBe(false);
    expect(game.state.turn).toBe("white");
  });

  it("keeps the main line and notes that variations were left out", async () => {
    const game = await importPgn("1. e4 (1. d4 (1. c4 e5) d5) e5 {a comment} 2. Nf3 $1 Nc6!? ; note\n3. Bc4 *");
    expect(game.moves.map((m) => m.san)).toEqual(["e4", "e5", "Nf3", "Nc6", "Bc4"]);
    expect(game.has_variations).toBe(true);
    expect((await importPgn("1. e4 {not (a variation)} e5 *")).has_variations).toBe(false);
  });

  it("reads castling written with zeros, promotions, checkmate and Windows line endings", async () => {
    expect((await importPgn("1. e4 e5 2. Nf3 Nc6 3. Bc4 Bc5 4. 0-0 Nf6 *")).moves[6]?.san).toBe("O-O");
    const promoted = await importPgn('[FEN "8/P7/8/8/8/8/8/k6K w - - 0 1"]\n\n1. a8=Q+ Kb2 *');
    expect(promoted.moves.map((m) => m.uci)).toEqual(["a7a8q", "a1b2"]);
    const mate = await importPgn("1. f3 e5 2. g4 Qh4# 0-1");
    expect(mate.state.outcome).toMatchObject({ termination: "checkmate" });
    expect((await importPgn('[Event "W"]\r\n\r\n1. e4 e5 *\r\n')).moves).toHaveLength(2);
  });

  it("starts from a FEN tag, also with Black to move", async () => {
    const game = await importPgn('[SetUp "1"]\n[FEN "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1"]\n\n1... e5 2. Nf3 *');
    expect(game.start_fen).toBe("rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1");
    expect(game.moves.map((m) => m.san)).toEqual(["e5", "Nf3"]);
  });

  it("reads only the first game of a file with several", async () => {
    const game = await importPgn('[Event "one"]\n\n1. e4 e5 1-0\n\n[Event "two"]\n\n1. d4 d5 0-1');
    expect(game.headers.Event).toBe("one");
    expect(game.moves.map((m) => m.san)).toEqual(["e4", "e5"]);
  });

  it("accepts a game with headers and no moves", async () => {
    const game = await importPgn('[Event "Empty"]\n\n*');
    expect(game.moves).toEqual([]);
    expect(game.headers.Event).toBe("Empty");
  });

  it("refuses illegal moves, impossible FEN tags and text that is not PGN", async () => {
    const illegal = await failure(() => importPgn("1. e4 e5 2. Ke3 Nc6 *"));
    expect(illegal.type).toBe("pgn_error");
    expect(illegal.message).toMatch(/^The PGN could not be read: .*Ke3/);
    expect((await failure(() => importPgn('[FEN "8/8/8/8/8/8/8/8 w - - 0 1"]\n\n*'))).type).toMatch(/pgn_error|fen_error/);
    expect((await failure(() => importPgn("hello world"))).message).toBe("The text does not contain any PGN moves or headers.");
    expect((await failure(() => importPgn(""))).message).toBe("The text does not contain any PGN moves or headers.");
    expect((await failure(() => importPgn("x".repeat(1_000_001)))).message).toMatch(/larger than 1,000,000 characters/);
  });
});

describe("PGN export", () => {
  const date = new Date(2000, 0, 1);

  it("writes the standard tags, the moves and the result", async () => {
    const { pgn } = await exportPgn(STARTING_FEN, ["f2f3", "e7e5", "g2g4", "d8h4"], date);
    expect(pgn).toContain('[Event "Chess MythLab exploration"]');
    expect(pgn).toContain('[Date "2000.01.01"]');
    expect(pgn).toContain('[Result "0-1"]');
    expect(pgn).toContain("1. f3 e5 2. g4 Qh4# 0-1");
    expect(pgn).not.toContain("[FEN");
    expect(pgn.endsWith("\n")).toBe(true);
  });

  it("marks an unfinished game and records a non-standard start", async () => {
    const start = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1";
    const { pgn } = await exportPgn(start, ["e7e5", "g1f3"], date);
    expect(pgn).toContain('[Result "*"]');
    expect(pgn).toContain('[SetUp "1"]');
    expect(pgn).toContain(`[FEN "${start}"]`);
  });

  it("round-trips a long game through import", async () => {
    const moves = (await importPgn(
      "1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 4. Ba4 Nf6 5. O-O Be7 6. Re1 b5 7. Bb3 d6 8. c3 O-O 9. h3 Nb8 10. d4 Nbd7 *",
    )).moves.map((m) => m.uci);
    const { pgn } = await exportPgn(STARTING_FEN, moves, date);
    expect(pgn.split("\n").every((line) => line.length <= 80)).toBe(true);
    expect((await importPgn(pgn)).moves.map((m) => m.uci)).toEqual(moves);
    const fromBlack = await exportPgn("rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1", ["e7e5", "g1f3"], date);
    expect((await importPgn(fromBlack.pgn)).moves.map((m) => m.uci)).toEqual(["e7e5", "g1f3"]);
  });
});

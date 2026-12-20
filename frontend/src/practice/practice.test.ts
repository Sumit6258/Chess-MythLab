// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Practice rules that need no board: the position editor, the levels, the
// game helpers (turns, take-backs, results, PGN) and the stored session.

import { Chess } from "chess.js";
import { afterEach, describe, expect, it } from "vitest";

import { STARTING_FEN } from "../board/rules";
import {
  EMPTY_STATE,
  type EditorState,
  applyTool,
  buildFen,
  movePiece,
  placement,
  possibleCastling,
  problems,
  readFen,
  stateFromFen,
} from "./editor";
import { canTakeBack, practicePgn, result, reviewLink, sideAfter, takeBack } from "./game";
import { DEFAULT_LEVEL, HINT, LEVELS, levelById } from "./levels";
import { type PracticeSession, SESSION_KEY, clearSession, loadSession, saveSession, validSession } from "./session";

const state = (fen: string): EditorState => stateFromFen(fen);
const session = (changes: Partial<PracticeSession> = {}): PracticeSession => ({
  version: 1,
  startFen: STARTING_FEN,
  moves: [],
  player: "white",
  level: DEFAULT_LEVEL,
  ended: null,
  ...changes,
});

describe("position editor", () => {
  it("places, replaces and clears pieces with the chosen tool", () => {
    let pieces = applyTool({}, "e4", "Q");
    expect(pieces).toEqual({ e4: "Q" });
    pieces = applyTool(pieces, "e4", "n");
    expect(pieces).toEqual({ e4: "n" });
    expect(applyTool(pieces, "e4", "n")).toEqual({});
    expect(applyTool(pieces, "e4", "erase")).toEqual({});
    expect(applyTool(pieces, "i9", "Q")).toBe(pieces);
    expect(applyTool(pieces, "d4", "X")).toEqual({ e4: "n" });
  });

  it("moves pieces on the board and removes them when dragged off", () => {
    expect(movePiece({ e2: "P" }, "e2", "e4")).toEqual({ e4: "P" });
    expect(movePiece({ e2: "P", e4: "n" }, "e2", "e4")).toEqual({ e4: "P" });
    expect(movePiece({ e2: "P" }, "e2", null)).toEqual({});
    const pieces = { e2: "P" };
    expect(movePiece(pieces, "d2", "d4")).toBe(pieces);
  });

  it("offers castling only with the king and rook on their home squares", () => {
    expect(possibleCastling(state(STARTING_FEN).pieces)).toEqual({ K: true, Q: true, k: true, q: true });
    expect(possibleCastling({ e1: "K", a1: "R", e8: "k", h8: "r" })).toEqual({ K: false, Q: true, k: true, q: false });
    expect(possibleCastling({ e1: "K", h1: "r" })).toEqual({ K: false, Q: false, k: false, q: false });
  });

  it("builds the FEN, dropping castling rights the placement no longer allows", () => {
    expect(buildFen(state(STARTING_FEN))).toBe(STARTING_FEN);
    const noRook = state(STARTING_FEN);
    delete noRook.pieces.h1;
    expect(buildFen(noRook)).toBe("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBN1 w Qkq - 0 1");
    expect(buildFen({ ...EMPTY_STATE, pieces: { e1: "K", e8: "k" }, turn: "b" })).toBe("4k3/8/8/8/8/8/8/4K3 b - - 0 1");
    expect(placement({})).toBe("8/8/8/8/8/8/8/8");
  });

  it("reads a pasted FEN and explains what is wrong with a bad one", () => {
    const read = readFen("8/8/8/4k3/8/8/8/R3K3 b Q - 3 40");
    expect(typeof read).toBe("object");
    expect(read).toMatchObject({ turn: "b", castling: { Q: true, K: false }, pieces: { e5: "k", a1: "R", e1: "K" } });
    expect(readFen("8/8/8")).toMatch(/8 ranks/);
    expect(readFen("8/8/8/8/8/8/8/9 w - - 0 1")).toMatch(/not a piece or a digit|exactly 8 squares/);
    expect(readFen("8/8/8/8/8/8/8/7 w - - 0 1")).toMatch(/exactly 8 squares/);
    expect(readFen("8/8/8/8/8/8/8/X7 w - - 0 1")).toMatch(/not a piece or a digit/);
    expect(readFen("8/8/8/8/8/8/8/8 x - - 0 1")).toMatch(/w or b/);
    expect(readFen("8/8/8/8/8/8/8/8 w ZZ - 0 1")).toMatch(/castling/);
    expect(readFen("")).toMatch(/Paste a FEN/);
    expect(readFen(`${"8/".repeat(60)}8 w - - 0 1`)).toMatch(/Paste a FEN/);
  });

  it("accepts playable positions", () => {
    expect(problems(state(STARTING_FEN))).toEqual([]);
    expect(problems(state("8/8/8/4k3/8/8/8/R3K3 w Q - 0 1"))).toEqual([]);
    expect(problems(state("8/8/8/4k3/8/8/8/R3K3 b - - 0 1"))).toEqual([]);
  });

  it("refuses positions a game cannot start from", () => {
    expect(problems(EMPTY_STATE)).toEqual([
      "White needs exactly one king (0 on the board).",
      "Black needs exactly one king (0 on the board).",
    ]);
    expect(problems(state("4k3/8/8/8/8/8/8/K3K3 w - - 0 1"))[0]).toMatch(/White needs exactly one king \(2/);
    expect(problems(state("P3k3/8/8/8/8/8/8/4K3 w - - 0 1"))[0]).toMatch(/first or eighth rank \(a8\)/);
    expect(problems(state("4k3/pppppppp/p7/8/8/8/8/4K3 w - - 0 1"))).toContain("Black has more than 8 pawns.");
    // Black is in check with White to move.
    expect(problems(state("4k3/8/8/8/8/8/8/4KR2 w - - 0 1"))).toEqual([]);
    expect(problems(state("4k3/4R3/8/8/8/8/8/4K3 w - - 0 1"))).toEqual(["Black is in check but it is not their move."]);
    // Fool's mate and a stalemate.
    const mated = "rnb1kbnr/pppp1ppp/8/4p3/6Pq/5P2/PPPPP2P/RNBQKBNR w KQkq - 0 1";
    expect(problems(state(mated))).toEqual(["The side to move is already checkmated."]);
    expect(problems(state("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1"))[0]).toMatch(/stalemate/);
    expect(problems(state("4k3/8/8/8/8/8/8/4K3 w - - 0 1"))[0]).toMatch(/enough material/);
    // Checks no single move can give, found by the board's own rules.
    const tripleCheck = problems(state("4k3/8/3N4/1B6/8/8/8/4RK2 b - - 0 1"));
    expect(tripleCheck).toHaveLength(1);
    expect(tripleCheck[0]).toMatch(/check/i);
    expect(problems(state("QQQQkQQQ/QQ6/8/8/8/8/8/4K3 b - - 0 1")).join(" ")).toMatch(/./);
  });
});

describe("levels", () => {
  it("get stronger and slower level by level, with no rating claims", () => {
    expect(LEVELS.map((l) => l.id)).toEqual([1, 2, 3, 4, 5, 6]);
    for (let i = 1; i < LEVELS.length; i += 1) {
      const [a, b] = [LEVELS[i - 1], LEVELS[i]];
      expect(b?.skill).toBeGreaterThan(a?.skill ?? 99);
      expect(b?.depth).toBeGreaterThan(a?.depth ?? 99);
      expect(b?.movetimeMs).toBeGreaterThan(a?.movetimeMs ?? 99999);
    }
    expect(LEVELS.every((l) => l.skill >= 0 && l.skill <= 20 && l.movetimeMs <= 1500 && l.depth <= 16)).toBe(true);
    expect(LEVELS.some((l) => /elo|rating/i.test(l.label + l.description))).toBe(false);
    expect(HINT.skill).toBe(20);
    expect(levelById(99)).toBe(LEVELS[DEFAULT_LEVEL - 1]);
  });
});

describe("practice game", () => {
  it("knows whose move each ply is", () => {
    expect(sideAfter(STARTING_FEN, 0)).toBe("white");
    expect(sideAfter(STARTING_FEN, 3)).toBe("black");
    expect(sideAfter("8/8/8/4k3/8/8/8/R3K3 b - - 0 1", 0)).toBe("black");
    expect(sideAfter("8/8/8/4k3/8/8/8/R3K3 b - - 0 1", 1)).toBe("white");
  });

  it("takes back the player's last move and the engine's reply", () => {
    expect(takeBack(session({ moves: ["e2e4", "e7e5", "g1f3", "b8c6"] }))).toEqual(["e2e4", "e7e5"]);
    // The engine has not replied yet (or the player's move ended the game).
    expect(takeBack(session({ moves: ["e2e4", "e7e5", "g1f3"] }))).toEqual(["e2e4", "e7e5"]);
    // Playing Black after the engine opened: its first move stays.
    expect(takeBack(session({ player: "black", moves: ["e2e4", "e7e5", "g1f3"] }))).toEqual(["e2e4"]);
    expect(canTakeBack(session({ player: "black", moves: ["e2e4"] }))).toBe(false);
    expect(takeBack(session({ player: "black", moves: ["e2e4"] }))).toEqual(["e2e4"]);
    expect(canTakeBack(session())).toBe(false);
  });

  it("describes results from the board, a resignation or a claimed draw", () => {
    const mate = { result: "0-1", termination: "checkmate", winner: "black" as const };
    const board = (outcome: typeof mate | null) =>
      ({ outcome, turn: "white", fen: "", in_check: false, check_square: null, legal_moves: [], can_claim_threefold: false, can_claim_fifty_moves: false }) as never;
    expect(result(session(), board(null))).toBeNull();
    expect(result(session(), board(mate))).toEqual({ score: "0-1", text: "Black (Stockfish) wins by checkmate." });
    expect(result(session({ player: "black" }), board(mate))?.text).toBe("Black (the player) wins by checkmate.");
    expect(result(session(), board({ result: "1/2-1/2", termination: "insufficient_material", winner: null } as never))?.text).toBe(
      "Draw by insufficient material.",
    );
    expect(result(session({ ended: "resigned" }), board(null))).toEqual({
      score: "0-1",
      text: "The player resigned. Black (Stockfish) wins.",
    });
    expect(result(session({ ended: "resigned", player: "black" }), null)?.score).toBe("1-0");
    expect(result(session({ ended: "draw" }), null)?.score).toBe("1/2-1/2");
  });

  it("labels the exported PGN as a practice game with its result", () => {
    const chess = new Chess("8/8/8/4k3/8/8/8/R3K3 w Q - 0 1");
    chess.move("Ra4");
    const out = practicePgn(chess.pgn(), session({ player: "white", level: 2 }), "0-1", new Date(2026, 11, 20));
    expect(out).toContain('[Event "Chess MythLab practice"]');
    expect(out).toContain('[Date "2026.12.20"]');
    expect(out).toContain('[White "Player"]');
    expect(out).toContain('[Black "Stockfish (practice level 2)"]');
    expect(out).toContain('[Result "0-1"]');
    expect(out).toContain('[FEN "8/8/8/4k3/8/8/8/R3K3 w Q - 0 1"]');
    expect(out.trimEnd().endsWith("1. Ra4 0-1")).toBe(true);
    expect(practicePgn(new Chess().pgn(), session(), null)).not.toMatch(/^ /m);
    expect(practicePgn("not a pgn {", session(), null)).toBe("not a pgn {");
  });

  it("links the game to the analysis board", () => {
    expect(reviewLink(session())).toBe(`#/explorer?fen=${encodeURIComponent(STARTING_FEN)}`);
    expect(reviewLink(session({ moves: ["e2e4", "e7e5"] }))).toBe(
      `#/explorer?fen=${encodeURIComponent(STARTING_FEN)}&moves=e2e4,e7e5`,
    );
  });
});

describe("stored practice session", () => {
  afterEach(() => window.localStorage.clear());

  it("survives a reload", () => {
    const game = session({ moves: ["e2e4"], level: 5 });
    saveSession(game);
    expect(loadSession()).toEqual(game);
    clearSession();
    expect(loadSession()).toBeNull();
  });

  it("ignores stored data that is not a valid session", () => {
    expect(validSession(session())).toBe(true);
    for (const bad of [
      null,
      "game",
      { ...session(), version: 2 },
      { ...session(), moves: ["e2e4", "not-a-move"] },
      { ...session(), moves: Array.from({ length: 1201 }, () => "e2e4") },
      { ...session(), level: 7 },
      { ...session(), player: "both" },
      { ...session(), ended: "abandoned" },
      { ...session(), startFen: "x".repeat(121) },
    ]) {
      expect(validSession(bad)).toBe(false);
    }
    window.localStorage.setItem(SESSION_KEY, "{not json");
    expect(loadSession()).toBeNull();
    window.localStorage.setItem(SESSION_KEY, JSON.stringify({ ...session(), level: 0 }));
    expect(loadSession()).toBeNull();
  });
});

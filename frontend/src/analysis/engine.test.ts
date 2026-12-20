// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// The UCI parser and the engine client, against a scripted stand-in for the
// Stockfish worker. The real engine is exercised in the browser checks.

import { afterEach, describe, expect, it, vi } from "vitest";

import { ENGINE_DOWNLOAD_BYTES, EngineError, UciEngine, type WorkerLike, engineFiles, engineUrl } from "./engine";
import { PRESETS, deviceProfile, estimateSeconds, formatDuration } from "./presets";
import { type InfoLine, mergeInfo, negate, parseBestMove, parseInfo } from "./uci";

describe("UCI output", () => {
  it("reads scores, line numbers, bounds and principal variations", () => {
    expect(parseInfo("info depth 14 seldepth 19 multipv 2 score cp 256 nodes 48613 nps 376844 time 129 pv c4f7 e8e7 f7b3")).toEqual({
      depth: 14,
      multipv: 2,
      score: { kind: "cp", value: 256 },
      bound: null,
      nodes: 48613,
      timeMs: 129,
      pv: ["c4f7", "e8e7", "f7b3"],
    });
    expect(parseInfo("info depth 9 score mate -3 lowerbound pv e1e2")).toMatchObject({ multipv: 1, score: { kind: "mate", value: -3 }, bound: "lower" });
    expect(parseInfo("info depth 20 score cp 10 upperbound pv a7a8q")?.pv).toEqual(["a7a8q"]);
  });

  it("ignores lines without a score or a variation", () => {
    expect(parseInfo("info depth 3 currmove e2e4 currmovenumber 1")).toBeNull();
    expect(parseInfo("info string NNUE evaluation using nn-61e7af4bb97d.nnue")).toBeNull();
    expect(parseInfo("id name Stockfish 19 Lite WASM")).toBeNull();
  });

  it("reads the best move, including when there is none", () => {
    expect(parseBestMove("bestmove e2e4 ponder e7e5")).toEqual({ move: "e2e4" });
    expect(parseBestMove("bestmove e7e8q")).toEqual({ move: "e7e8q" });
    expect(parseBestMove("bestmove (none)")).toEqual({ move: null });
    expect(parseBestMove("info depth 1")).toBeNull();
  });

  it("keeps the deepest exact result for each line", () => {
    const lines = new Map<number, InfoLine>();
    const info = (depth: number, value: number, bound: InfoLine["bound"] = null) =>
      ({ depth, multipv: 1, score: { kind: "cp", value }, bound, nodes: null, timeMs: null, pv: ["e2e4"] }) as InfoLine;
    mergeInfo(lines, info(10, 30));
    mergeInfo(lines, info(11, 90, "lower"));
    expect(lines.get(1)?.score.value).toBe(30);
    mergeInfo(lines, info(11, 40));
    expect(lines.get(1)?.score.value).toBe(40);
    mergeInfo(lines, info(9, 5));
    expect(lines.get(1)?.depth).toBe(11);
    expect(negate({ kind: "mate", value: 2 })).toEqual({ kind: "mate", value: -2 });
  });
});

/** A stand-in for the Stockfish worker that answers UCI commands from a script. */
class FakeEngine implements WorkerLike {
  onmessage: ((event: { data: unknown }) => void) | null = null;
  onerror: ((event: { message?: string }) => void) | null = null;
  readonly received: string[] = [];
  terminated = false;
  /** How "go" is answered: lines to print, or "hang" to ignore it. */
  goReply: string[] | "hang" = ["info depth 12 multipv 1 score cp 35 pv e2e4 e7e5", "bestmove e2e4 ponder e7e5"];
  answerStop = true;
  silentStart = false;

  postMessage(command: string): void {
    this.received.push(command);
    const reply = (lines: string[]) => setTimeout(() => lines.forEach((data) => this.onmessage?.({ data })), 0);
    if (command === "uci" && !this.silentStart) reply(["id name Stockfish 19 Lite WASM", "uciok"]);
    if (command === "isready") reply(["readyok"]);
    if (command.startsWith("go")) {
      if (this.goReply !== "hang") reply(this.goReply);
    }
    if (command === "stop" && this.answerStop && this.goReply === "hang") reply(["bestmove e2e4"]);
  }

  terminate(): void {
    this.terminated = true;
  }
}

const START = { startFen: "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", moves: [] as string[] };
const LIMITS = { depth: 12, movetimeMs: 500, multipv: 1 };

function setup(configure: (fake: FakeEngine) => void = () => undefined) {
  const fakes: FakeEngine[] = [];
  const engine = new UciEngine(
    () => {
      const fake = new FakeEngine();
      configure(fake);
      fakes.push(fake);
      return fake;
    },
    { hashMb: 16, startTimeoutMs: 1000, graceMs: 200, stopTimeoutMs: 300 },
  );
  return { engine, fakes };
}

afterEach(() => {
  vi.useRealTimers();
});

describe("engine client", () => {
  it("serves the pinned engine files from /engine/", () => {
    expect(engineUrl("/")).toBe("/engine/stockfish-19-lite-single.js");
    expect(engineFiles()).toEqual(["stockfish-19-lite-single.js", "stockfish-19-lite-single.wasm", "COPYING.txt"]);
    expect(ENGINE_DOWNLOAD_BYTES).toBe(28_360 + 1_845_971);
  });

  it("completes the handshake and sets the hash size", async () => {
    const { engine, fakes } = setup();
    expect(await engine.start()).toBe("Stockfish 19 Lite WASM");
    expect(fakes[0]?.received).toEqual(["uci", "setoption name Hash value 16", "setoption name MultiPV value 1", "isready"]);
  });

  it("sets the skill level, clamped to the engine's 0 to 20 range", async () => {
    const { engine, fakes } = setup();
    await engine.setSkillLevel(6);
    await engine.setSkillLevel(-4);
    await engine.setSkillLevel(37.6);
    await engine.setSkillLevel(Number.NaN);
    const levels = (fakes[0]?.received ?? []).filter((c) => c.startsWith("setoption name Skill Level"));
    expect(levels).toEqual([
      "setoption name Skill Level value 6",
      "setoption name Skill Level value 0",
      "setoption name Skill Level value 20",
      "setoption name Skill Level value 20",
    ]);
  });

  it("waits for a level change before the next search", async () => {
    const { engine, fakes } = setup();
    await Promise.all([engine.setSkillLevel(3), engine.search(START, LIMITS)]);
    const sent = fakes[0]?.received ?? [];
    expect(sent.indexOf("setoption name Skill Level value 3")).toBeLessThan(sent.findIndex((c) => c.startsWith("go")));
  });

  it("searches a position given as a start and moves", async () => {
    const { engine, fakes } = setup();
    const result = await engine.search({ startFen: START.startFen, moves: ["e2e4", "e7e5"] }, { depth: 12, movetimeMs: 500, multipv: 2 });
    expect(result).toEqual({ bestMove: "e2e4", depth: 12, lines: [{ multipv: 1, depth: 12, score: { kind: "cp", value: 35 }, pv: ["e2e4", "e7e5"] }] });
    const sent = fakes[0]?.received ?? [];
    expect(sent).toContain("setoption name MultiPV value 2");
    expect(sent).toContain(`position fen ${START.startFen} moves e2e4 e7e5`);
    expect(sent).toContain("go depth 12 movetime 500");
  });

  it("runs one search at a time", async () => {
    const { engine, fakes } = setup();
    const results = await Promise.all([engine.search(START, LIMITS), engine.search(START, LIMITS), engine.search(START, LIMITS)]);
    expect(results.map((r) => r.bestMove)).toEqual(["e2e4", "e2e4", "e2e4"]);
    const sent = fakes[0]?.received ?? [];
    const order = sent.filter((c) => c.startsWith("go") || c.startsWith("position"));
    expect(order.map((c) => c.split(" ")[0])).toEqual(["position", "go", "position", "go", "position", "go"]);
  });

  it("cancels a search with stop and reports it as an abort", async () => {
    const { engine, fakes } = setup((fake) => (fake.goReply = "hang"));
    const controller = new AbortController();
    const search = engine.search(START, LIMITS, controller.signal);
    await vi.waitFor(() => expect(fakes[0]?.received).toContain("go depth 12 movetime 500"));
    controller.abort();
    await expect(search).rejects.toMatchObject({ name: "AbortError" });
    expect(fakes[0]?.received).toContain("stop");
    expect(fakes[0]?.terminated).toBe(false);
  });

  it("terminates the worker when it does not answer stop, and starts a new one later", async () => {
    const { engine, fakes } = setup((fake) => {
      fake.goReply = "hang";
      fake.answerStop = false;
    });
    const controller = new AbortController();
    const search = engine.search(START, LIMITS, controller.signal);
    await vi.waitFor(() => expect(fakes[0]?.received).toContain("go depth 12 movetime 500"));
    controller.abort();
    await expect(search).rejects.toMatchObject({ name: "AbortError" });
    expect(fakes[0]?.terminated).toBe(true);
    expect(engine.running).toBe(false);
    await engine.start();
    expect(fakes).toHaveLength(2);
  });

  it("stops a search that runs past its time limit", async () => {
    const { engine, fakes } = setup((fake) => {
      fake.goReply = "hang";
      fake.answerStop = false;
    });
    await expect(engine.search(START, { ...LIMITS, movetimeMs: 50 })).rejects.toMatchObject({ code: "no_response" });
    expect(fakes[0]?.received).toContain("stop");
    expect(fakes[0]?.terminated).toBe(true);
  });

  it("reports an engine that never starts", async () => {
    const { engine } = setup((fake) => (fake.silentStart = true));
    await expect(engine.start()).rejects.toBeInstanceOf(EngineError);
    await expect(engine.start()).rejects.toMatchObject({ code: "start_timeout" });
  });

  it("reports a worker that cannot be created", async () => {
    const engine = new UciEngine(() => {
      throw new Error("blocked");
    }, { hashMb: 16 });
    await expect(engine.start()).rejects.toMatchObject({ code: "unavailable" });
  });

  it("reports a crash during a search", async () => {
    const { engine, fakes } = setup((fake) => (fake.goReply = "hang"));
    const search = engine.search(START, LIMITS);
    await vi.waitFor(() => expect(fakes[0]?.received).toContain("go depth 12 movetime 500"));
    fakes[0]?.onerror?.({ message: "out of memory" });
    await expect(search).rejects.toMatchObject({ code: "crashed", message: expect.stringContaining("out of memory") });
  });

  it("releases the worker when disposed", async () => {
    const { engine, fakes } = setup();
    await engine.start();
    engine.dispose();
    expect(fakes[0]?.received).toContain("quit");
    expect(fakes[0]?.terminated).toBe(true);
  });
});

describe("presets", () => {
  it("defaults phones and low-memory devices to the quick preset with a small hash", () => {
    expect(deviceProfile({ deviceMemory: 8, hardwareConcurrency: 8 }, false)).toEqual({ constrained: false, hashMb: 64, defaultPreset: "standard" });
    expect(deviceProfile({ deviceMemory: 2 }, false)).toMatchObject({ constrained: true, hashMb: 16, defaultPreset: "quick" });
    expect(deviceProfile({ connection: { saveData: true } }, false).constrained).toBe(true);
    expect(deviceProfile({}, true).defaultPreset).toBe("quick");
  });

  it("estimates the longest a review can take", () => {
    expect(estimateSeconds(81, PRESETS.standard)).toBe(81);
    expect(formatDuration(45)).toBe("45 s");
    expect(formatDuration(243)).toBe("4 min");
    expect(formatDuration(3_900)).toBe("1 h 5 min");
  });
});

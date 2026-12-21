// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Learning progress: the Glicko-2 rating against the paper's worked example,
// the browser record and its validation, export, import and merge, the derived
// figures, and what the pages record.

import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { routeFromHash } from "../App";
import { ProgressPage } from "../pages/ProgressPage";
import { PuzzleTrainer } from "../puzzles/PuzzleTrainer";
import { ActivityCalendar } from "./ActivityCalendar";
import { INITIAL, update } from "./glicko";
import { activity, byMotif, day, practiceByLevel, puzzleRating, ratingChange, streaks, weakest } from "./stats";
import {
  LIMITS,
  type Progress,
  ProgressError,
  type PuzzleAttempt,
  SET_ASIDE_KEY,
  STORAGE_KEY,
  applyImport,
  emptyProgress,
  exportProgress,
  gameKey,
  getProgress,
  lastSaveFailed,
  markPuzzleSolved,
  mergeProgress,
  parseProgress,
  readImport,
  recordPractice,
  recordPuzzleAttempt,
  recordReview,
  recordWasSetAside,
  reloadProgress,
  resetProgress,
} from "./store";

const NOW = Date.UTC(2026, 11, 20, 12);
const HOUR = 3_600_000;
const DAY = 24 * HOUR;
const START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
const side = (blunders = 0) => ({ inaccuracies: 1, mistakes: 2, blunders, acpl: 35 });
const attempt = (id: string, ok: boolean, changes: Partial<PuzzleAttempt> = {}): PuzzleAttempt => ({
  id,
  ok,
  at: NOW,
  rating: 1500,
  band: "b3",
  motif: "fork",
  ...changes,
});

beforeEach(() => {
  window.localStorage.clear();
  reloadProgress();
});
afterEach(() => {
  cleanup();
  vi.unstubAllEnvs();
  vi.restoreAllMocks();
});

describe("Glicko-2", () => {
  it("matches the worked example in Glickman's paper", () => {
    const after = update({ rating: 1500, rd: 200, volatility: 0.06 }, [
      { rating: 1400, rd: 30, score: 1 },
      { rating: 1550, rd: 100, score: 0 },
      { rating: 1700, rd: 300, score: 0 },
    ]);
    expect(Math.abs(after.rating - 1464.06)).toBeLessThan(0.02);
    expect(Math.abs(after.rd - 151.52)).toBeLessThan(0.02);
    expect(Math.abs(after.volatility - 0.05999)).toBeLessThan(0.00002);
  });

  it("stays finite over long one-sided runs", () => {
    let r = INITIAL;
    for (let i = 0; i < 500; i += 1) r = update(r, [{ rating: 2800, rd: 80, score: 1 }]);
    expect(Number.isFinite(r.rating) && Number.isFinite(r.rd) && Number.isFinite(r.volatility)).toBe(true);
  });
});

describe("derived figures", () => {
  it("rates only the first try at each puzzle", () => {
    const first = [attempt("aaaaa", false)];
    const retried = [...first, attempt("aaaaa", true, { at: NOW + HOUR })];
    expect(puzzleRating(retried).rating).toBe(puzzleRating(first).rating);
    expect(ratingChange(first, retried)).toBeNull();
    expect(ratingChange([], [attempt("aaaaa", true)])).toBeGreaterThan(0);
    expect(ratingChange([], first)).toBeLessThan(0);
    // A miss on a first Developing puzzle does not wreck a new rating.
    expect(ratingChange([], [attempt("aaaaa", false, { rating: 1100 })])).toBeGreaterThan(-200);
    expect(puzzleRating([])).toMatchObject({ rating: 1500, provisional: true, rated: 0 });
  });

  it("finds the weakest motifs once they have enough tries", () => {
    const list = Array.from({ length: 12 }, (_, i) =>
      attempt(`p${1000 + i}`, i % 2 === 0 || i > 5, { at: NOW + i, motif: i < 6 ? "pin" : "fork" }),
    );
    expect(byMotif(list).find((m) => m.key === "pin")).toMatchObject({ attempts: 6, solved: 3, rate: 0.5 });
    expect(weakest(list).map((w) => w.key)).toEqual(["pin", "fork"]);
    expect(weakest(list.slice(0, 4))).toEqual([]);
  });

  it("counts streaks by calendar day, without resetting before today's first activity", () => {
    const at = (daysAgo: number) => day(NOW - daysAgo * DAY);
    const days = (list: number[]) => new Map(list.map((d) => [at(d), 1]));
    expect(streaks(days([0, 1, 2]), NOW)).toEqual({ current: 3, best: 3 });
    expect(streaks(days([1, 2]), NOW)).toEqual({ current: 2, best: 2 });
    expect(streaks(days([2, 3, 4, 10]), NOW)).toEqual({ current: 0, best: 3 });
    expect(streaks(new Map(), NOW)).toEqual({ current: 0, best: 0 });
  });
});

describe("the activity calendar", () => {
  it("shows today from the first minute of the day, and no later day", () => {
    const morning = new Date(2026, 11, 22, 0, 5).getTime(); // a Tuesday
    const { container } = render(
      <ActivityCalendar days={new Map([[day(morning), { puzzles: 2, practice: 0, reviews: 1 }]])} now={morning} />,
    );
    const week = [...container.querySelectorAll(".activity__week")].at(-1) as Element;
    const classes = [...week.children].map((c) => c.className.split("--")[1]);
    expect(classes).toEqual(["0", "2", "future", "future", "future", "future", "future"]);
    expect(week.children[1]?.getAttribute("title")).toBe("22 Dec 2026: 2 puzzles, 1 review");
    expect(screen.getByRole("img").getAttribute("aria-label")).toContain("1 active day.");
  });
});

describe("the browser record", () => {
  it("keeps attempts, solved puzzles, practice and reviews across a reload", () => {
    recordPuzzleAttempt({ id: "00008", rating: 1866, band: "b4", motif: "hanging", ok: true });
    markPuzzleSolved("00008");
    markPuzzleSolved("00008");
    recordPractice({ level: 2, colour: "white", result: "win", reason: "checkmate", plies: 31 });
    recordReview({ title: "Ann vs Bob", startFen: START, moves: ["e2e4", "e7e5"], white: side(), black: side(1) });
    reloadProgress();
    const p = getProgress();
    expect(p.puzzles).toMatchObject({ solved: ["00008"], attempts: [{ id: "00008", ok: true }] });
    expect(p.reviews[0]).toMatchObject({ title: "Ann vs Bob", moves: "e2e4 e7e5" });
    expect(practiceByLevel(p)).toEqual([{ level: 2, win: 1, draw: 0, loss: 0 }]);
    expect([...activity(p).values()]).toEqual([{ puzzles: 1, practice: 1, reviews: 1 }]);
  });

  it("replaces a game's entry when it is reviewed again", () => {
    recordReview({ title: null, startFen: START, moves: ["e2e4"], white: side(), black: side() });
    recordReview({ title: null, startFen: START, moves: ["e2e4"], white: side(3), black: side() });
    expect(getProgress().reviews).toHaveLength(1);
    expect(getProgress().reviews[0]?.white.blunders).toBe(3);
    expect(gameKey(START, ["e2e4"])).not.toBe(gameKey(START, ["d2d4"]));
  });

  it("carries over the puzzles solved before Milestone 7", () => {
    window.localStorage.setItem(
      "chess-mythlab-puzzles",
      JSON.stringify({ band: "b2", motif: null, solved: ["00008", "<bad>"] }),
    );
    expect(getProgress().puzzles.solved).toEqual(["00008"]);
  });

  it("copies an unreadable record aside before starting a new one", () => {
    window.localStorage.setItem(STORAGE_KEY, "{damaged");
    markPuzzleSolved("0000D");
    expect(window.localStorage.getItem(SET_ASIDE_KEY)).toBe("{damaged");
    expect(recordWasSetAside()).toBe(true);
    expect(getProgress().puzzles.solved).toEqual(["0000D"]);
  });

  it("never overwrites an unreadable record that could not be copied", () => {
    window.localStorage.setItem(STORAGE_KEY, "{damaged");
    const original = Storage.prototype.setItem;
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(function (this: Storage, key: string, value: string) {
      if (key === SET_ASIDE_KEY) throw new DOMException("full", "QuotaExceededError");
      original.call(this, key, value);
    });
    markPuzzleSolved("0000D");
    expect(window.localStorage.getItem(STORAGE_KEY)).toBe("{damaged");
    expect(lastSaveFailed()).toBe(true);
    expect(getProgress().puzzles.solved).toEqual(["0000D"]);
  });

  it("keeps working in memory when storage is full", () => {
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new DOMException("full", "QuotaExceededError");
    });
    markPuzzleSolved("00008");
    markPuzzleSolved("0000D");
    expect(lastSaveFailed()).toBe(true);
    expect(getProgress().puzzles.solved).toEqual(["00008", "0000D"]);
  });

  it("reset clears everything, including the old solved list", () => {
    window.localStorage.setItem(
      "chess-mythlab-puzzles",
      JSON.stringify({ band: "b2", motif: null, solved: ["00008"] }),
    );
    markPuzzleSolved("0000D");
    resetProgress();
    window.localStorage.removeItem(STORAGE_KEY);
    expect(getProgress().puzzles.solved).toEqual([]);
  });
});

describe("export and import", () => {
  const filled = (): Progress => ({
    ...emptyProgress(NOW),
    puzzles: { attempts: [attempt("00008", true)], solved: ["00008"] },
    practice: [{ at: NOW, level: 3, colour: "black", result: "draw", reason: "stalemate", plies: 80 }],
  });

  it("round-trips exactly", () => {
    applyImport(filled(), "replace");
    const text = exportProgress();
    const preview = readImport(text, NOW + HOUR);
    expect(preview).toMatchObject({ attempts: 1, solved: 1, practice: 1, reviews: 0, skipped: 0, from: NOW, to: NOW });
    resetProgress();
    applyImport(preview.progress, "replace");
    expect(getProgress().puzzles).toEqual(filled().puzzles);
    expect(getProgress().practice).toEqual(filled().practice);
  });

  it("refuses damaged, foreign and newer files with a reason", () => {
    const refused = (text: string) => {
      try {
        readImport(text, NOW);
      } catch (error) {
        expect(error).toBeInstanceOf(ProgressError);
        return (error as Error).message;
      }
      return "accepted";
    };
    expect(refused('{"format":"chess-myth')).toContain("not valid JSON");
    expect(refused("[]")).toContain("not a Chess MythLab progress file");
    expect(refused('{"format":"chess-mythlab-puzzles"}')).toContain("not a Chess MythLab progress file");
    expect(refused(JSON.stringify({ ...filled(), version: 2 }))).toContain("newer version");
    expect(refused(JSON.stringify({ ...filled(), version: undefined }))).toContain("no version");
    expect(refused(" ".repeat(4 * 1024 * 1024 + 1))).toContain("larger");
  });

  it("leaves out invalid entries and counts them", () => {
    const doc = filled() as unknown as Record<string, unknown>;
    doc.puzzles = {
      attempts: [attempt("00008", true), attempt("<img>", true), attempt("0000D", true, { rating: 99999 }), null],
      solved: ["00008", 7],
    };
    doc.practice = [{ at: NOW, level: 9, colour: "white", result: "win", reason: "x", plies: 1 }];
    doc.reviews = [{ at: NOW, key: "zz", title: "<script>", plies: 1, startFen: "x", moves: "rm -rf" }];
    const { progress, skipped } = parseProgress(doc, NOW);
    expect(progress.puzzles.attempts.map((a) => a.id)).toEqual(["00008"]);
    expect(progress.practice).toEqual([]);
    expect(progress.reviews).toEqual([]);
    expect(skipped).toBe(6);
  });

  it("merges without losing or doubling anything, in either order", () => {
    const a = {
      ...filled(),
      puzzles: { attempts: [attempt("00008", true), attempt("0000D", false)], solved: ["00008"] },
    };
    const b = {
      ...filled(),
      puzzles: { attempts: [attempt("00008", true), attempt("0000H", true)], solved: ["0000H"] },
    };
    const ab = mergeProgress(a, b);
    const ba = mergeProgress(b, a);
    expect(ab.puzzles.attempts).toHaveLength(3);
    expect(ab.practice).toHaveLength(1);
    expect([...ab.puzzles.solved].sort()).toEqual(["00008", "0000H"]);
    const ids = (p: Progress) => p.puzzles.attempts.map((x) => x.id).sort();
    expect(ids(ab)).toEqual(ids(ba));
    expect(mergeProgress(ab, b).puzzles.attempts).toHaveLength(3);
  });

  it("caps the lists so the record cannot grow without bound", () => {
    const many = Array.from({ length: LIMITS.practice + 50 }, (_, i) => ({ ...filled().practice[0], at: NOW + i }));
    expect(parseProgress({ ...filled(), practice: many }, NOW + DAY).progress.practice).toHaveLength(LIMITS.practice);
  });
});

describe("the Progress page", () => {
  const choose = (text: string, name = "backup.json") => {
    const file = new File([text], name, { type: "application/json" });
    Object.defineProperty(file, "text", { value: async () => text });
    fireEvent.change(document.querySelector('input[type="file"]') as HTMLInputElement, { target: { files: [file] } });
  };
  const other = () => JSON.stringify({ ...emptyProgress(NOW), puzzles: { attempts: [], solved: ["0000H"] } });

  it("has a route, says progress is local, and starts empty", () => {
    expect(routeFromHash("#/progress")).toBe("progress");
    render(<ProgressPage />);
    expect(screen.getByText(/does not sync between devices/)).toBeTruthy();
    expect(screen.getByText(/Nothing recorded yet/)).toBeTruthy();
  });

  it("shows a file's contents before importing, and merges by default", async () => {
    markPuzzleSolved("00008");
    render(<ProgressPage />);
    choose(other());
    const merge = await screen.findByRole("button", { name: "Merge progress" });
    expect(screen.getByRole("region", { name: "Import preview" }).textContent).toContain("1 solved puzzle,");
    expect(getProgress().puzzles.solved).toEqual(["00008"]); // nothing changed yet
    fireEvent.click(merge);
    expect(getProgress().puzzles.solved).toEqual(["00008", "0000H"]);
  });

  it("replaces only after an explicit confirmation", async () => {
    markPuzzleSolved("00008");
    render(<ProgressPage />);
    choose(other());
    fireEvent.click(await screen.findByLabelText(/^Replace this browser/));
    const replace = screen.getByRole("button", { name: "Replace progress" }) as HTMLButtonElement;
    expect(replace.disabled).toBe(true);
    fireEvent.click(screen.getByLabelText("Replace the progress in this browser"));
    fireEvent.click(replace);
    expect(getProgress().puzzles.solved).toEqual(["0000H"]);
  });

  it("reports a bad file and changes nothing", async () => {
    markPuzzleSolved("00008");
    render(<ProgressPage />);
    choose("{oops");
    expect((await screen.findByRole("alert")).textContent).toContain("Nothing was changed.");
    expect(getProgress().puzzles.solved).toEqual(["00008"]);
  });

  it("resets only after a confirmation", () => {
    markPuzzleSolved("00008");
    render(<ProgressPage />);
    fireEvent.click(screen.getByRole("button", { name: "Reset progress" }));
    const remove = screen.getByRole("button", { name: "Delete progress" }) as HTMLButtonElement;
    expect(remove.disabled).toBe(true);
    fireEvent.click(screen.getByLabelText("Delete all progress in this browser"));
    fireEvent.click(remove);
    expect(getProgress().puzzles.solved).toEqual([]);
  });
});

describe("what a puzzle records", () => {
  it("counts one result per showing, at the first wrong move or hint", async () => {
    vi.stubEnv("VITE_APP_MODE", "static");
    const onAttempt = vi.fn();
    render(
      <PuzzleTrainer
        puzzle={{
          id: "Tmate1",
          fen: "6k1/p4ppp/8/8/8/8/5PPP/2RR2K1 b - - 0 1",
          moves: ["a7a6", "c1c8"],
          rating: 900,
          themes: ["mate"],
          motif: "mate",
          popularity: 95,
          plays: 1200,
          game_url: "",
        }}
        onSolved={() => undefined}
        onAttempt={onAttempt}
        onNext={() => undefined}
        delayMs={0}
      />,
    );
    await screen.findByText("White to move: find the best move.");
    fireEvent.click(screen.getByRole("button", { name: "Hint" }));
    const click = (sq: string) => fireEvent.click(document.querySelector(`[data-square="${sq}"]`) as Element);
    click("c1");
    click("c8");
    await screen.findByText("Solved, with help.");
    await waitFor(() => expect(onAttempt).toHaveBeenCalledTimes(1));
    expect(onAttempt).toHaveBeenCalledWith(false);
  });
});

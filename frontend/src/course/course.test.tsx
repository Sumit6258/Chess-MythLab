// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// The Learn course: the lesson data is legal and complete, progress is read
// back safely, and lessons can be played on the shared board.

import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { Chess } from "chess.js";
import { afterEach, beforeEach, describe, expect, it } from "vitest";

import ChessCoursePage from "./ChessCoursePage";
import { COURSE } from "./lessons";
import { collectTargets } from "./logic";
import { PROGRESS_FORMAT, emptyProgress, parseProgress, recordLesson, starsFor } from "./progress";
import { MoveView, type StepParts } from "./steps";
import type { MoveStep } from "./types";

const STORAGE_KEY = "chess-mythlab.course.progress.v1";
const square = (name: string) => {
  const el = document.querySelector(`[data-square="${name}"]`);
  if (!el) throw new Error(`no square ${name}`);
  return el;
};
const move = (from: string, to: string) => {
  fireEvent.click(square(from));
  fireEvent.click(square(to));
};
const button = (name: string | RegExp) => screen.getByRole("button", { name }) as HTMLButtonElement;
/** The button in the lesson row with this title, or null when the lesson is locked. */
const rowButton = (title: string) => {
  const row = screen.getByText(title, { selector: ".questions__question" }).closest(".questions__row");
  return row?.querySelector("button") ?? null;
};
const steps = COURSE.flatMap((u) => u.lessons.flatMap((l) => l.steps.map((s, i) => ({ where: `${u.id}/${l.id}#${i + 1}`, s }))));

function fewestCollectMoves(piece: string, from: string, targets: string[]): number | null {
  const key = (sq: string, rest: string[]) => `${sq}|${[...rest].sort().join(",")}`;
  const queue: [string, string[], number][] = [[from, targets, 0]];
  const seen = new Set([key(from, targets)]);
  while (queue.length) {
    const [sq, rest, n] = queue.shift() as [string, string[], number];
    if (rest.length === 0) return n;
    for (const to of collectTargets(piece, sq, new Set(rest))) {
      const left = rest.filter((t) => t !== to);
      if (!seen.has(key(to, left))) {
        seen.add(key(to, left));
        queue.push([to, left, n + 1]);
      }
    }
  }
  return null;
}

beforeEach(() => window.localStorage.clear());
afterEach(cleanup);

describe("course data", () => {
  it("has unique lesson ids in every unit", () => {
    for (const unit of COURSE) {
      const ids = unit.lessons.map((l) => l.id);
      expect(new Set(ids).size).toBe(ids.length);
    }
  });

  it.each(steps.filter((x) => x.s.kind === "move"))("$where plays a legal line", ({ s }) => {
    const step = s as MoveStep;
    for (const line of [step.line, ...(step.altLines ?? [])]) {
      const game = new Chess(step.fen);
      for (const m of step.pre ?? []) game.move(m);
      for (const m of line) expect(game.move(m).san).toBe(m);
      if (step.goal === "mate") expect(game.isCheckmate()).toBe(true);
      expect(line.length % 2).toBe(1);
    }
  });

  it.each(steps.filter((x) => x.s.kind === "collect"))("$where states the fewest moves", ({ s }) => {
    if (s.kind !== "collect") return;
    expect(fewestCollectMoves(s.piece, s.from, s.targets)).toBe(s.par);
  });

  it.each(steps.filter((x) => x.s.kind === "choice"))("$where has exactly one right answer", ({ s }) => {
    if (s.kind !== "choice") return;
    expect(s.options.filter((o) => o.correct)).toHaveLength(1);
  });

  it.each(steps.filter((x) => x.s.kind === "play" || x.s.kind === "demo"))("$where starts from a legal position", ({ s }) => {
    if (s.kind !== "play" && s.kind !== "demo") return;
    const game = new Chess(s.fen);
    if (s.kind === "demo") for (const m of s.moves) game.move(m);
    expect(game.fen()).toBeTruthy();
  });
});

describe("course progress", () => {
  it("rejects data that is not a course progress file", () => {
    expect(parseProgress(null)).toBeNull();
    expect(parseProgress({ format: "something-else", version: 1 })).toBeNull();
    expect(parseProgress({ format: PROGRESS_FORMAT, version: 2 })).toBeNull();
  });

  it("keeps valid lessons and drops bad entries", () => {
    const p = parseProgress({
      format: PROGRESS_FORMAT,
      version: 1,
      lessons: { "pieces/board": { stars: 3, completedAt: "2026-12-25" }, bad: { stars: 7 } },
      unlockAll: true,
    });
    expect(p?.lessons).toEqual({ "pieces/board": { stars: 3, completedAt: "2026-12-25" } });
    expect(p?.unlockAll).toBe(true);
  });

  it("keeps the best stars for a lesson", () => {
    const once = recordLesson(emptyProgress(), "pieces/board", 3);
    expect(recordLesson(once, "pieces/board", 1).lessons["pieces/board"]?.stars).toBe(3);
    expect([starsFor(0), starsFor(2), starsFor(5)]).toEqual([3, 2, 1]);
  });
});

describe("Learn page", () => {
  it("unlocks lessons in order and saves a finished lesson", async () => {
    render(<ChessCoursePage />);
    expect(screen.getByRole("heading", { name: "Learn chess one move at a time." })).toBeTruthy();
    expect(rowButton("The rook")).toBeNull();

    fireEvent.click(button("Start the first lesson"));
    expect(screen.getByRole("heading", { name: "The board" })).toBeTruthy();
    for (const answer of [null, "e4", "d5", "g7", null, "d1", "e8"]) {
      if (answer) fireEvent.click(square(answer));
      await waitFor(() => expect(button(/^(Continue|Finish lesson)$/).disabled).toBe(false));
      fireEvent.click(button(/^(Continue|Finish lesson)$/));
    }
    expect(screen.getByText("No mistakes. Perfect.")).toBeTruthy();

    const saved = JSON.parse(window.localStorage.getItem(STORAGE_KEY) ?? "{}") as { lessons: Record<string, { stars: number }> };
    expect(saved.lessons["pieces/board"]?.stars).toBe(3);

    fireEvent.click(button("All lessons"));
    expect(rowButton("The rook")?.textContent).toBe("Continue");
  });

  it("explains a stalemate, takes the move back and accepts the mate", async () => {
    const step = COURSE.flatMap((u) => u.lessons).find((l) => l.id === "mate")?.steps[3] as MoveStep;
    let mistakes = 0;
    let done = false;
    const frame = ({ board, panel }: StepParts) => (
      <>
        {board}
        {panel}
      </>
    );
    render(<MoveView step={step} frame={frame} onMistake={() => (mistakes += 1)} onComplete={() => (done = true)} />);
    move("c7", "f7");
    expect(screen.getByText(/Stalemate!/)).toBeTruthy();
    expect(mistakes).toBe(1);
    // The wrong move is taken back after a short pause.
    await new Promise((resolve) => setTimeout(resolve, 1300));
    expect(square("c7").querySelector("[data-piece]")?.getAttribute("data-piece")).toBe("wQ");
    move("c7", "c8");
    expect(done).toBe(true);
    expect(screen.getByText(/Correct\./)).toBeTruthy();
  });

  it("puts the master units after the book units", () => {
    expect(COURSE.map((u) => u.id).slice(-5)).toEqual(["theory", "calculation", "positional", "theory-endings", "classics"]);
  });

  it("rejects a new queen and accepts the knight promotion in the Lasker Trap", async () => {
    const step = COURSE.flatMap((u) => u.lessons).find((l) => l.id === "albin-trap")?.steps[1] as MoveStep;
    let mistakes = 0;
    let done = false;
    const frame = ({ board, panel }: StepParts) => (
      <>
        {board}
        {panel}
      </>
    );
    render(<MoveView step={step} frame={frame} onMistake={() => (mistakes += 1)} onComplete={() => (done = true)} />);
    move("e3", "f2");
    // The page answers with Ke2 after a short pause.
    await new Promise((resolve) => setTimeout(resolve, 900));
    move("f2", "g1");
    fireEvent.click(button("Queen"));
    expect(screen.getByText(/does not give check/)).toBeTruthy();
    expect(mistakes).toBe(1);
    await new Promise((resolve) => setTimeout(resolve, 1300));
    move("f2", "g1");
    fireEvent.click(button("Knight"));
    expect(done).toBe(true);
    expect(mistakes).toBe(1);
  });
});

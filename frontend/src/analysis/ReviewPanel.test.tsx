// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// The game review interface, with a scripted engine worker that answers
// legal moves for whatever position it is given.

import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { Chess } from "chess.js";
import { afterEach, describe, expect, it, vi } from "vitest";

import { replay } from "../board/rules";
import { MoveList } from "../chessboard/MoveList";
import { getProgress } from "../learning/store";
import { MarkLegend } from "./MarkLegend";
import type { GameReview } from "./review";
import { ReviewPanel, clearReviewCache } from "./ReviewPanel";
import type { WorkerLike } from "./engine";

const START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";

/** Scores by number of moves played, from the side to move; the engine's lines are its first legal moves. */
class ScriptedWorker implements WorkerLike {
  onmessage: ((event: { data: unknown }) => void) | null = null;
  onerror: ((event: { message?: string }) => void) | null = null;
  terminated = false;
  hang = false;
  private game = new Chess();
  private plies = 0;

  constructor(
    private readonly scores: Record<number, number[]>,
    readonly log: string[],
  ) {}

  postMessage(command: string): void {
    this.log.push(command);
    const reply = (lines: string[]) => setTimeout(() => lines.forEach((data) => this.onmessage?.({ data })), 0);
    if (command === "uci") reply(["id name Stockfish 19 Lite WASM", "uciok"]);
    if (command === "isready") reply(["readyok"]);
    if (command.startsWith("position fen ")) {
      const [fenPart, movePart] = command.slice("position fen ".length).split(" moves ");
      this.game = new Chess(fenPart);
      const moves = movePart ? movePart.split(" ") : [];
      for (const m of moves) this.game.move({ from: m.slice(0, 2), to: m.slice(2, 4), promotion: m.slice(4) || undefined });
      this.plies = moves.length;
    }
    if (command.startsWith("go") && !this.hang) {
      const legal = this.game.moves({ verbose: true });
      const scores = this.scores[this.plies] ?? [0, -50];
      const lines = scores.slice(0, legal.length).map((score, i) => {
        const m = legal[i];
        return `info depth 10 multipv ${i + 1} score cp ${score} pv ${m?.from}${m?.to}${m?.promotion ?? ""}`;
      });
      reply([...lines, `bestmove ${legal[0]?.from}${legal[0]?.to}`]);
    }
    if (command === "stop" && this.hang) reply(["bestmove a2a3"]);
  }

  terminate(): void {
    this.terminated = true;
  }
}

async function renderPanel(uci: string[], scores: Record<number, number[]> = {}, configure: (w: ScriptedWorker) => void = () => undefined) {
  const game = await replay(START, uci);
  const log: string[] = [];
  const workers: ScriptedWorker[] = [];
  const onReview = vi.fn<(review: GameReview | null) => void>();
  const onSelect = vi.fn();
  const view = render(
    <ReviewPanel
      startFen={START}
      moves={game.moves}
      cursor={game.moves.length}
      onSelect={onSelect}
      onReview={onReview}
      workerFactory={() => {
        const worker = new ScriptedWorker(scores, log);
        configure(worker);
        workers.push(worker);
        return worker;
      }}
    />,
  );
  return { view, log, workers, onReview, onSelect, game };
}

afterEach(() => {
  cleanup();
  clearReviewCache();
  window.localStorage.clear();
});

describe("game review panel", () => {
  it("offers presets and says what the first review downloads, without starting the engine", async () => {
    const { workers } = await renderPanel(["e2e4", "e7e5"]);
    expect(screen.getByRole("radio", { name: /Quick/ })).toBeTruthy();
    expect(screen.getByRole("radio", { name: /Standard/ })).toBeTruthy();
    expect(screen.getByRole("radio", { name: /Deep/ })).toBeTruthy();
    expect(screen.getByText(/3 positions, up to/).textContent).toMatch(/downloads the engine \(1\.9 MB\)/);
    expect(workers).toHaveLength(0);
  });

  it("reviews the game in a worker and reports it to the board", async () => {
    const { log, onReview } = await renderPanel(["a2a3", "a7a6"], { 0: [20, -80], 1: [80, 60], 2: [-75, -90] });
    fireEvent.click(screen.getByRole("radio", { name: /Quick/ }));
    fireEvent.click(screen.getByRole("button", { name: "Review game" }));
    await screen.findByRole("button", { name: "Review again" });
    expect(log).toContain("ucinewgame");
    expect(log).toContain("go depth 10 movetime 300");
    expect(log).toContain(`position fen ${START} moves a2a3`);
    const review = onReview.mock.calls.at(-1)?.[0];
    expect(review?.complete).toBe(true);
    expect(review?.moves).toHaveLength(2);
    expect(screen.getByRole("slider", { name: /Evaluation graph/ })).toBeTruthy();
    expect(screen.getByRole("table")).toBeTruthy();
    // The finished review is in the learning progress, with the counts the panel shows.
    const [record] = getProgress().reviews;
    expect(record).toMatchObject({ plies: 2, moves: "a2a3 a7a6", startFen: START, title: null });
    expect(record?.white.blunders).toBe(review?.summary.white.blunders);
  });

  it("keeps single positions out of the review history", async () => {
    await renderPanel([]);
    fireEvent.click(screen.getByRole("button", { name: "Analyse position" }));
    await screen.findByText("Engine lines from this position");
    expect(getProgress().reviews).toEqual([]);
  });

  it("shows the judgement, the better options and a preview of an engine line", async () => {
    const { game } = await renderPanel(["g2g4", "e7e5"], { 0: [30, 0], 1: [300, 250], 2: [-280, -300] });
    fireEvent.click(screen.getByRole("button", { name: "Review game" }));
    await screen.findByRole("table");
    cleanup();
    // Show move 1 (g4), judged against the lines at the start.
    render(
      <ReviewPanel
        startFen={START}
        moves={game.moves}
        cursor={1}
        onSelect={() => undefined}
        onReview={() => undefined}
        workerFactory={() => new ScriptedWorker({ 0: [30, 0], 1: [300, 250], 2: [-280, -300] }, [])}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Review game" }));
    await screen.findByRole("button", { name: "Review again" });
    const detail = screen.getByText(/of the expected score lost/);
    expect(detail.textContent).toMatch(/Blunder/);
    // The played move, the engine's best move and the reason sit side by side.
    const played = screen.getByText("Played").closest(".review__compare-row");
    const best = screen.getByText("Best").closest(".review__compare-row");
    expect(played?.textContent).toMatch(/1\. g4/);
    expect(best?.textContent).toMatch(/1\. a3/);
    expect(screen.getByText(/Why:/).parentElement?.textContent).toMatch(/Black's best answer is .*The evaluation goes from \+0\.30 with a3 to −3\.00 after g4\./);
    fireEvent.click(screen.getByRole("button", { name: "Preview the position after a3" }));
    expect(screen.getByRole("button", { name: "Close preview" })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Close preview" }));
    expect(screen.getByText(/Tap or click any move in a line/)).toBeTruthy();
    expect(screen.getByText("Better options at this move")).toBeTruthy();
    const lines = screen.getAllByRole("list").find((l) => l.className.includes("review__lines"));
    if (!lines) throw new Error("no lines");
    fireEvent.click(within(lines).getAllByRole("button")[0] as HTMLElement);
    expect(screen.getByRole("button", { name: "Close preview" })).toBeTruthy();
  });

  it("cancels a running review and releases the engine", async () => {
    const { workers, log } = await renderPanel(["e2e4"], {}, (w) => (w.hang = true));
    fireEvent.click(screen.getByRole("button", { name: "Review game" }));
    await waitFor(() => expect(log.some((c) => c.startsWith("go"))).toBe(true));
    expect(screen.getByRole("status").textContent).toMatch(/Starting the engine|Analysed/);
    fireEvent.click(screen.getByRole("button", { name: "Cancel review" }));
    await screen.findByRole("button", { name: /^Review (game|again)$/ });
    expect(log).toContain("stop");
    expect(workers[0]?.terminated).toBe(false);
  });

  it("explains an engine that fails to start", async () => {
    const game = await replay(START, ["e2e4"]);
    render(
      <ReviewPanel
        startFen={START}
        moves={game.moves}
        cursor={1}
        onSelect={() => undefined}
        onReview={() => undefined}
        workerFactory={() => {
          throw new Error("Worker blocked");
        }}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Review game" }));
    expect((await screen.findByRole("alert")).textContent).toMatch(/could not be started: Worker blocked/);
  });

  it("analyses a single position when the game has no moves", async () => {
    await renderPanel([]);
    fireEvent.click(screen.getByRole("button", { name: "Analyse position" }));
    await screen.findByText("Engine lines from this position");
  });

  it("lets the graph move through the game with the keyboard", async () => {
    const { onSelect } = await renderPanel(["e2e4", "e7e5"]);
    fireEvent.click(screen.getByRole("button", { name: "Review game" }));
    const graph = await screen.findByRole("slider", { name: /Evaluation graph/ });
    fireEvent.keyDown(graph, { key: "ArrowLeft" });
    expect(onSelect).toHaveBeenCalledWith(1);
    fireEvent.keyDown(graph, { key: "Home" });
    expect(onSelect).toHaveBeenCalledWith(0);
  });
});

describe("move list marks", () => {
  it("shows review symbols and names them for screen readers", async () => {
    const game = await replay(START, ["e2e4", "e7e5"]);
    render(
      <MoveList
        moves={game.moves}
        startFen={START}
        cursor={0}
        onSelect={() => undefined}
        marks={{ 2: { symbol: "??", label: "blunder", kind: "blunder" } }}
      />,
    );
    const marked = screen.getByRole("button", { name: "e5, blunder" });
    expect(marked.textContent).toBe("e5??");
    expect(marked.getAttribute("title")).toBe("e5: blunder");
    expect(marked.querySelector(".mark-chip--blunder")).toBeTruthy();
    expect(screen.getByRole("button", { name: "e4" }).getAttribute("title")).toBeNull();
  });

  it("explains the marks in a legend", () => {
    render(<MarkLegend />);
    const legend = screen.getByRole("list", { name: "Review marks" });
    expect(legend.textContent).toBe("?!Inaccuracy?Mistake??BlunderSelect a move to see why.");
  });
});

describe("evaluation graph", () => {
  it("tells players how to read it", async () => {
    await renderPanel(["e2e4", "e7e5"]);
    fireEvent.click(screen.getByRole("button", { name: "Review game" }));
    await screen.findByRole("button", { name: "Review again" });
    expect(screen.getByText(/Hover over or tap the graph to see a move; click or tap to open its details below\./)).toBeTruthy();
  });
});

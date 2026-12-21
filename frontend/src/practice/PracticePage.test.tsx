// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// The practice page end to end in the browser rules (the public site's
// board), with a scripted stand-in for the Stockfish worker. The real engine
// is exercised in the browser checks.

import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { Chess } from "chess.js";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { movesFromHash, routeFromHash } from "../App";
import type { WorkerLike } from "../analysis/engine";
import { PracticePage } from "../pages/PracticePage";
import { getProgress } from "../learning/store";
import { SESSION_KEY } from "./session";

/** Answers UCI commands; "go" is answered with the first legal move, or "hang" ignores it. */
class ScriptedWorker implements WorkerLike {
  onmessage: ((event: { data: unknown }) => void) | null = null;
  onerror: ((event: { message?: string }) => void) | null = null;
  private game = new Chess();
  hang = false;

  constructor(readonly log: string[]) {}

  postMessage(command: string): void {
    this.log.push(command);
    const reply = (lines: string[]) => setTimeout(() => lines.forEach((data) => this.onmessage?.({ data })), 0);
    if (command === "uci") reply(["id name Stockfish 19 Lite WASM", "uciok"]);
    if (command === "isready") reply(["readyok"]);
    if (command.startsWith("position fen ")) {
      const [fen, moves] = command.slice("position fen ".length).split(" moves ");
      this.game = new Chess(fen);
      for (const m of moves ? moves.split(" ") : []) {
        this.game.move({ from: m.slice(0, 2), to: m.slice(2, 4), promotion: m.slice(4) || undefined });
      }
    }
    if (command.startsWith("go") && !this.hang) {
      const move = this.game.moves({ verbose: true })[0];
      const uci = move ? `${move.from}${move.to}${move.promotion ?? ""}` : "(none)";
      reply([`info depth 5 multipv 1 score cp 20 pv ${uci}`, `bestmove ${uci}`]);
    }
    if (command === "stop") reply(["bestmove (none)"]);
  }

  terminate(): void {
    this.log.push("(terminated)");
  }
}

const button = (name: string) => screen.getByRole("button", { name }) as HTMLButtonElement;
const playAs = (side: "White" | "Black") =>
  fireEvent.click(within(screen.getByRole("group", { name: "Play as" })).getByLabelText(side));

const stored = () => JSON.parse(window.localStorage.getItem(SESSION_KEY) ?? "null") as { moves: string[]; ended: string | null; level: number } | null;
const square = (name: string) => {
  const el = document.querySelector(`[data-square="${name}"]`);
  if (!el) throw new Error(`no square ${name}`);
  return el;
};

function renderPage(initialFen: string | null, log: string[] = [], hang = false) {
  const factory = () => {
    const worker = new ScriptedWorker(log);
    worker.hang = hang;
    return worker;
  };
  return render(<PracticePage initialFen={initialFen} workerFactory={factory} />);
}

beforeEach(() => vi.stubEnv("VITE_APP_MODE", "static"));
afterEach(() => {
  cleanup();
  vi.unstubAllEnvs();
  window.localStorage.clear();
  window.location.hash = "";
});

describe("practice route and links", () => {
  it("is a route of its own and reads moves from a review link", () => {
    expect(routeFromHash("#/practice")).toBe("practice");
    expect(routeFromHash("#/practice?fen=8/8/8/8/8/8/8/8%20w%20-%20-%200%201")).toBe("practice");
    expect(movesFromHash("#/explorer?fen=x&moves=e2e4,e7e5,e7e8q")).toEqual(["e2e4", "e7e5", "e7e8q"]);
    expect(movesFromHash("#/explorer?fen=x")).toEqual([]);
    expect(movesFromHash("#/explorer?moves=e2e4,DROP")).toEqual([]);
    expect(movesFromHash(`#/explorer?moves=${Array.from({ length: 1201 }, () => "e2e4").join(",")}`)).toEqual([]);
  });
});

describe("position editor", () => {
  it("opens a linked position and blocks practice from an unplayable one", async () => {
    renderPage("8/8/8/4k3/8/8/8/R3K3 w Q - 0 1");
    const start = screen.getByRole("button", { name: "Start practice" });
    expect((start as HTMLButtonElement).disabled).toBe(false);
    fireEvent.click(screen.getByRole("button", { name: "Eraser" }));
    fireEvent.click(square("e5"));
    expect((start as HTMLButtonElement).disabled).toBe(true);
    expect(screen.getByRole("list", { name: "Position problems" }).textContent).toContain("Black needs exactly one king");
    fireEvent.click(screen.getByRole("button", { name: "Black king" }));
    fireEvent.click(square("e8"));
    expect((start as HTMLButtonElement).disabled).toBe(false);
    expect((screen.getByLabelText("FEN") as HTMLInputElement).value).toBe("4k3/8/8/8/8/8/8/R3K3 w Q - 0 1");
  });

  it("loads a pasted FEN and reports a malformed one", () => {
    renderPage(null);
    const fen = screen.getByLabelText("FEN");
    fireEvent.change(fen, { target: { value: "8/8/8 w - - 0 1" } });
    fireEvent.click(screen.getByRole("button", { name: "Load FEN" }));
    expect(screen.getByRole("alert").textContent).toContain("8 ranks");
    fireEvent.change(fen, { target: { value: "4k3/8/8/8/8/8/8/4K2R w K - 0 1" } });
    fireEvent.click(screen.getByRole("button", { name: "Load FEN" }));
    expect(screen.queryByRole("alert")).toBeNull();
    expect((screen.getByLabelText("White short") as HTMLInputElement).checked).toBe(true);
    expect((screen.getByLabelText("White long") as HTMLInputElement).disabled).toBe(true);
  });
});

describe("practice game", () => {
  it("lets the engine open when it has the move, then saves the game", async () => {
    const log: string[] = [];
    renderPage("4k3/8/8/8/8/8/8/R3K3 b Q - 0 1", log);
    playAs("White");
    fireEvent.change(screen.getByLabelText("Engine strength"), { target: { value: "2" } });
    fireEvent.click(screen.getByRole("button", { name: "Start practice" }));
    await waitFor(() => expect(stored()?.moves.length).toBe(1));
    expect(log).toContain("setoption name Skill Level value 3");
    expect(log.some((c) => c.startsWith("go depth 3 movetime 150"))).toBe(true);
    await screen.findByText(/the player's turn/);
  });

  it("plays the player's move, takes it back, and continues after a reload", async () => {
    renderPage("4k3/8/8/8/8/8/8/R3K3 w Q - 0 1");
    fireEvent.click(screen.getByRole("button", { name: "Start practice" }));
    await screen.findByText(/the player's turn/);
    fireEvent.click(square("a1"));
    fireEvent.click(square("a7"));
    await waitFor(() => expect(stored()?.moves.length).toBe(2));
    expect(stored()?.moves[0]).toBe("a1a7");
    await screen.findByText(/the player's turn/);

    fireEvent.click(screen.getByRole("button", { name: "Take back" }));
    await waitFor(() => expect(stored()?.moves).toEqual([]));

    cleanup();
    renderPage(null);
    expect(await screen.findByRole("heading", { name: "Game" })).toBeTruthy();
    expect(button("Take back").disabled).toBe(true);
  });

  it("asks before resigning, then records the result", async () => {
    renderPage("4k3/8/8/8/8/8/8/R3K3 w Q - 0 1");
    fireEvent.click(screen.getByRole("button", { name: "Start practice" }));
    await screen.findByText(/the player's turn/);
    fireEvent.click(screen.getByRole("button", { name: "Resign" }));
    fireEvent.click(screen.getByRole("button", { name: "Keep playing" }));
    expect(stored()?.ended).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Resign" }));
    fireEvent.click(screen.getByRole("button", { name: "Confirm resignation" }));
    expect(await screen.findByText(/Game over, 0-1\. The player resigned/)).toBeTruthy();
    expect(stored()?.ended).toBe("resigned");
    // The finished game is in the learning progress once, also after a reload.
    await waitFor(() => expect(getProgress().practice).toHaveLength(1));
    expect(getProgress().practice[0]).toMatchObject({ result: "loss", reason: "resigned", colour: "white", level: 3 });
    cleanup();
    renderPage(null);
    await screen.findByText(/Game over, 0-1/);
    expect(getProgress().practice).toHaveLength(1);
    fireEvent.click(screen.getByRole("button", { name: "Restart" }));
    await screen.findByText(/the player's turn/);
    expect(stored()).toMatchObject({ moves: [], ended: null });
  });

  it("shows a hint as an arrow and links the game to the analysis board", async () => {
    const log: string[] = [];
    renderPage("4k3/8/8/8/8/8/8/R3K3 w Q - 0 1", log);
    fireEvent.click(screen.getByRole("button", { name: "Start practice" }));
    await screen.findByText(/the player's turn/);
    fireEvent.click(screen.getByRole("button", { name: "Hint" }));
    await waitFor(() => expect(log.some((c) => c.startsWith("go depth 14 movetime 1000"))).toBe(true));
    expect(log).toContain("setoption name Skill Level value 20");
    await waitFor(() => expect(button("Hint").disabled).toBe(false));
    expect(screen.getByRole("link", { name: "Review on the analysis board" }).getAttribute("href")).toBe(
      `#/explorer?fen=${encodeURIComponent("4k3/8/8/8/8/8/8/R3K3 w Q - 0 1")}`,
    );
  });

  it("stops a running search when the level changes, then searches at the new strength", async () => {
    const log: string[] = [];
    renderPage("4k3/8/8/8/8/8/8/R3K3 b Q - 0 1", log, true);
    playAs("White");
    fireEvent.click(button("Start practice"));
    await screen.findByText(/Stockfish is choosing a move/);
    await waitFor(() => expect(log.some((c) => c.startsWith("go depth 5 movetime 250"))).toBe(true));
    fireEvent.change(screen.getByLabelText("Engine strength"), { target: { value: "6" } });
    await waitFor(() => expect(log.some((c) => c.startsWith("go depth 16 movetime 1500"))).toBe(true));
    const firstGo = log.findIndex((c) => c.startsWith("go depth 5"));
    expect(log.indexOf("stop", firstGo)).toBeGreaterThan(firstGo);
    expect(log).toContain("setoption name Skill Level value 20");
    expect(stored()?.level).toBe(6);
  });

  it("shuts the engine down when the game is left", async () => {
    const log: string[] = [];
    renderPage("4k3/8/8/8/8/8/8/R3K3 b Q - 0 1", log, true);
    playAs("White");
    fireEvent.click(button("Start practice"));
    await waitFor(() => expect(log.some((c) => c.startsWith("go"))).toBe(true));
    await act(async () => {
      fireEvent.click(button("Set up a new position"));
    });
    expect(log).toContain("(terminated)");
    expect(button("Start practice")).toBeTruthy();
    expect(screen.getByText(/A practice game is in progress/)).toBeTruthy();
  });

  it("explains when the browser cannot run the engine", async () => {
    vi.stubGlobal("Worker", undefined);
    render(<PracticePage initialFen="4k3/8/8/8/8/8/8/R3K3 w Q - 0 1" />);
    fireEvent.click(screen.getByRole("button", { name: "Start practice" }));
    expect(await screen.findByText(/cannot run the engine/)).toBeTruthy();
    expect(button("Hint").disabled).toBe(true);
    vi.unstubAllGlobals();
  });
});

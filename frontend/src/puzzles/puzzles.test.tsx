// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Puzzles in the browser rules (the public site's board): reading packs,
// choosing the next puzzle, solving, and the page loading one band at a time.
// The fixtures are constructed test puzzles (IDs start with "T"), not Lichess data.

import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { puzzleLinkFromHash, routeFromHash } from "../App";
import { PuzzlesPage } from "../pages/PuzzlesPage";
import { type Puzzle, clearBandCache, parseBand, parseIndex, themeLabel } from "./data";
import band1 from "./fixtures/b1.json";
import indexFixture from "./fixtures/index.json";
import { PROGRESS_KEY, loadProgress, pickNext, saveProgress, withSolved } from "./progress";
import { PuzzleTrainer, hintFor, solverColour } from "./PuzzleTrainer";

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

// Back-rank mate with two rooks: c1c8 is the stored move, d1d8 mates as well.
const TWO_ROOKS: Puzzle = {
  id: "Tmate1",
  fen: "6k1/p4ppp/8/8/8/8/5PPP/2RR2K1 b - - 0 1",
  moves: ["a7a6", "c1c8"],
  rating: 900,
  themes: ["mate", "mateIn1", "backRankMate"],
  motif: "mate",
  popularity: 95,
  plays: 1200,
  game_url: "https://lichess.org/G0000001#20",
};
// Two solving moves from the starting position.
const LINE: Puzzle = {
  id: "Tline1",
  fen: "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
  moves: ["e2e4", "e7e5", "g1f3", "b8c6", "f1c4"],
  rating: 1100,
  themes: ["fork", "opening"],
  motif: "fork",
  popularity: 90,
  plays: 500,
  game_url: "",
};
LINE.moves = ["e2e4", "e7e5", "g1f3", "b8c6"];

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

beforeEach(() => {
  vi.stubEnv("VITE_APP_MODE", "static");
  clearBandCache();
});
afterEach(() => {
  cleanup();
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
  window.localStorage.clear();
});

describe("puzzle packs", () => {
  it("reads the index and a band, and refuses other files", () => {
    const index = parseIndex(indexFixture);
    expect(index?.total).toBe(60);
    expect(index?.bands.map((b) => b.file)).toEqual(["b1.json", "b2.json", "b3.json", "b4.json", "b5.json", "b6.json"]);
    expect(index?.source.licence).toBe("CC0-1.0");
    expect(parseIndex(null)).toBeNull();
    expect(() => parseIndex({ format: "something-else" })).toThrow(/not a puzzle pack/);
    expect(parseIndex({ ...indexFixture, bands: [{ id: "x", file: "../secret.json" }] })?.bands).toEqual([]);
    const puzzles = parseBand(band1);
    expect(puzzles).toHaveLength(10);
    expect(puzzles.every((p) => p.moves.length % 2 === 0 && /^T/.test(p.id))).toBe(true);
  });

  it("drops malformed puzzles instead of trusting them", () => {
    const good = band1.puzzles[0] as (typeof band1.puzzles)[number];
    const doc = {
      ...band1,
      puzzles: [
        good,
        { ...good, id: "../x" },
        { ...good, moves: "e2e4" },
        { ...good, moves: "e2e4 zz99" },
        { ...good, game_url: "javascript:alert(1)" },
      ],
    };
    const parsed = parseBand(doc);
    expect(parsed.map((p) => p.id)).toEqual([good.id, good.id]);
    expect(parsed[1]?.game_url).toBe("");
  });

  it("keeps game links in the form the Lichess database writes them", () => {
    const good = band1.puzzles[0] as (typeof band1.puzzles)[number];
    const links = [
      "https://lichess.org/game/787zsVup/black#48",
      "https://lichess.org/game/F8M8OS71#53",
      "https://lichess.org/787zsVup/black#48",
    ];
    const parsed = parseBand({ ...band1, puzzles: links.map((game_url) => ({ ...good, game_url })) });
    expect(parsed.map((p) => p.game_url)).toEqual(links);
  });

  it("names themes in plain words", () => {
    expect(themeLabel("discoveredAttack")).toBe("Discovered attack");
    expect(themeLabel("attraction")).toBe("Decoy");
    expect(themeLabel("someNewTheme")).toBe("Some new theme");
  });
});

describe("next puzzle and progress", () => {
  const items = [{ id: "Taaaa" }, { id: "Tbbbb" }, { id: "Tcccc" }];

  it("prefers unsolved puzzles and never repeats the current one when it can avoid it", () => {
    expect(pickNext(items, ["Taaaa", "Tbbbb"], null, () => 0)).toEqual({ puzzle: { id: "Tcccc" }, allSolved: false });
    expect(pickNext(items, ["Taaaa", "Tbbbb"], "Tcccc", () => 0)).toEqual({
      puzzle: { id: "Tcccc" },
      allSolved: false,
    });
    expect(pickNext(items, ["Taaaa", "Tbbbb", "Tcccc"], "Taaaa", () => 0)).toEqual({
      puzzle: { id: "Tbbbb" },
      allSolved: true,
    });
    expect(pickNext([], [], null)).toEqual({ puzzle: null, allSolved: false });
  });

  it("remembers the band, motif and solved puzzles, and ignores bad stored data", () => {
    saveProgress(withSolved({ band: "b3", motif: "fork", solved: [] }, "Taaaa"));
    expect(loadProgress()).toEqual({ band: "b3", motif: "fork", solved: ["Taaaa"] });
    window.localStorage.setItem(
      PROGRESS_KEY,
      JSON.stringify({ band: "../b", motif: 5, solved: ["ok123", "<script>"] }),
    );
    expect(loadProgress()).toEqual({ band: null, motif: null, solved: ["ok123"] });
    window.localStorage.setItem(PROGRESS_KEY, "{not json");
    expect(loadProgress().solved).toEqual([]);
  });

  it("reads puzzle links and has a route", () => {
    expect(routeFromHash("#/puzzles?band=b2")).toBe("puzzles");
    expect(puzzleLinkFromHash("#/puzzles?band=b2&id=Tabcd")).toEqual({ band: "b2", id: "Tabcd" });
    expect(puzzleLinkFromHash("#/puzzles?band=zz&id=<x>")).toEqual({ band: null, id: null });
  });
});

describe("solving", () => {
  it("knows the solving side and what a hint points at", () => {
    expect(solverColour(TWO_ROOKS.fen)).toBe("white");
    expect(solverColour(LINE.fen)).toBe("black");
    expect(hintFor("6k1/5ppp/p7/8/8/8/5PPP/2RR2K1 w - - 0 2", "c1c8")).toEqual({ piece: "rook", from: "c1", to: "c8" });
  });

  it("plays the opponent's move, accepts the solution line and reports a clean solve", async () => {
    const onSolved = vi.fn();
    render(<PuzzleTrainer puzzle={LINE} onSolved={onSolved} onNext={() => undefined} delayMs={0} />);
    await screen.findByText("Black to move: find the best move.");
    move("e7", "e5");
    await screen.findByText("Right. Keep going.");
    await screen.findByText("Black to move: find the best move.");
    move("b8", "c6");
    await screen.findByText("Solved.");
    expect(onSolved).toHaveBeenCalledWith("Tline1", true);
    expect(screen.getByRole("link", { name: "Analyse on the board" }).getAttribute("href")).toBe(
      `#/explorer?fen=${encodeURIComponent(LINE.fen)}&moves=e2e4,e7e5,g1f3,b8c6`,
    );
    expect(screen.getByRole("link", { name: "Practise from the puzzle position" }).getAttribute("href")).toContain(
      "#/practice?fen=",
    );
  });

  it("refuses a wrong move, then counts the solve as not clean", async () => {
    const onSolved = vi.fn();
    render(<PuzzleTrainer puzzle={TWO_ROOKS} onSolved={onSolved} onNext={() => undefined} delayMs={0} />);
    await screen.findByText("White to move: find the best move.");
    move("g1", "h1");
    expect(await screen.findByText("Not the move. Try again.")).toBeTruthy();
    expect(square("g1").querySelector("[data-piece]")?.getAttribute("data-piece")).toBe("wK");
    move("c1", "c8");
    await screen.findByText(/Solved, after 1 wrong try/);
    expect(onSolved).toHaveBeenCalledWith("Tmate1", false);
  });

  it("accepts any checkmate, as Lichess does", async () => {
    const onSolved = vi.fn();
    render(<PuzzleTrainer puzzle={TWO_ROOKS} onSolved={onSolved} onNext={() => undefined} delayMs={0} />);
    await screen.findByText("White to move: find the best move.");
    move("d1", "d8");
    await screen.findByText("Checkmate. Solved.");
    expect(onSolved).toHaveBeenCalledWith("Tmate1", true);
  });

  it("gives a hint in two steps, and showing the solution plays it out", async () => {
    const onSolved = vi.fn();
    render(<PuzzleTrainer puzzle={LINE} onSolved={onSolved} onNext={() => undefined} delayMs={0} />);
    await screen.findByText("Black to move: find the best move.");
    fireEvent.click(button("Hint"));
    expect(screen.getByText("Hint: move the pawn on e7.")).toBeTruthy();
    fireEvent.click(button("Show the move"));
    expect(screen.getByText(/to e5 \(the arrow on the board\)/)).toBeTruthy();
    fireEvent.click(button("Show solution"));
    await screen.findByText("The solution, move by move.");
    await waitFor(() => expect(square("c6").querySelector("[data-piece]")?.getAttribute("data-piece")).toBe("bN"));
    expect(onSolved).not.toHaveBeenCalled();
    fireEvent.click(button("Try again"));
    await screen.findByText("Black to move: find the best move.");
    move("e7", "e5");
    await screen.findByText("Right. Keep going.");
    await screen.findByText("Black to move: find the best move.");
    move("b8", "c6");
    await screen.findByText("Solved, with help.");
    expect(onSolved).toHaveBeenCalledWith("Tline1", false);
  });
});

describe("puzzles page", () => {
  function serve(handler?: (path: string) => Response | undefined) {
    const requested: string[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        requested.push(url);
        const custom = handler?.(url);
        if (custom) return custom;
        if (url.endsWith("/research/puzzles/index.json")) return json(indexFixture);
        const band = /\/research\/puzzles\/(b\d)\.json$/.exec(url)?.[1];
        if (band) return json({ ...band1, band, puzzles: band1.puzzles.map((p) => ({ ...p, id: `${p.id}${band}` })) });
        return new Response("not found", { status: 404 });
      }),
    );
    return requested;
  }

  it("says when nothing is published", async () => {
    serve((url) => (url.endsWith("index.json") ? new Response("<!doctype html>", { status: 200 }) : undefined));
    render(<PuzzlesPage delayMs={0} random={() => 0} />);
    expect(await screen.findByText("No puzzles have been published on this site yet.")).toBeTruthy();
  });

  it("explains how to build puzzles in the local lab", async () => {
    vi.stubEnv("VITE_APP_MODE", "local");
    serve((url) =>
      url.includes("/api/puzzles/index.json") ? json({ detail: { type: "no_puzzles" } }, 404) : undefined,
    );
    render(<PuzzlesPage delayMs={0} random={() => 0} />);
    expect(await screen.findByText("mythlab puzzles download")).toBeTruthy();
  });

  it("downloads only the chosen band, and remembers the choice", async () => {
    const requested = serve();
    render(<PuzzlesPage delayMs={0} random={() => 0} />);
    await screen.findByText(/to move: find the best move/);
    expect(requested.filter((u) => /\/b\d\.json$/.test(u))).toEqual(["/research/puzzles/b1.json"]);
    const bands = within(screen.getByRole("group", { name: "Difficulty" })).getAllByRole("button");
    expect(bands.map((b) => b.textContent)).toEqual([
      "Starterbelow 1000",
      "Developing1000 to 1299",
      "Club1300 to 1599",
      "Strong club1600 to 1899",
      "Expert1900 to 2199",
      "Master2200 and above",
    ]);
    fireEvent.click(bands[2] as HTMLElement);
    await waitFor(() => expect(requested).toContain("/research/puzzles/b3.json"));
    expect(requested.filter((u) => /\/b\d\.json$/.test(u))).toEqual([
      "/research/puzzles/b1.json",
      "/research/puzzles/b3.json",
    ]);
    expect(loadProgress().band).toBe("b3");
    expect(screen.getByText(/Lichess puzzle database/)).toBeTruthy();
  });

  it("filters by motif and moves on to another puzzle", async () => {
    serve();
    render(<PuzzlesPage delayMs={0} random={() => 0} />);
    await screen.findByText(/to move: find the best move/);
    const select = screen.getByLabelText("Motif") as HTMLSelectElement;
    const mateOption = [...select.options].find((o) => o.value === "mate");
    expect(mateOption?.textContent).toBe("Checkmates (1)");
    fireEvent.change(select, { target: { value: "mate" } });
    await screen.findByText(/to move: find the best move/);
    expect(screen.getByText(/Checkmate/, { selector: "dd" })).toBeTruthy();
    const first = screen.getByRole("link", { name: /^T/ }).textContent;
    fireEvent.change(select, { target: { value: "" } });
    await act(async () => {
      fireEvent.click(button("Skip"));
    });
    await screen.findByText(/to move: find the best move/);
    expect(screen.getByRole("link", { name: /^T/ }).textContent).not.toBe(first);
  });

  it("opens a linked puzzle", async () => {
    serve();
    const target = band1.puzzles[4]?.id ?? "";
    const linked = `${target}b1`;
    render(<PuzzlesPage initialBand="b1" initialId={linked} delayMs={0} random={() => 0} />);
    expect(await screen.findByRole("link", { name: linked })).toBeTruthy();
  });
});

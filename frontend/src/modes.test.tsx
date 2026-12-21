// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Local research lab versus public static site.
//
// The public site on Cloudflare Pages has no backend. These tests pin down the
// separation: the build mode is decided without guessing, a static build never
// sends an API request (it reads only the published /research/ files), the
// board works there with browser rules, published reports are read-only, and
// the local lab still talks to its API exactly as before.

import { readFileSync } from "node:fs";

import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { App, reportFromHash } from "./App";
import sample from "./evidence/fixtures/sample-analysis.json";
import { browserBoard, boardService, serverBoard } from "./board/service";
import { BuildModeError, DEFAULT_LOCAL_API, resolveBuildConfig } from "./build-mode";
import { EMPTY_CATALOGUE, loadCatalogue, loadReport, parseCatalogue } from "./research/catalogue";
import { ApiError, StaticModeError, api, apiUrl } from "./services/api";
import { apiBase, isStatic } from "./services/mode";

const CATALOGUE = {
  format: "chess-mythlab-research-catalogue",
  format_version: 1,
  generated_at: "2026-12-19T10:00:00Z",
  software: "Chess MythLab 0.4.0",
  datasets: [
    {
      id: "ds_a",
      name: "Lichess elite sample",
      origin_type: "real_games",
      source: "Example archive",
      source_url: "https://example.org/archive",
      licence: "CC0-1.0",
      source_date: "2026-01",
      processing: "One position per game after move 12.",
      notes: null,
      position_count: 12000,
      game_count: 12000,
      seed: 7,
      derived_from: null,
      input_sha256: "a".repeat(64),
      created_at: "2026-12-01T00:00:00Z",
      published_at: "2026-12-18T00:00:00Z",
      report: null,
    },
  ],
  experiments: [
    {
      id: "MYTH-0001.v1",
      hypothesis_id: "MYTH-0001",
      version: 1,
      title: "Bishop pair versus two knights",
      question: "Is the bishop pair better than two knights?",
      status: "awaiting_evaluation",
      unit_count: 40,
      datasets: ["ds_a"],
      locked_at: "2026-12-12T20:05:14Z",
      published_at: "2026-12-18T00:00:00Z",
      report: "experiments/MYTH-0001.v1.json",
    },
  ],
};

const REPORT = {
  format: "chess-mythlab-experiment-report",
  format_version: 1,
  id: "MYTH-0001.v1",
  hypothesis_id: "MYTH-0001",
  version: 1,
  title: "Bishop pair versus two knights",
  question: "Is the bishop pair better than two knights?",
  status: "awaiting_evaluation",
  published_at: "2026-12-18T00:00:00Z",
  locked_at: "2026-12-12T20:05:14Z",
  spec_sha256: "d".repeat(64),
  template: { id: "minor_piece_pair_substitution", version: 1 },
  design: "paired_counterfactual",
  claim: { statement: "Arm BB scores higher than arm NN for the side that owns the pieces" },
  arms: [
    { id: "BB", label: "Bishop pair (original position)" },
    { id: "NN", label: "Two knights" },
  ],
  metric: { primary: "expected_score" },
  decision: { interval: 0.95, rope: [-0.02, 0.02], min_units: 30 },
  sample: { n_units: 40, seed: 1 },
  population: { datasets: ["ds_a"], origin: ["game_derived"], filters: {}, constructed_position_checks: [] },
  evaluator: { engine: "Stockfish 18", profile: "lab" },
  lock_report: { units_requested: 40, units_drawn: 40, candidates_examined: 91, rejected: { side_not_to_move_in_check: 4 } },
  unit_count: 40,
  positions: [
    { pair_id: "u1", arm: "BB", fen: "r4rk1/pp3ppp/2n1b3/2p5/4P3/2B2B2/PP3PPP/3R1RK1 w - - 0 1", position_id: "pos_1", origin: "game_derived" },
    { pair_id: "u1", arm: "NN", fen: "r4rk1/pp3ppp/2n1b3/2p5/4P3/2N2N2/PP3PPP/3R1RK1 w - - 0 1", position_id: "pos_2", origin: "constructed" },
  ],
  results: null,
};

type Served = Record<string, { status: number; body: string }>;

/** A fetch that records every URL and answers only the files given. */
function serve(files: Served) {
  const calls: string[] = [];
  const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
    const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
    calls.push(url);
    const file = files[url];
    if (!file) return new Response("<!doctype html><title>Chess MythLab</title>", { status: 200 });
    return new Response(file.body, { status: file.status });
  });
  vi.stubGlobal("fetch", fetchMock);
  return calls;
}

const json = (value: unknown) => ({ status: 200, body: JSON.stringify(value) });

function openRoute(hash: string) {
  window.location.hash = hash;
  return render(<App />);
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
  window.location.hash = "";
});

describe("build mode", () => {
  it("defaults to the local lab in development and local builds, proxying to 127.0.0.1:8000", () => {
    expect(resolveBuildConfig("development", {}, {})).toMatchObject({ appMode: "local", proxyTarget: DEFAULT_LOCAL_API });
    expect(resolveBuildConfig("production", {}, {})).toMatchObject({ appMode: "local" });
  });

  it("uses the configured local API address", () => {
    expect(resolveBuildConfig("development", { VITE_APP_MODE: "local", VITE_API_BASE: "http://127.0.0.1:9000/" }, {}))
      .toMatchObject({ appMode: "local", proxyTarget: "http://127.0.0.1:9000" });
  });

  it("builds the static site from --mode static, VITE_APP_MODE=static or a Cloudflare Pages build", () => {
    expect(resolveBuildConfig("static", {}, {}).appMode).toBe("static");
    expect(resolveBuildConfig("production", { VITE_APP_MODE: "static" }, {}).appMode).toBe("static");
    expect(resolveBuildConfig("production", {}, { CF_PAGES: "1" })).toMatchObject({ appMode: "static", proxyTarget: null });
  });

  it("refuses ambiguous or leaking configurations instead of guessing", () => {
    expect(() => resolveBuildConfig("production", { VITE_APP_MODE: "public" }, {})).toThrow(BuildModeError);
    expect(() => resolveBuildConfig("static", { VITE_APP_MODE: "local" }, {})).toThrow(BuildModeError);
    expect(() => resolveBuildConfig("production", { VITE_APP_MODE: "local" }, { CF_PAGES: "1" })).toThrow(BuildModeError);
    expect(() => resolveBuildConfig("static", { VITE_API_BASE: "https://api.chess.sumitsuman.com" }, {})).toThrow(/no backend/);
    expect(() => resolveBuildConfig("production", { VITE_API_BASE: "/api" }, {})).toThrow(BuildModeError);
  });
});

describe("local research lab", () => {
  it("sends API requests to the dev proxy, or to VITE_API_BASE from a built bundle", () => {
    expect(isStatic()).toBe(false);
    expect(apiBase()).toBe("");
    expect(apiUrl("/api/session")).toBe("/api/session");
    vi.stubEnv("DEV", false);
    vi.stubEnv("VITE_API_BASE", "http://127.0.0.1:8000/");
    expect(apiUrl("/api/session")).toBe("http://127.0.0.1:8000/api/session");
  });

  it("asks the server for the session and checks moves with the server", async () => {
    const calls = serve({
      "/api/session": json({ mode: "local", signed_in: false, user: null, sign_in_available: false }),
      "/api/board/state": json({ start_fen: "x", moves: [], state: null }),
    });
    expect(boardService()).toBe(serverBoard);
    await api.boardState("8/8/8/8/8/8/8/K6k w - - 0 1", []);
    expect(calls).toContain("/api/board/state");
  });

  it("still shows the lab pages that need the backend", async () => {
    serve({ "/api/session": json({ mode: "local", signed_in: false, user: null, sign_in_available: false }) });
    openRoute("#/home");
    const nav = await screen.findByRole("navigation");
    expect(within(nav).getByRole("link", { name: /Engines/ })).toBeTruthy();
    expect(within(nav).getByRole("link", { name: /Lab status|System/ })).toBeTruthy();
  });
});

describe("public static site", () => {
  beforeEach(() => vi.stubEnv("VITE_APP_MODE", "static"));

  it("refuses API calls before any request is made", async () => {
    const calls = serve({});
    await expect(api.boardState("8/8/8/8/8/8/8/K6k w - - 0 1", [])).rejects.toBeInstanceOf(StaticModeError);
    await expect(api.session()).rejects.toBeInstanceOf(StaticModeError);
    expect(calls).toEqual([]);
    expect(boardService()).toBe(browserBoard);
  });

  it.each(["#/home", "#/explorer", "#/foundry", "#/experiments", "#/engines", "#/system", "#/account", "#/about", "#/privacy"])(
    "%s sends no backend request and shows no API error",
    async (hash) => {
      const calls = serve({ "/research/catalogue.json": json(EMPTY_CATALOGUE) });
      openRoute(hash);
      await screen.findAllByRole("heading", { level: 1 });
      await new Promise((resolve) => setTimeout(resolve, 20));
      expect(calls.filter((url) => !/^\/research\/[A-Za-z0-9./_-]+\.json$/.test(url))).toEqual([]);
      expect(document.body.textContent).not.toMatch(/returned a web page|API address|could not reach|not available on the public site/i);
    },
  );

  it("hides lab-only pages from navigation", async () => {
    serve({});
    openRoute("#/home");
    const nav = await screen.findByRole("navigation");
    expect(within(nav).queryByRole("link", { name: /Engines/ })).toBeNull();
    expect(within(nav).queryByRole("link", { name: /Lab status|System/ })).toBeNull();
  });

  it("loads and validates a FEN in the browser", async () => {
    serve({});
    openRoute("#/explorer");
    await screen.findByText("White to move");
    fireEvent.change(screen.getByLabelText("Position (FEN)"), { target: { value: "7k/5Q2/6K1/8/8/8/8/8 b - - 0 1" } });
    fireEvent.click(screen.getByRole("button", { name: "Load" }));
    await screen.findByText(/Game over: 1\/2-1\/2 \(stalemate\)/);

    fireEvent.change(screen.getByLabelText("Position (FEN)"), { target: { value: "8/8/8/8/8/8/8/K7 w - - 0 1" } });
    fireEvent.click(screen.getByRole("button", { name: "Load" }));
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("The FEN describes an impossible position.");
    expect(alert.textContent).toContain("at least one is missing");
  });

  it("imports a PGN, steps through it and exports it in the browser", async () => {
    const calls = serve({});
    openRoute("#/explorer");
    await screen.findByText("White to move");
    fireEvent.change(screen.getByLabelText("Game (PGN)"), {
      target: { value: '[White "A"]\n\n1. f3 e5 2. g4 (2. e4) Qh4# 0-1' },
    });
    fireEvent.click(screen.getByRole("button", { name: "Import game" }));
    await screen.findByText(/Imported 4 plies\. Variations were ignored/);
    await screen.findByText(/Game over: 0-1 \(checkmate\)/);
    fireEvent.click(screen.getByRole("button", { name: "First position" }));
    await screen.findByText("White to move");

    vi.stubGlobal("URL", Object.assign(URL, { createObjectURL: () => "blob:x", revokeObjectURL: () => undefined }));
    fireEvent.click(screen.getByRole("button", { name: "Export current game" }));
    await screen.findByText("PGN exported.");
    expect((screen.getByLabelText("Game (PGN)") as HTMLTextAreaElement).value).toContain("1. f3 e5 2. g4 Qh4# 0-1");
    expect(calls).toEqual([]);
  });

  it("reports browser rule errors in the API's error shape", async () => {
    await expect(browserBoard.boardState("8/8/8/8/8/8/8/K6k w - - 0 1", ["a1a3"])).rejects.toMatchObject({
      status: 422,
      detail: { type: "move_error", index: 0, move: "a1a3" },
    });
    await expect(browserBoard.importPgn("hello")).rejects.toBeInstanceOf(ApiError);
  });

  it("offers the browser game review and loads no engine until it is started", async () => {
    const calls = serve({});
    const workers: string[] = [];
    vi.stubGlobal(
      "Worker",
      class {
        constructor(url: string) {
          workers.push(url);
        }
      },
    );
    openRoute("#/explorer");
    await screen.findByText(/The game review above runs Stockfish in this browser/);
    expect(screen.getByRole("button", { name: "Analyse position" })).toBeTruthy();
    expect(screen.getByText(/first use downloads the engine/)).toBeTruthy();
    expect(workers).toEqual([]);
    expect(calls).toEqual([]);
  });
});

describe("published research catalogue", () => {
  beforeEach(() => vi.stubEnv("VITE_APP_MODE", "static"));

  it("ships an empty catalogue and headers that name no API origin", () => {
    const shipped = JSON.parse(readFileSync("public/research/catalogue.json", "utf-8")) as unknown;
    expect(parseCatalogue(shipped)).toEqual(EMPTY_CATALOGUE);
    const headers = readFileSync("public/_headers", "utf-8");
    // Only the site itself, Chess.com's Published-Data API and Lichess (one game's PGN, for game
    // links), never an API of this site.
    expect(headers).toMatch(/connect-src 'self' https:\/\/api\.chess\.com https:\/\/lichess\.org;/);
    expect(headers).not.toMatch(/sumitsuman\.com\/api|api\.chess\.sumitsuman|127\.0\.0\.1|localhost/);
  });

  it("treats a missing catalogue, or a host answering with its HTML page, as nothing published", async () => {
    serve({ "/research/catalogue.json": { status: 404, body: "" } });
    expect(await loadCatalogue()).toEqual(EMPTY_CATALOGUE);
    serve({});
    expect(await loadCatalogue()).toEqual(EMPTY_CATALOGUE);
  });

  it("rejects files in another format and report paths outside experiments/", async () => {
    expect(() => parseCatalogue({ format: "other" })).toThrow(/expected format/);
    expect(() => parseCatalogue({ ...CATALOGUE, format_version: 2 })).toThrow(/format version 2/);
    await expect(loadReport("../secrets.json")).rejects.toThrow(/Not a published report/);
    const parsed = parseCatalogue({ ...CATALOGUE, experiments: [{ ...CATALOGUE.experiments[0], report: "https://evil.example/x.json" }] });
    expect(parsed.experiments).toEqual([]);
  });

  it("shows an honest empty state when nothing is published", async () => {
    serve({ "/research/catalogue.json": json(EMPTY_CATALOGUE) });
    openRoute("#/foundry");
    await screen.findByText("No datasets published yet");
    cleanup();
    openRoute("#/experiments");
    await screen.findByText("No experiments published yet");
  });

  it("lists published datasets with source, licence and counts", async () => {
    serve({ "/research/catalogue.json": json(CATALOGUE) });
    openRoute("#/foundry");
    await screen.findByText("Lichess elite sample");
    expect(screen.getByText("CC0-1.0")).toBeTruthy();
    expect(screen.getAllByText("12,000").length).toBe(2);
    expect(screen.getByRole("link", { name: "Example archive" }).getAttribute("href")).toBe("https://example.org/archive");
  });

  it("shows a published experiment read-only, with no result before evaluation", async () => {
    serve({
      "/research/catalogue.json": json(CATALOGUE),
      "/research/experiments/MYTH-0001.v1.json": json(REPORT),
    });
    expect(reportFromHash("#/experiments?report=MYTH-0001.v1")).toBe("MYTH-0001.v1");
    openRoute("#/experiments?report=MYTH-0001.v1");
    await screen.findByRole("heading", { name: "Bishop pair versus two knights", level: 2 });
    const report = screen.getByRole("article");
    expect(within(report).getByText("Awaiting evaluation")).toBeTruthy();
    expect(screen.getByText(/nothing is shown before then/)).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "Result" })).toBeNull();
    expect(screen.getByText("Stockfish 18, profile lab")).toBeTruthy();
    for (const name of [/Lock/, /Create/, /Save/, /Delete/, /New experiment/, /Run/, /Evaluate/]) {
      expect(screen.queryByRole("button", { name })).toBeNull();
    }
    expect(document.body.textContent).not.toMatch(/supports the belief|contradicts|verdict/i);
  });

  it("shows the published evidence of an evaluated experiment", async () => {
    const evaluated = {
      ...REPORT,
      format_version: 2,
      status: "evaluated",
      results: sample.results,
      method: sample.method,
      analysis: { id: "ana_1", created_at: "2026-12-20T09:05:00+00:00", code_version: "0.4.0", run_id: "run_demo", sensitivity_run_id: null },
    };
    serve({
      "/research/catalogue.json": json({
        ...CATALOGUE,
        experiments: [{ ...CATALOGUE.experiments[0], status: "evaluated", classification: "supported", label: "Supported in tested conditions", further_investigation: false }],
      }),
      "/research/experiments/MYTH-0001.v1.json": json(evaluated),
    });
    openRoute("#/experiments?report=MYTH-0001.v1");
    await screen.findByRole("heading", { name: "Result" });
    const report = screen.getByRole("article");
    expect(within(report).getByText("Evaluated")).toBeTruthy();
    expect(within(report).getByText(/locked on .* before any of them was evaluated/)).toBeTruthy();
    expect(screen.getByRole("img", { name: /Intervals for each contrast/ })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Counterexamples" })).toBeTruthy();
    const list = screen.getByRole("heading", { name: "Published experiments" }).closest(".card") as HTMLElement;
    expect(within(list).getByText("Supported in tested conditions")).toBeTruthy();
    for (const name of [/Lock/, /Analyse/, /Run/, /Evaluate/, /Resume/]) {
      expect(screen.queryByRole("button", { name })).toBeNull();
    }
    expect(document.body.textContent).not.toMatch(/\b(proven|debunked)\b/i);
  });

  it("refuses report formats it does not know", async () => {
    serve({
      "/research/catalogue.json": json(CATALOGUE),
      "/research/experiments/MYTH-0001.v1.json": json({ ...REPORT, format_version: 3 }),
    });
    openRoute("#/experiments?report=MYTH-0001.v1");
    await waitFor(() => expect(screen.getByText("This report uses a format this site does not read.")).toBeTruthy());
  });

  it("says when a linked experiment is not published", async () => {
    serve({ "/research/catalogue.json": json(CATALOGUE) });
    openRoute("#/experiments?report=MYTH-9999.v1");
    await waitFor(() => expect(screen.getByText("This experiment is not published.")).toBeTruthy());
  });
});

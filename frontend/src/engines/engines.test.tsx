// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { EnginesPage } from "../pages/EnginesPage";
import type { AnalysisResult, Engine, EngineProfile } from "../types/api";
import { AnalysisPanel } from "./AnalysisPanel";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const FEN = "r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3";

const profile: EngineProfile = {
  id: "prof_1",
  engine_id: "eng_1",
  name: "default",
  threads: 1,
  hash_mb: 128,
  limit_type: "nodes",
  limit_value: 200_000,
  multipv: 1,
  extra_options: {},
  sent_options: { Threads: 1, Hash: 128 },
  reproducible: true,
  reproducibility_notes: [],
  created_at: "2026-12-12T10:00:00+00:00",
  used_at: null,
};

const engine: Engine = {
  id: "eng_1",
  display_name: "Stockfish 17",
  uci_id_name: "Stockfish 17",
  uci_id_author: "the Stockfish developers",
  binary_path: "/opt/homebrew/bin/stockfish",
  binary_sha256: "a".repeat(64),
  status: "active",
  registered_at: null,
  last_ok_at: null,
  last_error: null,
  profiles: [profile],
};

const analysis: AnalysisResult = {
  fen: FEN,
  turn: "white",
  engine: { id: "eng_1", display_name: "Stockfish 17", uci_id_name: "Stockfish 17", binary_sha256: "a".repeat(64) },
  profile,
  limit: { type: "nodes", value: 200_000, cap_seconds: 30 },
  multipv: 2,
  options_sent: { Threads: 1, Hash: 128 },
  lines: [
    {
      multipv: 1,
      score_cp: 35,
      score_mate: null,
      white_cp: 35,
      white_mate: null,
      wdl: [45, 954, 1],
      wdl_source: "engine",
      expected_score: 0.522,
      depth: 14,
      seldepth: 20,
      nodes: 200_100,
      nps: 600_000,
      time_ms: 330,
      best_move: "d2d4",
      pv_uci: ["d2d4", "e5d4"],
      pv_san: ["d4", "exd4"],
    },
    {
      multipv: 2,
      score_cp: 24,
      score_mate: null,
      white_cp: 24,
      white_mate: null,
      wdl: [25, 973, 2],
      wdl_source: "engine",
      expected_score: 0.512,
      depth: 13,
      seldepth: 18,
      nodes: 200_100,
      nps: 600_000,
      time_ms: 330,
      best_move: "f1b5",
      pv_uci: ["f1b5"],
      pv_san: ["Bb5"],
    },
  ],
  wall_ms: 545,
  stopped_by: "limit",
  reproducible: true,
  reproducibility_notes: [],
  notes: ["Settings differ from the stored profile, so this result does not belong to it."],
  engine_peak_rss_mb: 277,
  restarts: 0,
};

function respond(body: unknown, status = 200) {
  return Promise.resolve(new Response(JSON.stringify(body), { status }));
}

describe("AnalysisPanel", () => {
  it("points to the Engines page when no engine is registered", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() => respond([])),
    );
    render(<AnalysisPanel fen={FEN} turn="white" gameOver={false} />);
    expect((await screen.findByRole("link", { name: "Engines" })).getAttribute("href")).toBe("#/engines");
  });

  it("analyses on request, shows ranked lines and clears them when the position changes", async () => {
    const fetchMock = vi.fn((url: string, init?: RequestInit) =>
      url.endsWith("/analyse") ? respond({ ...analysis, _sent: init?.body }) : respond([engine]),
    );
    vi.stubGlobal("fetch", fetchMock);
    const { rerender } = render(<AnalysisPanel fen={FEN} turn="white" gameOver={false} />);
    fireEvent.change(await screen.findByLabelText("Lines"), { target: { value: "2" } });
    fireEvent.click(screen.getByRole("button", { name: "Analyse" }));
    expect(await screen.findByText("+0.35")).toBeTruthy();
    expect(screen.getByText("d4 exd4")).toBeTruthy();
    expect(screen.getByText("+0.24")).toBeTruthy();
    expect(screen.getByRole("meter").getAttribute("aria-valuenow")).toBe("52.2");
    expect(screen.getByText(/does not belong to it/)).toBeTruthy();
    const call = fetchMock.mock.calls.find((c) => String(c[0]).endsWith("/analyse"));
    expect(JSON.parse(String(call?.[1]?.body))).toEqual({ fen: FEN, profile_id: "prof_1", multipv: 2 });

    rerender(<AnalysisPanel fen={FEN.replace(" w ", " b ")} turn="black" gameOver={false} />);
    await waitFor(() => expect(screen.queryByText("+0.35")).toBeNull());
  });

  it("shows server errors and disables analysis when the game is over", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn((url: string) =>
        url.endsWith("/analyse")
          ? respond({ detail: { type: "engine_busy", message: "The engine is in use (worker job job_1)." } }, 409)
          : respond([engine]),
      ),
    );
    const { rerender } = render(<AnalysisPanel fen={FEN} turn="white" gameOver={false} />);
    fireEvent.click(await screen.findByRole("button", { name: "Analyse" }));
    expect((await screen.findByRole("alert")).textContent).toMatch(/in use/);
    rerender(<AnalysisPanel fen="7k/6Q1/6K1/8/8/8/8/8 b - - 0 1" turn="black" gameOver />);
    expect((screen.getByRole("button", { name: "Analyse" }) as HTMLButtonElement).disabled).toBe(true);
  });
});

describe("EnginesPage", () => {
  const detail: Engine = {
    ...engine,
    options: { Threads: { type: "spin", default: 1, min: 1, max: 1024, var: [] } },
    checks: [
      {
        id: "chk_1",
        engine_id: "eng_1",
        profile_id: "prof_1",
        kind: "determinism",
        job_id: "job_1",
        passed: true,
        summary: "Deterministic: same best move and score in all 8 positions.",
        result: { positions: [{ name: "Start position", same_move_and_score: true, identical: true }] },
        created_at: "2026-12-12T10:00:00+00:00",
      },
    ],
  };

  function stubApi(overrides: Record<string, (init?: RequestInit) => Promise<Response>> = {}) {
    const fetchMock = vi.fn((url: string, init?: RequestInit) => {
      for (const [suffix, handler] of Object.entries(overrides)) if (url.endsWith(suffix)) return handler(init);
      if (url.startsWith("/api/jobs")) return respond({ worker: { alive: true, pid: 1, current_job: null }, jobs: [] });
      if (url.endsWith("/candidates"))
        return respond([
          { path: "/usr/games/stockfish", resolved: "/usr/games/stockfish", source: "PATH", executable: true },
        ]);
      if (url === "/api/engines/eng_1") return respond(detail);
      return respond([engine]);
    });
    vi.stubGlobal("fetch", fetchMock);
    return fetchMock;
  }

  it("lists engines with profiles and check results", async () => {
    stubApi();
    render(<EnginesPage />);
    expect(await screen.findByText("/opt/homebrew/bin/stockfish")).toBeTruthy();
    expect(screen.getByText("reproducible")).toBeTruthy();
    expect(screen.getByText("200k nodes · 1 thread · 128 MB hash")).toBeTruthy();
    expect(await screen.findByText(/Deterministic: same best move/)).toBeTruthy();
    expect(screen.getByText("1 reported by the engine")).toBeTruthy();
  });

  it("registers an engine from a detected candidate", async () => {
    const fetchMock = stubApi({
      "/api/engines": (init) => (init?.method === "POST" ? respond({ engine, created: true }, 201) : respond([engine])),
    });
    render(<EnginesPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Use" }));
    expect((screen.getByLabelText("Program path") as HTMLInputElement).value).toBe("/usr/games/stockfish");
    fireEvent.click(screen.getByRole("button", { name: "Register" }));
    await waitFor(() =>
      expect(fetchMock.mock.calls.some((c) => c[1]?.method === "POST" && String(c[0]) === "/api/engines")).toBe(true),
    );
  });

  it("validates a new profile before sending it and queues checks", async () => {
    const fetchMock = stubApi({
      "/profiles": () => respond(profile, 201),
      "/checks": () => respond({ job_id: "job_2" }, 202),
    });
    render(<EnginesPage />);
    fireEvent.click(await screen.findByRole("button", { name: "New profile…" }));
    fireEvent.click(screen.getByRole("button", { name: "Create profile" }));
    expect(screen.getByRole("alert").textContent).toMatch(/name/);
    fireEvent.change(screen.getByLabelText("Name"), { target: { value: "fast" } });
    fireEvent.change(screen.getByLabelText("Limit"), { target: { value: "time" } });
    expect(screen.getByText(/depends on machine load/)).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Milliseconds"), { target: { value: "300" } });
    fireEvent.click(screen.getByRole("button", { name: "Create profile" }));
    await waitFor(() => expect(fetchMock.mock.calls.some((c) => String(c[0]).endsWith("/profiles"))).toBe(true));
    const sent = fetchMock.mock.calls.find((c) => String(c[0]).endsWith("/profiles"));
    expect(JSON.parse(String(sent?.[1]?.body))).toMatchObject({ name: "fast", limit_type: "time", limit_value: 300 });

    fireEvent.click(screen.getByRole("button", { name: "Run benchmark" }));
    await waitFor(() => expect(fetchMock.mock.calls.some((c) => String(c[0]).endsWith("/checks"))).toBe(true));
    const check = fetchMock.mock.calls.find((c) => String(c[0]).endsWith("/checks"));
    expect(JSON.parse(String(check?.[1]?.body))).toEqual({ kind: "bench", profile_id: "prof_1" });
  });
});

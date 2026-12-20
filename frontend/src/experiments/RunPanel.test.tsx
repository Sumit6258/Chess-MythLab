// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import sample from "../evidence/fixtures/sample-analysis.json";
import type { Experiment, ExperimentRun, RunsOverview } from "../types/api";
import { RunPanel, duration } from "./RunPanel";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const EXPERIMENT = {
  id: "MYTH-0001.v1",
  status: "locked",
  unit_count: 240,
  spec_sha256: "d".repeat(64),
  spec: {
    arms: [
      { id: "BB", label: "Bishop pair", transform: null },
      { id: "BN", label: "Bishop and knight", transform: null },
      { id: "NN", label: "Two knights", transform: null },
    ],
  },
} as unknown as Experiment;

const READY: RunsOverview = {
  experiment_id: EXPERIMENT.id,
  runs: [],
  analysis: null,
  primary_readiness: {
    ready: true,
    reason: null,
    profile_id: "prof_1",
    profile: { limit_type: "nodes", limit_value: 200000, threads: 1 } as never,
    engine: { id: "eng_1", uci_id_name: "Stockfish 17" },
    estimate_seconds: 151,
  },
  budget_candidates: [],
};

const run = (over: Partial<ExperimentRun>): ExperimentRun => ({
  id: "run_1",
  experiment_id: EXPERIMENT.id,
  purpose: "primary",
  evaluator_kind: "engine",
  engine_profile_id: "prof_1",
  status: "in_progress",
  trials: 300,
  expected_trials: 720,
  job_id: "job_1",
  job_status: "running",
  engine: { uci_id_name: "Stockfish 17" },
  created_at: null,
  finished_at: null,
  ...over,
});

type Route = (url: string, init?: RequestInit) => unknown;

function stub(route: Route) {
  const calls: { url: string; method: string; body?: string }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn((url: string, init?: RequestInit) => {
      calls.push({ url, method: init?.method ?? "GET", body: init?.body as string | undefined });
      const body = route(url, init);
      if (body instanceof Response) return Promise.resolve(body);
      return Promise.resolve(new Response(JSON.stringify(body ?? {}), { status: 200 }));
    }),
  );
  return calls;
}

describe("duration", () => {
  it("reads as people say it", () => {
    expect(duration(40)).toBe("about 40 seconds");
    expect(duration(151)).toBe("about 3 minutes");
    expect(duration(4 * 3600)).toBe("about 4.0 hours");
    expect(duration(null)).toBeNull();
  });
});

describe("RunPanel", () => {
  it("explains the run and starts it", async () => {
    let started = false;
    const calls = stub((url, init) => {
      if (url.endsWith("/runs") && init?.method === "POST") {
        started = true;
        return { run: run({}), job_id: "job_1" };
      }
      if (url.endsWith("/runs")) return started ? { ...READY, runs: [run({})] } : READY;
      if (url.startsWith("/api/jobs/job_1")) {
        return { id: "job_1", status: "running", progress_done: 310, progress_total: 720, progress_note: "unit U00104, arm BN" };
      }
      return undefined;
    });
    render(<RunPanel experiment={EXPERIMENT} />);
    expect(await screen.findByText(/720/)).toBeTruthy();
    expect(screen.getByText(/Estimated time: about 3 minutes/)).toBeTruthy();
    expect(screen.getByText(/Stockfish 17, 200,000 nodes per search, 1 thread\./)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Start evaluation" }));
    await waitFor(() => expect(calls.some((c) => c.method === "POST" && c.url.endsWith("/runs"))).toBe(true));
    expect(JSON.parse(calls.find((c) => c.method === "POST")?.body ?? "{}")).toEqual({ purpose: "primary" });
    expect(await screen.findByText(/310 of 720/)).toBeTruthy();
    expect(screen.getByText(/unit U00104, arm BN/)).toBeTruthy();
    expect(screen.getByRole("progressbar").getAttribute("aria-valuenow")).toBe("43");
    expect(screen.getByRole("button", { name: "Cancel" })).toBeTruthy();
  });

  it("says why a run cannot start", async () => {
    stub((url) =>
      url.endsWith("/runs")
        ? { ...READY, primary_readiness: { ready: false, reason: "The profile has no passed determinism check on this server. Run the check first." } }
        : undefined,
    );
    render(<RunPanel experiment={EXPERIMENT} />);
    expect(await screen.findByText(/no passed determinism check/)).toBeTruthy();
    expect(screen.getByRole("link", { name: "Open the Engines page" }).getAttribute("href")).toBe("#/engines");
    expect(screen.queryByRole("button", { name: "Start evaluation" })).toBeNull();
  });

  it("offers to resume a stopped run", async () => {
    const calls = stub((url, init) => {
      if (url.endsWith("/runs") && init?.method === "POST") return { run: run({}), job_id: "job_1" };
      if (url.endsWith("/runs")) return { ...READY, runs: [run({ job_status: "interrupted", trials: 400 })] };
      if (url.startsWith("/api/jobs/job_1")) return { id: "job_1", status: "running", progress_done: 401 };
      return undefined;
    });
    render(<RunPanel experiment={EXPERIMENT} />);
    expect(await screen.findByText(/400 of 720/)).toBeTruthy();
    expect(screen.getByText(/resuming adds only the missing ones/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Resume" }));
    await waitFor(() => expect(calls.filter((c) => c.method === "POST")).toHaveLength(1));
  });

  it("analyses a complete run and shows the evidence", async () => {
    const complete = { ...READY, primary_readiness: null, runs: [run({ status: "complete", trials: 720, job_status: "completed" })] };
    let analysed = false;
    const calls = stub((url, init) => {
      if (url.endsWith("/analyses") && init?.method === "POST") {
        analysed = true;
        return { job_id: "job_2" };
      }
      if (url.endsWith("/runs")) {
        return analysed
          ? { ...complete, analysis: { id: "ana_1", classification: "supported", created_at: "x", run_id: "run_1", sensitivity_run_id: null } }
          : complete;
      }
      if (url.startsWith("/api/jobs/job_2")) return { id: "job_2", status: "completed", progress_done: 1, progress_total: 1 };
      if (url.endsWith("/analysis")) {
        return { id: "ana_1", experiment_id: EXPERIMENT.id, run_id: "run_1", sensitivity_run_id: null, classification: "supported", code_version: "0.4.0", created_at: "2026-12-20T09:05:00+00:00", ...sample };
      }
      return undefined;
    });
    render(<RunPanel experiment={EXPERIMENT} />);
    expect(await screen.findByText(/Evaluated all 720 positions with Stockfish 17/)).toBeTruthy();
    expect(screen.getByText(/Create one on the/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Analyse" }));
    expect(await screen.findByRole("heading", { name: "Result" })).toBeTruthy();
    expect(calls.some((c) => c.url.endsWith("/analysis"))).toBe(true);
    expect(await screen.findByRole("button", { name: "Analyse again" })).toBeTruthy();
  });

  it("offers the budget sensitivity run when a matching profile is ready", async () => {
    const calls = stub((url, init) => {
      if (url.endsWith("/runs") && init?.method === "POST") return { run: run({ purpose: "sensitivity_budget" }), job_id: "job_3" };
      if (url.endsWith("/runs")) {
        return {
          ...READY,
          primary_readiness: null,
          runs: [run({ status: "complete", trials: 720, job_status: "completed" })],
          budget_candidates: [{ profile_id: "prof_4x", name: "deep", limit_value: 800000, usable: true, reason: null }],
        };
      }
      return { id: "job_3", status: "running", progress_done: 0 };
    });
    render(<RunPanel experiment={EXPERIMENT} />);
    fireEvent.click(await screen.findByRole("button", { name: "Run with deep (800,000 nodes)" }));
    await waitFor(() => expect(calls.some((c) => c.method === "POST")).toBe(true));
    expect(JSON.parse(calls.find((c) => c.method === "POST")?.body ?? "{}")).toEqual({
      purpose: "sensitivity_budget",
      profile_id: "prof_4x",
    });
  });
});

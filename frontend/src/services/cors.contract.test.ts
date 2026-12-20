// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Every call the API client can make, checked against the cross-origin contract
// that the public API enforces (backend/app/cors_contract.json). The recorded
// list of calls is written to api-calls.json, which the backend test
// backend/tests/test_api_contract.py checks against the real routes, so a new
// call cannot ship without a matching route and CORS permission.

import { afterEach, describe, expect, it, vi } from "vitest";

import contract from "../../../backend/app/cors_contract.json";
import { api } from "./api";

afterEach(() => vi.unstubAllGlobals());

const ID = "ID1";

type Invocation = () => unknown;

// One entry per client method. A method missing here fails the first test.
const CALLS: Record<keyof typeof api, Invocation> = {
  boardState: () => api.boardState("fen", []),
  features: () => api.features("fen"),
  importPgn: () => api.importPgn("1. e4 *"),
  exportPgn: () => api.exportPgn("fen", []),
  diagnostics: () => api.diagnostics(),
  about: () => api.about(),
  datasets: () => api.datasets(),
  dataset: () => api.dataset(ID),
  datasetStats: () => api.datasetStats(ID),
  createDataset: () => api.createDataset("n", {}),
  removeDataset: () => api.removeDataset(ID, "n"),
  positions: () => api.positions(ID, {}, 0),
  exportUrl: () => api.exportUrl(ID, {}, "fen", 10),
  jobs: () => api.jobs(),
  cancelJob: () => api.cancelJob(ID),
  engines: () => api.engines(),
  engine: () => api.engine(ID),
  engineCandidates: () => api.engineCandidates(),
  registerEngine: () => api.registerEngine("/x"),
  retireEngine: () => api.retireEngine(ID),
  createProfile: () =>
    api.createProfile(ID, { name: "p", threads: 1, hash_mb: 16, limit_type: "nodes", limit_value: 1000, multipv: 1 }),
  queueEngineCheck: () => api.queueEngineCheck(ID, { kind: "bench" }),
  analyse: () => api.analyse(ID, { fen: "fen" }),
  engineLog: () => api.engineLog(ID),
  resumeJob: () => api.resumeJob(ID),
  session: () => api.session(),
  signInUrl: () => api.signInUrl("/#/explorer"),
  signOut: () => api.signOut(),
  account: () => api.account(),
  deleteAccount: () => api.deleteAccount("login"),
  cancelAccountDeletion: () => api.cancelAccountDeletion(),
  uploads: () => api.uploads(),
  uploadPgn: () => api.uploadPgn(new File(["1. e4 *"], "g.pgn")),
  removeUpload: () => api.removeUpload(ID),
  experimentRuns: () => api.experimentRuns(ID),
  startRun: () => api.startRun(ID, { purpose: "primary" }),
  analyseExperiment: () => api.analyseExperiment(ID),
  experimentAnalysis: () => api.experimentAnalysis(ID),
  chessComInfo: () => api.chessComInfo(),
  chessComArchives: () => api.chessComArchives("alpha"),
  startChessComImport: () =>
    api.startChessComImport({
      username: "alpha",
      first_month: "2026-01",
      last_month: "2026-03",
      time_classes: null,
      rated_only: false,
      max_games: 100,
      dataset: null,
    }),
  templates: () => api.templates(),
  vocabulary: () => api.vocabulary(),
  parseQuestion: () => api.parseQuestion("q"),
  evaluators: () => api.evaluators(),
  experiments: () => api.experiments(),
  experiment: () => api.experiment(ID),
  createExperiment: () =>
    api.createExperiment({
      template_id: "t",
      parameters: {},
      question: "q",
      datasets: [ID],
      origins: ["game_derived"],
      engine_profile_id: ID,
      n_units: 10,
      seed: 0,
      max_units_per_group: 2,
    }),
  updateExperiment: () => api.updateExperiment(ID, {} as never),
  experimentHistory: () => api.experimentHistory(ID),
  experimentCount: () => api.experimentCount(ID),
  experimentPreview: () => api.experimentPreview(ID),
  lockExperiment: () => api.lockExperiment(ID, ID),
  verifyExperiment: () => api.verifyExperiment(ID),
  newExperimentVersion: () => api.newExperimentVersion(ID),
  removeExperiment: () => api.removeExperiment(ID, ID),
  experimentPositions: () => api.experimentPositions(ID),
  experimentSpecUrl: () => api.experimentSpecUrl(ID),
  job: () => api.job(ID),
};

interface Recorded {
  method: string;
  path: string;
  kind: "fetch" | "navigation";
}

function normalise(url: string): string {
  const path = url.replace(/^https?:\/\/[^/]+/, "").split("?")[0] ?? "";
  return path.replaceAll(ID, "{id}");
}

async function recordAll(): Promise<{ calls: Recorded[]; inits: RequestInit[] }> {
  const calls: Recorded[] = [];
  const inits: RequestInit[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn((url: string, init: RequestInit) => {
      calls.push({ method: (init.method ?? "GET").toUpperCase(), path: normalise(url), kind: "fetch" });
      inits.push(init);
      return Promise.resolve(new Response("{}", { status: 200, headers: { "content-type": "application/json" } }));
    }),
  );
  for (const invoke of Object.values(CALLS)) {
    const result = invoke();
    if (typeof result === "string") calls.push({ method: "GET", path: normalise(result), kind: "navigation" });
    else await result;
  }
  return { calls, inits };
}

describe("cross-origin contract", () => {
  it("covers every client method", () => {
    expect(Object.keys(CALLS).sort()).toEqual(Object.keys(api).sort());
  });

  it("uses only allowed methods and headers, always with credentials", async () => {
    const { calls, inits } = await recordAll();
    const allowedHeaders = new Set(contract.request_headers.map((h) => h.toLowerCase()));
    for (const call of calls) expect(contract.methods).toContain(call.method);
    for (const init of inits) {
      expect(init.credentials).toBe("include");
      for (const name of Object.keys((init.headers ?? {}) as Record<string, string>)) {
        expect(allowedHeaders.has(name.toLowerCase()), `header ${name}`).toBe(true);
      }
    }
  });

  it("records the call list the backend verifies against its routes", async () => {
    const { calls } = await recordAll();
    const unique = [...new Map(calls.map((c) => [`${c.method} ${c.path}`, c])).values()].sort((a, b) =>
      `${a.path} ${a.method}`.localeCompare(`${b.path} ${b.method}`),
    );
    await expect(`${JSON.stringify(unique, null, 2)}\n`).toMatchFileSnapshot("./api-calls.json");
  });
});

// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Phase 4 in the browser: compiling questions, building drafts, previews, locking and the locked record.

import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { routeFromHash } from "../App";
import { AppShell } from "../components/AppShell";
import { ExperimentsPage } from "../pages/ExperimentsPage";
import { SessionContext, deriveSession } from "../services/session";
import type {
  Dataset,
  Evaluator,
  Experiment,
  ExperimentSpec,
  ExperimentTemplate,
  Job,
  ParseResult,
  PopulationCount,
  PreviewResult,
  SessionInfo,
} from "../types/api";
import {
  decisionInput,
  decisionProblems,
  describeChange,
  describeChanges,
  groupByUnit,
  initialParameters,
  lockBlocker,
  lockOutcome,
  parameterFromInput,
  withDecision,
} from "./logic";
import { NewExperimentForm } from "./NewExperimentForm";
import { QuestionPanel } from "./QuestionPanel";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const TEMPLATE: ExperimentTemplate = {
  id: "minor_piece_pair_substitution",
  version: 1,
  title: "Bishop pair versus two knights",
  principle: "The bishop pair is stronger than two knights, especially in open positions.",
  description: "Real positions where one side has the bishop pair.",
  owner: "The side with the bishop pair.",
  parameters: {
    compare: { label: "Arms", values: ["BB_vs_NN", "BB_vs_BN", "BN_vs_NN"], default: "BB_vs_NN" },
    direction: { label: "Direction", values: ["greater", "less", "two_sided"], default: "greater" },
    openness: { label: "Type", values: ["any", "open", "semi_open", "closed"], default: "open" },
    quiet: { label: "Quiet", values: [true, false], default: true },
    eval_window_cp: { label: "Window", values: ["none", 100, 150, 250], default: 150 },
  },
  arms: [
    { id: "BB", label: "Bishop pair", transform: null },
    { id: "BN", label: "Bishop and knight", transform: { type: "replace_piece" } },
    { id: "NN", label: "Two knights", transform: { type: "replace_piece" } },
  ],
  compare: null,
  claim_statement: "Arm {a} scores {direction_words} arm {b}",
  fixed_filters: {},
  constructed_position_checks: ["legal"],
  origins: ["game_derived", "imported_fen"],
};

const SPEC: ExperimentSpec = {
  spec_version: 1,
  hypothesis_id: "MYTH-0001",
  title: "Bishop pair versus two knights",
  question: "Is the bishop pair better than two knights?",
  template: TEMPLATE.id,
  template_version: 1,
  claim: { statement: "Arm BB scores more than arm NN", direction: "greater", compare: ["BB", "NN"] },
  design: "paired_counterfactual",
  arms: TEMPLATE.arms,
  population: {
    datasets: ["ds_1"],
    origin: ["game_derived"],
    filters: { owner_has_bishop_pair: true, openness_index: { min: 0.6 } },
    constructed_position_checks: ["legal"],
  },
  evaluator: { kind: "engine", engine_profile_id: "prof_1" },
  metric: { primary: "expected_score", secondary: ["score_cp"] },
  sample: { n_units: 300, seed: 1, max_units_per_group: 2 },
  decision: { interval: 0.95, rope: [-0.02, 0.02], min_units: 200, subgroups: ["phase_band"], multiple_comparisons: "holm" },
};

function experiment(status: "draft" | "locked", owner: Experiment["owner"] = "local"): Experiment {
  return {
    id: "MYTH-0001.v1",
    hypothesis_id: "MYTH-0001",
    version: 1,
    title: SPEC.title,
    template: TEMPLATE.id,
    template_version: 1,
    question: SPEC.question,
    status,
    owner,
    spec_sha256: status === "locked" ? "ab".repeat(32) : null,
    unit_count: status === "locked" ? 300 : 0,
    parent_version_id: null,
    created_at: "2026-12-13T00:00:00+00:00",
    updated_at: status === "locked" ? "2026-12-13T00:05:00+00:00" : "2026-12-13T00:00:00+00:00",
    locked_at: status === "locked" ? "2026-12-13T00:05:00+00:00" : null,
    lock_report:
      status === "locked"
        ? {
            counts: { eligible: 900 },
            rejected: { hanging_substituted_piece: 40 },
            candidates_examined: 340,
            units_requested: 300,
            units_drawn: 300,
            exhausted_population: false,
            evaluator: { engine: "Stockfish 18", profile: "lab" },
          }
        : null,
    spec: SPEC,
  };
}

const DATASET: Dataset = {
  id: "ds_1",
  name: "Club games",
  kind: "pgn",
  status: "available",
  available: true,
  unavailable_reason: null,
  row_count: 5000,
  size_bytes: 1,
  seed: 0,
  params: {},
  parent_dataset_id: null,
  job_id: null,
  created_at: "2026-12-12T00:00:00",
  updated_at: "2026-12-12T00:00:00",
};

const EVALUATORS: Evaluator[] = [
  { profile_id: "prof_1", name: "lab", engine: "Stockfish 18", limit: "200,000 nodes", usable: true, reason: null },
  {
    profile_id: "prof_2",
    name: "timed",
    engine: "Stockfish 18",
    limit: "100 time",
    usable: false,
    reason: "The profile is not reproducible: time limits vary",
  },
];

const COUNT: PopulationCount = {
  rows_scanned: 5000,
  after_stored_column_filters: 1200,
  eligible: 900,
  groups: 700,
  max_units_given_group_limit: 850,
  n_units_requested: 300,
  deferred_filters: [],
  note: "Counts are before evaluation-based filters and before constructed-position checks.",
};

const ORIGINAL = "6k1/pp3ppp/8/1B6/5B2/b7/PP1n1PPP/6K1 w - - 0 1";
const PREVIEW: PreviewResult = {
  units: [
    {
      pair_id: "U00001",
      position_id: "pos_1",
      dataset_id: "ds_1",
      group_id: "g1",
      origin: "game_derived",
      owner: "w",
      arms: {
        BB: { fen: ORIGINAL, position_id: "pos_1", changed: {} },
        BN: { fen: ORIGINAL.replace("5B2", "5N2"), position_id: "pos_2", changed: { f4: "B>N" } },
        NN: { fen: ORIGINAL.replace("5B2", "5N2").replace("1B6", "1N6"), position_id: "pos_3", changed: { f4: "B>N", b5: "B>N" } },
      },
      features: { phase: 0.4, openness_index: 0.7, is_quiet: true, material_signature: "KBBPPPPP-KBNPPPPP" },
    },
  ],
  rejected_so_far: { hanging_substituted_piece: 2 },
  candidates_examined: 3,
  counts: {},
  arms: ["BB", "BN", "NN"],
};

function json(body: unknown, status = 200) {
  return Promise.resolve(new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } }));
}

type Handler = (init: RequestInit) => unknown;

function stubApi(routes: Record<string, Handler | unknown>) {
  const calls: { method: string; path: string; body: unknown }[] = [];
  const fetchMock = vi.fn((url: string, init: RequestInit) => {
    const path = url.replace(/^https?:\/\/[^/]+/, "").split("?")[0] ?? "";
    const method = (init.method ?? "GET").toUpperCase();
    calls.push({ method, path, body: init.body ? JSON.parse(String(init.body)) : null });
    const key = `${method} ${path}`;
    const route = routes[key];
    if (route === undefined) return json({ detail: { message: `no stub for ${key}` } }, 404);
    return json(typeof route === "function" ? (route as Handler)(init) : route);
  });
  vi.stubGlobal("fetch", fetchMock);
  return calls;
}

const LOCAL: SessionInfo = {
  mode: "local",
  signed_in: false,
  user: null,
  sign_in_available: false,
  limits: null,
  privacy: null,
};

function withSession(info: SessionInfo, children: ReactNode) {
  return <SessionContext.Provider value={deriveSession(info, () => undefined)}>{children}</SessionContext.Provider>;
}

// ------------------------------------------------------------------ logic

describe("builder logic", () => {
  const parsed: ParseResult = {
    text: "q",
    template: TEMPLATE.id,
    parameters: { openness: "closed", direction: "less", phase: "endgame" },
    claim: null,
    concepts: [],
    unsupported: [],
    messages: [],
  };

  it("starts from template defaults and keeps parsed values the template accepts", () => {
    const values = initialParameters(TEMPLATE, parsed);
    expect(values).toEqual({
      compare: "BB_vs_NN",
      direction: "less",
      openness: "closed",
      quiet: true,
      eval_window_cp: 150,
    });
    expect(initialParameters(TEMPLATE, { ...parsed, template: "other" }).openness).toBe("open");
  });

  it("returns typed parameter values from select inputs", () => {
    expect(parameterFromInput(TEMPLATE, "quiet", "false")).toBe(false);
    expect(parameterFromInput(TEMPLATE, "eval_window_cp", "250")).toBe(250);
    expect(parameterFromInput(TEMPLATE, "eval_window_cp", "none")).toBe("none");
  });

  it("describes changed squares in words", () => {
    expect(describeChange("f4", "B>N")).toBe("bishop on f4 became a knight");
    expect(describeChange("e5", "N:a5>e5")).toBe("knight moved a5 to e5");
    expect(describeChanges({})).toBe("original position");
  });

  it("explains why a lock cannot be requested", () => {
    expect(lockBlocker(experiment("draft"), COUNT, true)).toBeNull();
    expect(lockBlocker(experiment("draft"), COUNT, false)).toContain("cannot evaluate");
    expect(lockBlocker(experiment("draft"), { ...COUNT, max_units_given_group_limit: 150 }, true)).toContain(
      "fewer than the 200",
    );
    expect(lockBlocker(experiment("locked"), COUNT, true)).toContain("already locked");
  });

  it("validates and applies decision settings with a symmetric ROPE", () => {
    const input = decisionInput(SPEC);
    expect(decisionProblems(input, null)).toEqual([]);
    expect(decisionProblems({ ...input, minUnits: 400 }, null)).toHaveLength(1);
    expect(decisionProblems({ ...input, ropeHalfWidth: 0 }, null)).toHaveLength(1);
    expect(decisionProblems(input, 100)[0]).toContain("At most 100");
    const next = withDecision(SPEC, { ...input, ropeHalfWidth: 0.03, nUnits: 500 });
    expect(next.decision.rope).toEqual([-0.03, 0.03]);
    expect(next.sample.n_units).toBe(500);
    expect(SPEC.decision.rope).toEqual([-0.02, 0.02]); // the original is not mutated
  });

  it("reads lock job outcomes", () => {
    const base = { status: "completed", result: { locked: true } } as unknown as Job;
    expect(lockOutcome(base)).toEqual({ done: true, locked: true, message: null });
    const short = { ...base, result: { locked: false, message: "only 12 valid units" } } as Job;
    expect(lockOutcome(short).message).toBe("only 12 valid units");
    expect(lockOutcome({ ...base, status: "running" } as Job).done).toBe(false);
    expect(lockOutcome({ ...base, status: "cancelled", status_reason: "Cancelled" } as Job).message).toBe("Cancelled");
  });

  it("groups stored rows back into units", () => {
    const rows = [
      { pair_id: "U1", arm: "BB" },
      { pair_id: "U1", arm: "NN" },
      { pair_id: "U2", arm: "BB" },
    ];
    expect(groupByUnit(rows).map(([id, arms]) => [id, Object.keys(arms)])).toEqual([
      ["U1", ["BB", "NN"]],
      ["U2", ["BB"]],
    ]);
  });
});

// ------------------------------------------------------------------ components

describe("question panel", () => {
  it("marks known and unknown phrases and offers the template", async () => {
    const result: ParseResult = {
      text: "Is the bishop pair better than a rook?",
      template: TEMPLATE.id,
      parameters: { direction: "greater" },
      claim: { direction: "greater", first_arm: "BB" },
      concepts: [
        { phrase: "bishop pair", start: 7, end: 18, concept: "bishop_pair", definition: "Both bishops", sets: {} },
      ],
      unsupported: [{ phrase: "rook", start: 33, end: 37, suggestions: [] }],
      messages: ["Some phrases are not in the vocabulary and were not used: 'rook'."],
    };
    const calls = stubApi({ "POST /api/compiler/parse": result });
    const onUse = vi.fn();
    render(<QuestionPanel onUse={onUse} />);
    fireEvent.change(screen.getByLabelText("Question"), { target: { value: result.text } });
    fireEvent.click(screen.getByRole("button", { name: "Read my question" }));
    await screen.findByText("bishop pair", { selector: "mark" });
    expect(screen.getByText("rook", { selector: "mark" }).className).toContain("concept--unknown");
    expect(screen.getByText(/is not in the vocabulary/)).toBeTruthy();
    expect(calls[0]?.body).toEqual({ text: result.text });
    fireEvent.click(screen.getByRole("button", { name: "Build this experiment" }));
    expect(onUse).toHaveBeenCalledWith(result);
  });
});

describe("new experiment form", () => {
  it("prefills parsed parameters and sends typed values", async () => {
    const calls = stubApi({ "POST /api/experiments": { experiment: experiment("draft") } });
    const onCreated = vi.fn();
    const parsed: ParseResult = {
      text: "Is the bishop pair better than two knights in closed positions?",
      template: TEMPLATE.id,
      parameters: { openness: "closed" },
      claim: null,
      concepts: [],
      unsupported: [],
      messages: [],
    };
    render(
      <NewExperimentForm
        templates={[TEMPLATE]}
        datasets={[DATASET]}
        evaluators={EVALUATORS}
        parsed={parsed}
        maxUnits={null}
        onCreated={onCreated}
        onCancel={() => undefined}
      />,
    );
    expect((screen.getByLabelText("Type") as HTMLSelectElement).value).toBe("closed");
    const create = screen.getByRole("button", { name: "Create draft" });
    expect((create as HTMLButtonElement).disabled).toBe(true); // no dataset yet
    expect(screen.getByText(/timed: The profile is not reproducible/)).toBeTruthy();
    fireEvent.click(screen.getByLabelText(/Club games/));
    fireEvent.change(screen.getByLabelText("Quiet"), { target: { value: "false" } });
    fireEvent.click(create);
    await waitFor(() => expect(onCreated).toHaveBeenCalled());
    const body = calls.find((c) => c.method === "POST")?.body as Record<string, unknown>;
    expect(body.datasets).toEqual(["ds_1"]);
    expect(body.engine_profile_id).toBe("prof_1");
    expect(body.question).toBe(parsed.text);
    expect((body.parameters as Record<string, unknown>).quiet).toBe(false);
    expect((body.parameters as Record<string, unknown>).eval_window_cp).toBe(150);
  });

  it("enforces the public unit limit before sending", () => {
    stubApi({});
    render(
      <NewExperimentForm
        templates={[TEMPLATE]}
        datasets={[DATASET]}
        evaluators={EVALUATORS}
        parsed={null}
        maxUnits={100}
        onCreated={() => undefined}
        onCancel={() => undefined}
      />,
    );
    fireEvent.click(screen.getByLabelText(/Club games/));
    fireEvent.change(screen.getByLabelText("Units"), { target: { value: "500" } });
    expect(screen.getByText(/At most 100 units/)).toBeTruthy();
    expect((screen.getByRole("button", { name: "Create draft" }) as HTMLButtonElement).disabled).toBe(true);
  });
});

describe("experiments page", () => {
  const common = {
    "GET /api/templates": [TEMPLATE],
    "GET /api/datasets": [DATASET],
    "GET /api/compiler/evaluators": EVALUATORS,
    "GET /api/experiments/MYTH-0001.v1/count": COUNT,
    "GET /api/experiments/MYTH-0001.v1/preview": PREVIEW,
    "GET /api/experiments/MYTH-0001.v1/history": [],
    "GET /api/experiments/MYTH-0001.v1/positions": { rows: [], next_after: null },
  };

  it("is reachable from the navigation", () => {
    expect(routeFromHash("#/experiments")).toBe("experiments");
    render(withSession(LOCAL, <AppShell route="experiments">x</AppShell>));
    expect(screen.getByRole("link", { name: "Experiments" }).getAttribute("aria-current")).toBe("page");
  });

  it("shows counts and arm boards for a draft, then locks it through a job", async () => {
    let locked = false;
    const calls = stubApi({
      ...common,
      "GET /api/experiments": () => [experiment(locked ? "locked" : "draft")],
      "GET /api/experiments/MYTH-0001.v1": () => experiment(locked ? "locked" : "draft"),
      "POST /api/experiments/MYTH-0001.v1/lock": () => {
        locked = true;
        return { job_id: "job_9" };
      },
      "GET /api/jobs/job_9": { status: "completed", result: { locked: true, unit_count: 300 } },
    });
    render(withSession(LOCAL, <ExperimentsPage />));
    fireEvent.click(await screen.findByRole("button", { name: /Bishop pair versus two knights/ }));
    expect(await screen.findByText("900")).toBeTruthy(); // eligible positions
    const figures = await screen.findAllByRole("figure");
    expect(figures.map((f) => within(f).getByText(/^(BB|BN|NN)$/).textContent)).toEqual(["BB", "BN", "NN"]);
    expect(screen.getByText("bishop on f4 became a knight; bishop on b5 became a knight")).toBeTruthy();
    expect(screen.getByText(/2 because a substituted piece would hang/)).toBeTruthy();

    const lock = screen.getByRole("button", { name: "Lock experiment" });
    expect((lock as HTMLButtonElement).disabled).toBe(true);
    fireEvent.change(screen.getByLabelText("Experiment ID", { selector: "#confirm-lock" }), {
      target: { value: "MYTH-0001.v1" },
    });
    fireEvent.click(lock);
    expect(await screen.findByText("Lock report")).toBeTruthy();
    expect(calls.find((c) => c.path.endsWith("/lock"))?.body).toEqual({ confirm_id: "MYTH-0001.v1" });
    expect(screen.getByText(/300 of 300 requested/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Lock experiment" })).toBeNull();
  });

  it("explains a lock that found too few units and keeps the draft", async () => {
    stubApi({
      ...common,
      "GET /api/experiments": [experiment("draft")],
      "GET /api/experiments/MYTH-0001.v1": experiment("draft"),
      "POST /api/experiments/MYTH-0001.v1/lock": { job_id: "job_1" },
      "GET /api/jobs/job_1": {
        status: "completed",
        result: { locked: false, message: "Cannot lock: only 12 valid units were found" },
      },
    });
    render(withSession(LOCAL, <ExperimentsPage />));
    fireEvent.click(await screen.findByRole("button", { name: /Bishop pair versus two knights/ }));
    fireEvent.change(await screen.findByLabelText("Experiment ID", { selector: "#confirm-lock" }), {
      target: { value: "MYTH-0001.v1" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Lock experiment" }));
    expect(await screen.findByText(/only 12 valid units/)).toBeTruthy();
    expect(screen.getByRole("button", { name: "Lock experiment" })).toBeTruthy();
  });

  it("saves decision settings through the spec", async () => {
    const calls = stubApi({
      ...common,
      "GET /api/experiments": [experiment("draft")],
      "GET /api/experiments/MYTH-0001.v1": experiment("draft"),
      "PUT /api/experiments/MYTH-0001.v1": (init: RequestInit) => ({
        ...experiment("draft"),
        updated_at: "2026-12-13T00:01:00+00:00",
        spec: (JSON.parse(String(init.body)) as { spec: ExperimentSpec }).spec,
      }),
    });
    render(withSession(LOCAL, <ExperimentsPage />));
    fireEvent.click(await screen.findByRole("button", { name: /Bishop pair versus two knights/ }));
    fireEvent.change(await screen.findByLabelText("ROPE half-width"), { target: { value: "0.03" } });
    fireEvent.click(screen.getByRole("button", { name: "Save settings" }));
    await waitFor(() => expect(calls.some((c) => c.method === "PUT")).toBe(true));
    const sent = calls.find((c) => c.method === "PUT")?.body as { spec: ExperimentSpec };
    expect(sent.spec.decision.rope).toEqual([-0.03, 0.03]);
    expect(await screen.findByText(/ROPE \[-0.03, 0.03\]/)).toBeTruthy();
  });

  it("offers anonymous public visitors a read-only view", async () => {
    const anonymous: SessionInfo = {
      mode: "public",
      signed_in: false,
      user: null,
      sign_in_available: true,
      limits: null,
      privacy: null,
    };
    stubApi({
      ...common,
      "GET /api/compiler/evaluators": [],
      "GET /api/experiments": [experiment("locked", "public")],
      "GET /api/experiments/MYTH-0001.v1": experiment("locked", "public"),
    });
    render(withSession(anonymous, <ExperimentsPage />));
    expect(await screen.findByText("curated")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "New" })).toBeNull();
    expect(screen.queryByLabelText("Question")).toBeNull();
    expect(screen.getByRole("link", { name: "Sign in with GitHub" })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /Bishop pair versus two knights/ }));
    expect(await screen.findByText("Lock report")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Create new version" })).toBeNull();
    expect(screen.getByText("Sign in to run a verification.")).toBeTruthy();
  });
});

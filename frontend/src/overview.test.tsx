// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// First impressions: the home page, the grouped navigation and the guided empty states.

import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { questionFromHash, routeFromHash } from "./App";
import { AppShell, NAV_GROUPS } from "./components/AppShell";
import { EXAMPLE_QUESTIONS } from "./experiments/examples";
import { comparedArms, originsFor, valueText } from "./experiments/logic";
import { NewExperimentForm } from "./experiments/NewExperimentForm";
import { datasetType, ownerLabel } from "./foundry/logic";
import { ExperimentsPage } from "./pages/ExperimentsPage";
import { FoundryPage } from "./pages/FoundryPage";
import { HomePage } from "./pages/HomePage";
import { SessionContext, deriveSession } from "./services/session";
import type { Dataset, Evaluator, ExperimentTemplate, SessionInfo } from "./types/api";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const LOCAL: SessionInfo = { mode: "local", signed_in: false, user: null, sign_in_available: false, limits: null, privacy: null };
const ANONYMOUS: SessionInfo = { ...LOCAL, mode: "public", sign_in_available: true };

function withSession(info: SessionInfo, children: ReactNode) {
  return <SessionContext.Provider value={deriveSession(info, () => undefined)}>{children}</SessionContext.Provider>;
}

function json(body: unknown) {
  return Promise.resolve(new Response(JSON.stringify(body), { status: 200, headers: { "content-type": "application/json" } }));
}

function stubFetch(routes: Record<string, unknown>) {
  const calls: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn((url: string, init: RequestInit = {}) => {
      const path = url.replace(/^https?:\/\/[^/]+/, "").split("?")[0] ?? "";
      const key = `${(init.method ?? "GET").toUpperCase()} ${path}`;
      calls.push(key);
      return key in routes ? json(routes[key]) : json({ detail: { message: `no stub for ${key}` } });
    }),
  );
  return calls;
}

const TEMPLATE: ExperimentTemplate = {
  id: "minor_piece_pair_substitution",
  version: 1,
  title: "Bishop pair versus two knights",
  principle: "The bishop pair is stronger than two knights.",
  description: "",
  owner: "The side with the bishop pair.",
  parameters: {
    compare: { label: "Arms to compare", values: ["BB_vs_NN", "BB_vs_BN", "BN_vs_NN"], default: "BB_vs_NN" },
    direction: { label: "Claimed direction", values: ["greater", "less", "two_sided"], default: "greater" },
    eval_window_cp: {
      label: "Balanced positions only (applied in Phase 5)",
      values: ["none", 150],
      default: 150,
    },
  },
  arms: [
    { id: "BB", label: "Bishop pair (original position)", transform: null },
    { id: "BN", label: "Bishop and knight", transform: {} },
    { id: "NN", label: "Two knights", transform: {} },
  ],
  compare: null,
  claim_statement: "",
  fixed_filters: {},
  constructed_position_checks: ["legal"],
  origins: ["game_derived", "imported_fen"],
};

function dataset(id: string, kind: Dataset["kind"], extra: Partial<Dataset> = {}): Dataset {
  return {
    id,
    name: `Set ${id}`,
    kind,
    status: "available",
    available: true,
    unavailable_reason: null,
    row_count: 100,
    size_bytes: 1,
    seed: 0,
    params: {},
    parent_dataset_id: null,
    job_id: null,
    created_at: "2026-12-19T00:00:00",
    updated_at: "2026-12-19T00:00:00",
    ...extra,
  };
}

const EVALUATORS: Evaluator[] = [
  { profile_id: "prof_1", name: "lab", engine: "Stockfish", limit: "200,000 nodes", usable: true, reason: null },
];

describe("home page", () => {
  it("is where the app opens and old links still work", () => {
    expect(routeFromHash("")).toBe("home");
    expect(routeFromHash("#/")).toBe("home");
    expect(routeFromHash("#/foundry")).toBe("foundry");
    expect(questionFromHash("#/experiments?question=Is%20a%20knight%20on%20the%20rim%20dim%3F")).toBe(
      "Is a knight on the rim dim?",
    );
    expect(questionFromHash("#/experiments")).toBeNull();
  });

  it("explains the purpose and offers only tests that can be built", () => {
    render(<HomePage />);
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Turn chess beliefs into measurable evidence.");
    expect(screen.getAllByRole("figure").length).toBeGreaterThanOrEqual(2);
    const links = screen.getAllByRole("link", { name: "Build this test" });
    const buildable = EXAMPLE_QUESTIONS.filter((q) => q.ask);
    expect(links).toHaveLength(buildable.length);
    expect(links[0]?.getAttribute("href")).toBe(`#/experiments?question=${encodeURIComponent(buildable[0]?.ask ?? "")}`);
    const iqp = screen.getByText("Does an isolated queen's pawn give attacking chances?").closest("li");
    expect(iqp).not.toBeNull();
    expect(within(iqp as HTMLElement).queryByRole("link")).toBeNull();
    expect(within(iqp as HTMLElement).getByText("In development")).toBeTruthy();
    // The evidence step is honest about its state.
    const evidence = screen.getByText("Examine the evidence").closest("li");
    expect(within(evidence as HTMLElement).getByText("In development")).toBeTruthy();
  });
});

describe("navigation", () => {
  it("groups the lab and settings and hides local-only pages in public mode", () => {
    expect(NAV_GROUPS.map((g) => g.heading)).toEqual([null, "Research lab", "Lab settings", null]);
    render(withSession(ANONYMOUS, <AppShell route="foundry">x</AppShell>));
    expect(screen.getByRole("link", { name: "Explore data" }).getAttribute("aria-current")).toBe("page");
    expect(screen.queryByRole("link", { name: "System status" })).toBeNull();
    expect(screen.getByRole("link", { name: "Chess MythLab home" }).getAttribute("href")).toBe("#/home");
  });

  it("opens and closes the phone menu", () => {
    render(withSession(LOCAL, <AppShell route="home">x</AppShell>));
    const toggle = screen.getByRole("button", { name: "Menu" });
    expect(toggle.getAttribute("aria-expanded")).toBe("false");
    fireEvent.click(toggle);
    expect(screen.getByRole("button", { name: "Close" }).getAttribute("aria-expanded")).toBe("true");
    expect(screen.getByRole("navigation").className).toContain("rail--open");
    fireEvent.keyDown(window, { key: "Escape" });
    expect(screen.getByRole("button", { name: "Menu" }).getAttribute("aria-expanded")).toBe("false");
  });
});

describe("explore data", () => {
  it("labels datasets by the kind of evidence they hold", () => {
    expect(datasetType("pgn").label).toBe("Real games");
    expect(datasetType("random")).toMatchObject({ label: "Synthetic", synthetic: true });
    expect(datasetType("fen_list").synthetic).toBe(false);
    expect(ownerLabel("public", true)).toBe("Curated");
    expect(ownerLabel("user", true)).toBe("Private");
    expect(ownerLabel("local", false)).toBeNull();
  });

  it("explains datasets when there are none and hides an empty jobs panel", async () => {
    stubFetch({ "GET /api/datasets": [], "GET /api/jobs": { worker: { alive: true, pid: null, current_job: null }, jobs: [] } });
    render(withSession(LOCAL, <FoundryPage />));
    expect(await screen.findByText("What goes into a dataset")).toBeTruthy();
    expect(screen.getByText(/never evidence about real games/)).toBeTruthy();
    await waitFor(() => expect(screen.queryByRole("heading", { name: "Jobs" })).toBeNull());
  });

  it("marks synthetic datasets in the list", async () => {
    stubFetch({
      "GET /api/datasets": [dataset("a", "random"), dataset("b", "pgn")],
      "GET /api/jobs": { worker: { alive: true, pid: null, current_job: null }, jobs: [] },
    });
    render(withSession(LOCAL, <FoundryPage />));
    const synthetic = await screen.findByText("Synthetic", { selector: ".type-tag" });
    expect(synthetic.className).toContain("type-tag--synthetic");
    expect(screen.getByText("Real games", { selector: ".type-tag" }).className).not.toContain("synthetic");
  });
});

describe("experiment builder guidance", () => {
  it("describes parameter values in words", () => {
    const params = { compare: "BB_vs_NN", direction: "greater" };
    expect(comparedArms(TEMPLATE, params)).toEqual(["BB", "NN"]);
    expect(valueText(TEMPLATE, "compare", "BN_vs_NN", params)).toBe("Bishop and knight vs Two knights");
    expect(valueText(TEMPLATE, "direction", "greater", params)).toBe("Bishop pair scores higher than Two knights");
    expect(valueText(TEMPLATE, "eval_window_cp", 150, params)).toBe("Within 1.5 pawns");
    expect(valueText(TEMPLATE, "eval_window_cp", "none", params)).toBe("No limit");
    expect(valueText(TEMPLATE, "openness", "semi_open", params)).toBe("Semi-open");
  });

  it("matches origins to the chosen datasets", () => {
    expect(originsFor(["fen_list"], TEMPLATE.origins)).toEqual(["imported_fen"]);
    expect(originsFor(["pgn", "fen_list"], TEMPLATE.origins)).toEqual(["game_derived", "imported_fen"]);
    expect(originsFor(["random"], TEMPLATE.origins)).toEqual(["game_derived"]);
    expect(originsFor([], TEMPLATE.origins)).toEqual(["game_derived"]);
  });

  it("selects imported positions when a FEN dataset is chosen", () => {
    stubFetch({});
    render(
      <NewExperimentForm
        templates={[TEMPLATE]}
        datasets={[dataset("f", "fen_list")]}
        evaluators={EVALUATORS}
        parsed={null}
        maxUnits={null}
        onCreated={() => undefined}
        onCancel={() => undefined}
      />,
    );
    expect(screen.getByLabelText("Arms to compare")).toBeTruthy();
    expect(screen.getByText("applied in Phase 5")).toBeTruthy();
    fireEvent.click(screen.getByLabelText(/Set f/));
    expect((screen.getByLabelText("Imported FEN lists") as HTMLInputElement).checked).toBe(true);
    expect((screen.getByLabelText("Positions from games") as HTMLInputElement).checked).toBe(false);
  });

  it("opens the builder from a question link and shows examples when nothing is selected", async () => {
    const parsed = {
      text: "Is a knight on the rim dim?",
      template: TEMPLATE.id,
      parameters: {},
      claim: null,
      concepts: [],
      unsupported: [],
      messages: [],
    };
    const calls = stubFetch({
      "GET /api/templates": [TEMPLATE],
      "GET /api/experiments": [],
      "GET /api/datasets": [],
      "GET /api/compiler/evaluators": EVALUATORS,
      "POST /api/compiler/parse": parsed,
    });
    render(withSession(LOCAL, <ExperimentsPage initialQuestion="Is a knight on the rim dim?" />));
    expect(await screen.findByText("New experiment")).toBeTruthy();
    expect(calls).toContain("POST /api/compiler/parse");
    expect(screen.getByRole("list", { name: "Experiment progress" })).toBeTruthy();
    expect(screen.getByText("Design").closest("li")?.getAttribute("aria-current")).toBe("step");
    expect(screen.getByText("in development")).toBeTruthy();
    cleanup();

    stubFetch({
      "GET /api/templates": [TEMPLATE],
      "GET /api/experiments": [],
      "GET /api/datasets": [],
      "GET /api/compiler/evaluators": EVALUATORS,
    });
    render(withSession(LOCAL, <ExperimentsPage />));
    expect(await screen.findByText("How an experiment is built")).toBeTruthy();
    expect(screen.getAllByRole("button", { name: "Use this question" })).toHaveLength(
      EXAMPLE_QUESTIONS.filter((q) => q.ask).length,
    );
  });
});

// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// The evidence report, its charts and its formatting. The fixture is a real
// result of the Python Evidence Engine on simulated units (240 units, an effect
// of 0.035, a budget sensitivity run), so the shape matches what the lab stores.

import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { EvidenceReport } from "./EvidenceReport";
import sample from "./fixtures/sample-analysis.json";
import { interval, pValue, points, signed } from "./format";
import { IntervalChart, domain, niceTicks } from "./IntervalChart";
import type { EvidenceMethod, EvidenceResults } from "./types";

afterEach(cleanup);

const RESULTS = sample.results as unknown as EvidenceResults;
const METHOD = sample.method as unknown as EvidenceMethod;
const LABELS = { BB: "Bishop pair", BN: "Bishop and knight", NN: "Two knights" };

function renderReport(results: EvidenceResults = RESULTS) {
  return render(
    <EvidenceReport
      results={results}
      method={METHOD}
      meta={{ analysisId: "ana_1", runId: "run_demo", analysedAt: "2026-12-20T09:05:00+00:00", codeVersion: "0.4.0", specSha256: "d".repeat(64) }}
      armLabels={LABELS}
      boardPrefix="t"
    />,
  );
}

describe("formatting", () => {
  it("writes signed numbers, points, p-values and intervals", () => {
    expect(signed(0.0312)).toBe("+0.031");
    expect(signed(-0.0049)).toBe("\u22120.005");
    expect(signed(-0.0001)).toBe("0.000");
    expect(signed(null)).toBe("n/a");
    expect(points(0.031)).toBe("+3.1 points");
    expect(pValue(0.00001)).toBe("< 0.0001");
    expect(pValue(0.0042)).toBe("0.0042");
    expect(pValue(0.2)).toBe("0.200");
    expect(interval([-0.02, 0.02], 2)).toBe("\u22120.02 to +0.02");
  });

  it("chooses readable ticks and a domain that holds the ROPE and zero", () => {
    expect(niceTicks(-0.031, 0.062)).toEqual([-0.02, 0, 0.02, 0.04, 0.06]);
    expect(niceTicks(-0.012, 0.03)).toEqual([-0.01, 0, 0.01, 0.02, 0.03]);
    const [low, high] = domain(
      [{ key: "a", label: "a", mean: 0.05, confidence: [0.04, 0.06], credible: [0.041, 0.059], level: 0.95 }],
      [-0.02, 0.02],
    );
    expect(low).toBeLessThan(-0.02);
    expect(high).toBeGreaterThan(0.06);
  });
});

describe("EvidenceReport", () => {
  it("leads with the classification and its conditions", () => {
    const { container } = renderReport();
    const tags = Array.from(container.querySelectorAll(".evidence-tag")).map((t) => t.textContent);
    expect(tags).toEqual(["Supported in tested conditions"]);
    const claim = screen.getByText(/C1, the stated principle: BB minus NN: mean \+0\.03/);
    expect(claim.textContent).toContain("95% interval +0.030 to +0.043");
    expect(claim.textContent).toContain("\u22120.02 to +0.02 count as no practical difference");
    expect(screen.getByText(/E1, engine belief; Stockfish 17 at 200,000 nodes, one thread; 240 units/)).toBeTruthy();
  });

  it("draws every interval with an accessible summary and a hover readout", () => {
    renderReport();
    const chart = screen.getByRole("img", { name: /Intervals for each contrast/ });
    const name = chart.getAttribute("aria-label") ?? "";
    expect(name).toContain("C1 (primary): mean +0.03");
    expect(name).toContain("C2:");
    expect(name).toContain("C1 at 4x nodes");
    expect(name).toContain("C1, open");
    const rows = chart.querySelectorAll(".interval-chart__row");
    expect(rows.length).toBe(2 + 1 + 6);
    fireEvent.mouseEnter(rows[0] as Element);
    expect(screen.getByText(/95% confidence \+0\.030 to \+0\.043/)).toBeTruthy();
    fireEvent.focus(rows[2] as Element);
    expect(screen.getAllByText("C1 at 4x nodes").length).toBeGreaterThan(0);
  });

  it("shows the spread of differences as a histogram", () => {
    renderReport();
    const histogram = screen.getByRole("img", { name: /Histogram of C1 differences/ });
    expect(histogram.querySelectorAll(".histogram-chart__bar").length).toBeGreaterThan(3);
  });

  it("lists the numbers, subgroups, sensitivity and reproducibility details", () => {
    renderReport();
    const numbers = screen.getByRole("heading", { name: "Numbers" }).closest("section") as HTMLElement;
    expect(within(numbers).getByTitle("C2, pair synergy: BB minus 2 BN plus NN")).toBeTruthy();
    expect(within(numbers).getByText("Arms")).toBeTruthy();
    expect(within(numbers).getAllByText(/at 99\.3%/).length).toBe(1); // C2 widened for 7 secondary readings
    expect(screen.getByRole("table", { name: "Openness" })).toBeTruthy();
    expect(screen.getByRole("table", { name: "Game phase" })).toBeTruthy();
    const sensitivity = screen.getByRole("heading", { name: "Sensitivity" }).closest("section") as HTMLElement;
    expect(within(sensitivity).getByText(/agrees with the primary reading/)).toBeTruthy();
    expect(within(sensitivity).getByText(/Not run. This result is engine belief/)).toBeTruthy();
    const repro = screen.getByRole("heading", { name: "Reproducibility" }).closest("section") as HTMLElement;
    expect(within(repro).getByText("d".repeat(64))).toBeTruthy();
    expect(within(repro).getByText(/400 bootstrap, Bayesian and sign-flip draws by game, seed 11/)).toBeTruthy();
    expect(within(repro).getByText(/ana_1, 2026-12-20T09:05:00\+00:00, code 0\.4\.0/)).toBeTruthy();
  });

  it("shows counterexamples side by side on boards", () => {
    renderReport();
    const section = screen.getByRole("heading", { name: "Counterexamples" }).closest("section") as HTMLElement;
    const boards = within(section).getAllByRole("img");
    expect(boards.length).toBe(RESULTS.counterexamples.length * 2);
    expect(boards[0]?.getAttribute("aria-label")).toMatch(/^BB 0\.\d{3}: Bishop pair\. FEN /);
  });

  it("states reasons and the further investigation flag", () => {
    const flagged: EvidenceResults = {
      ...RESULTS,
      classification: "inconclusive",
      label: "Inconclusive",
      further_investigation: { flag: true, reasons: ["The classification changes at four times the node budget."] },
      contrasts: RESULTS.contrasts.map((c, i) =>
        i === 0 ? { ...c, decision: { ...c.decision, reasons: ["The two intervals disagree."] } } : c,
      ),
      sensitivity: { ...RESULTS.sensitivity, openness_thresholds: { status: "not_run", applies: true } },
    };
    const { container } = renderReport(flagged);
    const tags = Array.from(container.querySelectorAll(".evidence-tag")).map((t) => t.textContent);
    expect(tags).toEqual(["Inconclusive", "Requires further investigation"]);
    expect(screen.getByText("The two intervals disagree.")).toBeTruthy();
    expect(screen.getByText("The classification changes at four times the node budget.")).toBeTruthy();
    expect(screen.getByText(/Required by the methodology for this experiment, but not implemented yet/)).toBeTruthy();
  });

  it("renders a chart with no rows as nothing", () => {
    const { container } = render(<IntervalChart rows={[]} rope={[-0.02, 0.02]} title="x" />);
    expect(container.innerHTML).toBe("");
  });
});

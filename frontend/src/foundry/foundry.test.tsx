// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { AppShell } from "../components/AppShell";
import { FoundryPage } from "../pages/FoundryPage";
import type { Dataset, DatasetStats, Job, JobsResponse, PositionPage } from "../types/api";
import { CreateDatasetForm } from "./CreateDatasetForm";
import { FilterPanel } from "./FilterPanel";
import { Histogram } from "./Histogram";
import { JobStrip } from "./JobStrip";
import { StatsPanel } from "./StatsPanel";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const dataset: Dataset = {
  id: "ds_1",
  name: "Club games",
  kind: "pgn",
  status: "available",
  available: true,
  unavailable_reason: null,
  row_count: 2,
  size_bytes: 4096,
  seed: 0,
  params: {},
  parent_dataset_id: null,
  job_id: "job_1",
  created_at: "2026-12-12T10:00:00+00:00",
  updated_at: "2026-12-12T10:00:00+00:00",
};

const bins = (n: number) => Array.from({ length: n }, (_, i) => ({ lo: i / n, hi: (i + 1) / n, count: i }));

const stats: DatasetStats = {
  rows: 2,
  quiet_share: 0.5,
  check_share: 0,
  mean_quality: 0.81,
  groups: 1,
  distinct_signatures: 2,
  white_to_move_share: 0.5,
  signature_entropy: 1,
  top_signatures: [{ signature: "KQ-K", count: 1, share: 0.5 }],
  positions_per_group: { mean: 2, max: 2 },
  quality_flags: { lopsided_material: 1 },
  origins: { real_game: 2 },
  histograms: {
    phase: bins(10),
    openness_index: bins(10),
    quality_score: bins(10),
    material_balance_cp: bins(12),
  },
};

const row = {
  row_id: 0,
  position_id: "pos_1",
  fen: "4k3/8/8/8/8/8/8/3QK3 w - - 0 1",
  side_to_move: "w" as const,
  origin: "real_game",
  source_game_id: "g000001",
  source_ply: 30,
  transform: null,
  material_signature: "KQ-K",
  material_balance_cp: 900,
  phase: 0.1,
  openness_index: 1,
  bishop_pair_w: false,
  bishop_pair_b: false,
  passed_pawns_w: 0,
  passed_pawns_b: 0,
  is_quiet: true,
  in_check: false,
  quality_score: 0.8,
  quality_flags: ["lopsided_material"],
};

const job = (over: Partial<Job>): Job => ({
  id: "job_1",
  type: "foundry.generate",
  payload: { dataset_id: "ds_1" },
  status: "running",
  status_reason: null,
  progress_done: 500,
  progress_total: 1000,
  progress_unit: "games",
  progress_percent: 50,
  progress_note: null,
  cancel_requested: false,
  attempt: 1,
  result: null,
  peak_rss_mb: 210,
  created_at: null,
  finished_at: null,
  ...over,
});

describe("Histogram", () => {
  it("shows a tooltip for the hovered bin and offers a table", () => {
    render(<Histogram title="Phase" bins={bins(10)} total={45} />);
    const target = screen.getByLabelText(/0\.9 to 1\.0: 9 positions/);
    fireEvent.mouseEnter(target);
    expect(screen.getByRole("status").textContent).toContain("9");
    expect(screen.getByRole("status").textContent).toContain("20.0%");
    expect(screen.getByText("Table")).toBeTruthy();
    expect(screen.getAllByRole("row")).toHaveLength(11);
  });
});

describe("StatsPanel", () => {
  it("renders figures, four distributions and quality flags", () => {
    render(<StatsPanel stats={stats} />);
    expect(screen.getAllByText("50.0%", { selector: "dd" })).toHaveLength(2);
    expect(screen.getAllByRole("img")).toHaveLength(4);
    expect(screen.getByText("lopsided_material")).toBeTruthy();
  });

  it("handles empty datasets", () => {
    render(<StatsPanel stats={{ rows: 0 }} />);
    expect(screen.getByText(/no positions/)).toBeTruthy();
  });
});

describe("JobStrip", () => {
  it("offers cancel for running jobs and resume for interrupted ones", () => {
    const onCancel = vi.fn();
    const onResume = vi.fn();
    const data: JobsResponse = {
      worker: { alive: true, pid: 1, current_job: "job_1" },
      jobs: [
        job({}),
        job({
          id: "job_2",
          status: "interrupted",
          status_reason: "The worker was stopped (SIGINT).",
          payload: {},
          progress_done: 120,
          progress_percent: 12,
        }),
        job({ id: "job_3", status: "completed" }),
      ],
    };
    render(<JobStrip data={data} datasetNames={{ ds_1: "Club games" }} onCancel={onCancel} onResume={onResume} />);
    expect(screen.getByText("Club games")).toBeTruthy();
    expect(screen.getByText(/50\.0% · 500 of 1,000 games · peak 210 MB/)).toBeTruthy();
    expect(screen.getByText(/stopped \(SIGINT\)/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    fireEvent.click(screen.getByRole("button", { name: "Resume" }));
    expect(onCancel).toHaveBeenCalledWith("job_1");
    expect(onResume).toHaveBeenCalledWith("job_2");
    expect(screen.getAllByRole("progressbar")).toHaveLength(2);
  });

  it("explains how to start a worker when jobs wait for one", () => {
    const data = { worker: { alive: false, pid: null, current_job: null }, jobs: [job({ status: "queued" })] };
    render(<JobStrip data={data} datasetNames={{}} onCancel={() => {}} onResume={() => {}} />);
    expect(screen.getByText(/no worker is running/)).toBeTruthy();
  });
});

describe("CreateDatasetForm", () => {
  it("validates before submitting and sends parsed parameters", async () => {
    const onSubmit = vi.fn().mockResolvedValue(undefined);
    render(<CreateDatasetForm datasets={[]} onSubmit={onSubmit} />);
    fireEvent.click(screen.getByRole("button", { name: "Create dataset" }));
    expect(screen.getByRole("alert").textContent).toMatch(/name/);
    expect(onSubmit).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("tab", { name: "Random play" }));
    fireEvent.change(screen.getByLabelText("Name"), { target: { value: "Baseline" } });
    fireEvent.change(screen.getByLabelText("Games"), { target: { value: "300" } });
    fireEvent.click(screen.getByRole("button", { name: "Create dataset" }));
    await waitFor(() => expect(onSubmit).toHaveBeenCalled());
    expect(onSubmit.mock.calls[0]).toEqual(["Baseline", expect.objectContaining({ kind: "random", games: 300 })]);
  });

  it("lists only available datasets as transform sources", () => {
    const broken = { ...dataset, id: "ds_2", name: "Broken", status: "failed" as const };
    render(<CreateDatasetForm datasets={[dataset, broken]} onSubmit={vi.fn()} />);
    fireEvent.click(screen.getByRole("tab", { name: "Colour swap" }));
    expect(screen.getByRole("option", { name: /Club games/ })).toBeTruthy();
    expect(screen.queryByRole("option", { name: /Broken/ })).toBeNull();
  });
});

describe("FilterPanel", () => {
  it("applies presets immediately and reports invalid edits", () => {
    const onApply = vi.fn();
    render(<FilterPanel onApply={onApply} />);
    fireEvent.change(screen.getByLabelText("Preset"), { target: { value: "1" } });
    expect(onApply).toHaveBeenLastCalledWith({ quiet_only: true, quality_min: 0.7 });

    fireEvent.click(screen.getByRole("button", { name: "Edit filters" }));
    fireEvent.change(screen.getByLabelText("Phase from"), { target: { value: "2" } });
    fireEvent.click(screen.getByRole("button", { name: "Apply filters" }));
    expect(screen.getByRole("alert").textContent).toMatch(/between 0 and 1/);
    expect(onApply).toHaveBeenCalledTimes(1);
  });
});

describe("FilterPanel preset label", () => {
  it("switches to Custom filters after a manual edit and back after Clear", () => {
    render(<FilterPanel onApply={vi.fn()} />);
    const select = screen.getByLabelText("Preset") as HTMLSelectElement;
    fireEvent.change(select, { target: { value: "1" } });
    fireEvent.click(screen.getByRole("button", { name: "Edit filters" }));
    fireEvent.change(screen.getByLabelText("Quality at least"), { target: { value: "0.9" } });
    fireEvent.click(screen.getByRole("button", { name: "Apply filters" }));
    expect(select.selectedOptions[0]?.textContent).toBe("Custom filters");
    fireEvent.click(screen.getByRole("button", { name: "Clear" }));
    expect(select.selectedOptions[0]?.textContent).toBe("All positions");
  });
});

describe("FoundryPage", () => {
  it("loads datasets, shows statistics and browses positions", async () => {
    const page: PositionPage = { rows: [row], next_after: null, matching: 1 };
    const fetchMock = vi.fn((url: string) => {
      const body = url.startsWith("/api/jobs")
        ? { worker: { alive: true, pid: 1, current_job: null }, jobs: [] }
        : url.endsWith("/stats")
          ? stats
          : url.includes("/positions")
            ? page
            : [dataset];
      return Promise.resolve(new Response(JSON.stringify(body), { status: 200 }));
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<FoundryPage />);
    fireEvent.click(await screen.findByRole("button", { name: /Club games/ }));
    expect(await screen.findByText("lopsided_material", { selector: "span" })).toBeTruthy();
    expect(await screen.findByText(row.fen)).toBeTruthy();
    const open = screen.getByRole("link", { name: "Open in Explorer" });
    expect(open.getAttribute("href")).toBe(`#/explorer?fen=${encodeURIComponent(row.fen)}`);
    const exportFen = screen.getByRole("link", { name: "Export FEN" });
    expect(exportFen.getAttribute("href")).toBe("/api/datasets/ds_1/export?format=fen&limit=1");
  });

  it("requires the exact dataset name before removal", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn((url: string) =>
        Promise.resolve(
          new Response(
            JSON.stringify(
              url.startsWith("/api/jobs")
                ? { worker: { alive: false, pid: null, current_job: null }, jobs: [] }
                : url.endsWith("/stats")
                  ? stats
                  : url.includes("/positions")
                    ? { rows: [], next_after: null, matching: 0 }
                    : [dataset],
            ),
            { status: 200 },
          ),
        ),
      ),
    );
    render(<FoundryPage />);
    fireEvent.click(await screen.findByRole("button", { name: /Club games/ }));
    fireEvent.click(await screen.findByRole("button", { name: "Remove…" }));
    const confirm = screen.getByRole("button", { name: "Move to trash" });
    expect((confirm as HTMLButtonElement).disabled).toBe(true);
    fireEvent.change(screen.getByLabelText("Dataset name"), { target: { value: "club games" } });
    expect((confirm as HTMLButtonElement).disabled).toBe(true);
    fireEvent.change(screen.getByLabelText("Dataset name"), { target: { value: "Club games" } });
    expect((confirm as HTMLButtonElement).disabled).toBe(false);
  });
});

describe("navigation", () => {
  it("lists the Position Foundry", () => {
    render(
      <AppShell route="foundry">
        <p>content</p>
      </AppShell>,
    );
    expect(screen.getByRole("link", { name: "Position Foundry" }).getAttribute("aria-current")).toBe("page");
  });
});

describe("FoundryPage polling", () => {
  it("refreshes datasets when a short job finishes between two polls", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    let finished = false;
    vi.stubGlobal(
      "fetch",
      vi.fn((url: string) => {
        const body = url.startsWith("/api/jobs")
          ? { worker: { alive: true, pid: 1, current_job: null }, jobs: finished ? [job({ status: "completed" })] : [] }
          : [{ ...dataset, status: finished ? "available" : "building", row_count: finished ? 2 : 0 }];
        return Promise.resolve(new Response(JSON.stringify(body), { status: 200 }));
      }),
    );
    try {
      render(<FoundryPage />);
      expect(await screen.findByText("building")).toBeTruthy();
      finished = true; // queued and completed without any poll seeing it run
      await vi.advanceTimersByTimeAsync(10_500);
      expect(await screen.findByText("available")).toBeTruthy();
    } finally {
      vi.useRealTimers();
    }
  });
});

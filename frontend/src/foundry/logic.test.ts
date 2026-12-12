// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
import { describe, expect, it } from "vitest";

import { fenFromHash, routeFromHash } from "../App";
import { toQuery } from "../services/api";
import type { Job } from "../types/api";
import { barPath } from "./Histogram";
import {
  PRESETS,
  buildParams,
  draftToFilters,
  emptyDraft,
  formatBytes,
  initialForm,
  isActive,
  isResumable,
  progressLabel,
  wholeNumber,
} from "./logic";

const job = (over: Partial<Job>): Job => ({
  id: "job_1",
  type: "foundry.generate",
  payload: {},
  status: "running",
  status_reason: null,
  progress_done: 0,
  progress_total: null,
  progress_unit: null,
  progress_percent: null,
  progress_note: null,
  cancel_requested: false,
  attempt: 1,
  result: null,
  peak_rss_mb: null,
  created_at: null,
  finished_at: null,
  ...over,
});

describe("buildParams", () => {
  it("requires a name", () => {
    expect(buildParams({ ...initialForm, path: "/x.pgn" }).error).toMatch(/name/);
  });

  it("builds PGN parameters with defaults and a blank game limit", () => {
    const built = buildParams({ ...initialForm, name: "club", path: " /data/games.pgn.zst " });
    expect(built.params).toEqual({
      kind: "pgn",
      path: "/data/games.pgn.zst",
      max_games: null,
      skip_opening_plies: 10,
      max_per_game: 4,
      min_gap_plies: 4,
      seed: 0,
    });
  });

  it("rejects malformed numbers instead of sending them", () => {
    expect(buildParams({ ...initialForm, name: "a", path: "/x", maxGames: "12k" }).error).toBeTruthy();
    expect(buildParams({ ...initialForm, name: "a", path: "/x", seed: "-1" }).error).toMatch(/seed/);
    expect(buildParams({ ...initialForm, name: "a", path: "/x", perGame: "0" }).error).toMatch(/at least 1/);
  });

  it("checks the random-play ply range", () => {
    const form = { ...initialForm, kind: "random" as const, name: "r" };
    expect(buildParams({ ...form, minPlies: "50", maxPlies: "20" }).error).toMatch(/exceed/);
    expect(buildParams(form).params).toMatchObject({ kind: "random", games: 1000, min_plies: 10, max_plies: 120 });
  });

  it("needs text for a FEN list and a source for a transform", () => {
    expect(buildParams({ ...initialForm, kind: "fen_list", name: "f" }).error).toMatch(/FEN/);
    expect(buildParams({ ...initialForm, kind: "fen_list", name: "f", fenText: "8/8 w" }).params).toEqual({
      kind: "fen_list",
      text: "8/8 w",
    });
    expect(buildParams({ ...initialForm, kind: "transform", name: "t" }).error).toMatch(/dataset/);
    expect(buildParams({ ...initialForm, kind: "transform", name: "t", sourceDatasetId: "ds_1" }).params).toEqual({
      kind: "transform",
      source_dataset_id: "ds_1",
      transform: "colour_swap",
      filters: { quiet_only: true },
    });
  });

  it("parses whole numbers strictly", () => {
    expect(wholeNumber("")).toBeUndefined();
    expect(wholeNumber(" 42 ")).toBe(42);
    expect(wholeNumber("4.5")).toBeNaN();
  });
});

describe("draftToFilters", () => {
  it("drops unset fields entirely", () => {
    expect(draftToFilters(emptyDraft).filters).toEqual({});
  });

  it("converts pawns to centipawns and upper-cases the signature", () => {
    const { filters } = draftToFilters({
      ...emptyDraft,
      balanceMin: "-1.5",
      balanceMax: "2",
      signature: "kq-k",
      quietOnly: true,
      bishopPair: "both",
    });
    expect(filters).toEqual({
      balance_min: -150,
      balance_max: 200,
      material_signature: "KQ-K",
      quiet_only: true,
      bishop_pair: "both",
    });
  });

  it("rejects out-of-range and inverted values", () => {
    expect(draftToFilters({ ...emptyDraft, phaseMin: "1.2" }).error).toMatch(/Phase/);
    expect(draftToFilters({ ...emptyDraft, opennessMin: "0.8", opennessMax: "0.2" }).error).toMatch(/exceeds/);
    expect(draftToFilters({ ...emptyDraft, balanceMin: "two" }).error).toMatch(/pawns/);
    expect(draftToFilters({ ...emptyDraft, signature: "KQ X" }).error).toMatch(/signature/);
    expect(draftToFilters({ ...emptyDraft, qualityMin: "3" }).error).toMatch(/Quality/);
  });

  it("ships only valid presets", () => {
    for (const preset of PRESETS) expect(draftToFilters(preset.draft).error).toBeUndefined();
  });
});

describe("job helpers", () => {
  it("labels byte progress in sizes and other units as counts", () => {
    expect(
      progressLabel(job({ progress_unit: "bytes", progress_done: 3 * 1024 ** 2, progress_total: 12 * 1024 ** 2 })),
    ).toBe("3.0 MB of 12.0 MB read");
    expect(progressLabel(job({ progress_unit: "games", progress_done: 350, progress_total: 1000 }))).toBe(
      "350 of 1,000 games",
    );
    expect(progressLabel(job({ progress_unit: null, progress_done: 7 }))).toBe("7 units");
    expect(progressLabel(job({ status: "queued", progress_unit: null }))).toBe("waiting for the worker");
  });

  it("classifies statuses", () => {
    expect(isActive(job({ status: "queued" }))).toBe(true);
    expect(isResumable(job({ status: "interrupted" }))).toBe(true);
    expect(isResumable(job({ status: "completed" }))).toBe(false);
  });

  it("formats sizes", () => {
    expect(formatBytes(10)).toBe("1 KB");
    expect(formatBytes(5 * 1024 ** 3)).toBe("5.00 GB");
  });
});

describe("routing and queries", () => {
  it("reads the route and an optional FEN from the hash", () => {
    expect(routeFromHash("#/foundry")).toBe("foundry");
    expect(routeFromHash("#/explorer?fen=abc")).toBe("explorer");
    const fen = "8/8/8/4k3/8/8/8/4K3 w - - 0 1";
    expect(fenFromHash(`#/explorer?fen=${encodeURIComponent(fen)}`)).toBe(fen);
    expect(fenFromHash("#/explorer")).toBeNull();
    expect(fenFromHash("#/explorer?fen=")).toBeNull();
  });

  it("omits unset and false query values", () => {
    expect(toQuery({ a: 1, b: undefined, c: false, d: true, e: "", f: 0 })).toBe("a=1&d=true&f=0");
  });

  it("draws bars with a flat base on the baseline and nothing for empty bins", () => {
    expect(barPath(0, 10, 20, 30, 3)).toMatch(/^M0,40 /);
    expect(barPath(0, 10, 20, 0, 3)).toBe("");
  });
});

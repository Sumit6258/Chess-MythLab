// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
import { describe, expect, it } from "vitest";

import { jobLabel } from "../foundry/JobStrip";
import type { EngineProfile, Job } from "../types/api";
import {
  buildProfile,
  formatCount,
  formatScore,
  initialProfileForm,
  limitLabel,
  profileLabel,
  profileWarnings,
  whiteExpected,
} from "./logic";

describe("scores", () => {
  it("formats centipawns and mates from White's side", () => {
    expect(formatScore({ white_cp: 35, white_mate: null })).toBe("+0.35");
    expect(formatScore({ white_cp: -120, white_mate: null })).toBe("-1.20");
    expect(formatScore({ white_cp: 0, white_mate: null })).toBe("±0.00");
    expect(formatScore({ white_cp: null, white_mate: 3 })).toBe("#3");
    expect(formatScore({ white_cp: null, white_mate: -2 })).toBe("#-2");
    expect(formatScore({ white_cp: null, white_mate: null })).toBe("n/a");
  });

  it("converts the side-to-move expected score to White's", () => {
    expect(whiteExpected({ expected_score: 0.7 }, "white")).toBe(0.7);
    expect(whiteExpected({ expected_score: 0.7 }, "black")).toBeCloseTo(0.3);
    expect(whiteExpected({ expected_score: null }, "white")).toBeNull();
  });
});

describe("labels", () => {
  it("describes limits and profiles", () => {
    expect(formatCount(200_000)).toBe("200k");
    expect(formatCount(1_500_000)).toBe("1.5M");
    expect(limitLabel("nodes", 200_000)).toBe("200k nodes");
    expect(limitLabel("depth", 18)).toBe("depth 18");
    expect(limitLabel("time", 250)).toBe("250 ms per move");
    expect(limitLabel("time", 2000)).toBe("2 s per move");
    const profile = { limit_type: "nodes", limit_value: 1_000_000, threads: 2, hash_mb: 256, multipv: 3 };
    expect(profileLabel(profile as EngineProfile)).toBe("1M nodes · 2 threads · 256 MB hash · 3 lines");
  });

  it("labels engine jobs from their stored label", () => {
    const job = { type: "engine.bench", payload: { label: "Benchmark: Stockfish (default)" } } as unknown as Job;
    expect(jobLabel(job)).toBe("Benchmark: Stockfish (default)");
    expect(jobLabel({ type: "x", payload: {} } as unknown as Job)).toBe("x");
    expect(jobLabel(job, "My dataset")).toBe("My dataset");
  });
});

describe("profile form", () => {
  it("builds a spec and rejects bad values", () => {
    expect(buildProfile(initialProfileForm).error).toMatch(/name/);
    expect(buildProfile({ ...initialProfileForm, name: " deep " }).spec).toEqual({
      name: "deep",
      threads: 1,
      hash_mb: 128,
      limit_type: "nodes",
      limit_value: 200_000,
      multipv: 1,
    });
    expect(buildProfile({ ...initialProfileForm, name: "a", limitValue: "500" }).error).toMatch(/1,000/);
    expect(buildProfile({ ...initialProfileForm, name: "a", limitType: "depth", limitValue: "120" }).error).toMatch(
      /99/,
    );
    expect(buildProfile({ ...initialProfileForm, name: "a", threads: "1.5" }).error).toMatch(/Threads/);
    expect(buildProfile({ ...initialProfileForm, name: "a", multipv: "11" }).error).toMatch(/MultiPV/);
  });

  it("warns about settings that are not reproducible or memory-hungry", () => {
    expect(profileWarnings(initialProfileForm)).toEqual([]);
    const warnings = profileWarnings({ ...initialProfileForm, limitType: "time", threads: "4", hashMb: "1024" });
    expect(warnings).toHaveLength(3);
  });
});

// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Pure helpers for engine pages and the analysis panel. Unit-tested without a DOM.

import type { AnalysisLine, Colour, EngineProfile, LimitType, ProfileSpec } from "../types/api";

/** "+0.35", "-1.20", "#3" or "#-2", always from White's side. */
export function formatScore(line: Pick<AnalysisLine, "white_cp" | "white_mate">): string {
  if (line.white_mate !== null) return `#${line.white_mate}`;
  if (line.white_cp === null) return "n/a";
  const pawns = line.white_cp / 100;
  return `${pawns > 0 ? "+" : pawns < 0 ? "" : "±"}${pawns.toFixed(2)}`;
}

/** White's expected score (0 to 1) from the side-to-move value the engine reports. */
export function whiteExpected(line: Pick<AnalysisLine, "expected_score">, turn: Colour): number | null {
  if (line.expected_score === null) return null;
  return turn === "white" ? line.expected_score : 1 - line.expected_score;
}

export function formatCount(n: number): string {
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(n % 1_000_000 ? 1 : 0)}M`;
  if (n >= 1_000) return `${(n / 1_000).toFixed(n % 1_000 ? 1 : 0)}k`;
  return String(n);
}

export function limitLabel(kind: LimitType, value: number): string {
  if (kind === "nodes") return `${formatCount(value)} nodes`;
  if (kind === "depth") return `depth ${value}`;
  return `${value >= 1000 ? `${value / 1000} s` : `${value} ms`} per move`;
}

export function profileLabel(p: EngineProfile): string {
  const parts = [limitLabel(p.limit_type, p.limit_value), `${p.threads} thread${p.threads === 1 ? "" : "s"}`];
  parts.push(`${p.hash_mb} MB hash`);
  if (p.multipv > 1) parts.push(`${p.multipv} lines`);
  return parts.join(" · ");
}

export function shortHash(sha: string): string {
  return sha.slice(0, 12);
}

// ------------------------------------------------------------------ profile form

export interface ProfileForm {
  name: string;
  threads: string;
  hashMb: string;
  limitType: LimitType;
  limitValue: string;
  multipv: string;
}

export const initialProfileForm: ProfileForm = {
  name: "",
  threads: "1",
  hashMb: "128",
  limitType: "nodes",
  limitValue: "200000",
  multipv: "1",
};

const LIMIT_BOUNDS: Record<LimitType, [number, number, string]> = {
  nodes: [1_000, 1_000_000_000, "nodes"],
  depth: [1, 99, "plies"],
  time: [10, 3_600_000, "milliseconds"],
};

function whole(value: string): number {
  return /^\d+$/.test(value.trim()) ? Number(value.trim()) : Number.NaN;
}

/** Validate a profile form; the server validates again against the engine's options. */
export function buildProfile(form: ProfileForm): { spec?: ProfileSpec; error?: string } {
  if (!form.name.trim()) return { error: "Give the profile a name." };
  const threads = whole(form.threads);
  const hash = whole(form.hashMb);
  const value = whole(form.limitValue);
  const multipv = whole(form.multipv);
  if (!(threads >= 1)) return { error: "Threads must be a whole number of at least 1." };
  if (!(hash >= 1)) return { error: "Hash must be a whole number of megabytes." };
  if (!(multipv >= 1 && multipv <= 10)) return { error: "Lines (MultiPV) must be between 1 and 10." };
  const [lo, hi, unit] = LIMIT_BOUNDS[form.limitType];
  if (!(value >= lo && value <= hi)) {
    return { error: `The limit must be between ${lo.toLocaleString()} and ${hi.toLocaleString()} ${unit}.` };
  }
  return {
    spec: {
      name: form.name.trim(),
      threads,
      hash_mb: hash,
      limit_type: form.limitType,
      limit_value: value,
      multipv,
    },
  };
}

/** Warnings shown before a profile is created; they match the server's reproducibility notes. */
export function profileWarnings(form: ProfileForm): string[] {
  const warnings: string[] = [];
  if (form.limitType === "time") warnings.push("A time limit depends on machine load, so results vary between runs.");
  if (whole(form.threads) > 1) warnings.push("Several search threads explore in a different order on every run.");
  if (whole(form.hashMb) > 256) warnings.push("A large hash uses that much RAM while the engine runs.");
  return warnings;
}

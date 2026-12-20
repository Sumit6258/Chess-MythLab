// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
import type { Classification } from "./types";

/** +0.031, -0.004; a minus sign rather than a hyphen. */
export function signed(value: number | null | undefined, digits = 3): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "n/a";
  const text = Math.abs(value).toFixed(digits);
  if (Number(text) === 0) return (0).toFixed(digits);
  return `${value < 0 ? "\u2212" : "+"}${text}`;
}

/** Expected-score points as percentage points of score: 0.031 -> "3.1 points". */
export function points(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "n/a";
  return `${signed(value * 100, 1)} points`;
}

export function percent(value: number | null | undefined, digits = 0): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "n/a";
  return `${(value * 100).toFixed(digits)}%`;
}

/** A p-value as people read it: 0.0012 -> "0.0012", tiny values -> "< 0.0001". */
export function pValue(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "n/a";
  if (value < 0.0001) return "< 0.0001";
  return value < 0.01 ? value.toFixed(4) : value.toFixed(3);
}

export function interval(pair: readonly [number, number] | null | undefined, digits = 3): string {
  if (!pair) return "n/a";
  return `${signed(pair[0], digits)} to ${signed(pair[1], digits)}`;
}

export const CLASSIFICATION_TONE: Record<Classification, string> = {
  supported: "supported",
  contradicted: "contradicted",
  no_meaningful_difference: "equivalent",
  inconclusive: "inconclusive",
  insufficient_samples: "insufficient",
};

export const BAND_LABELS: Record<string, string> = {
  closed: "Closed",
  semi_open: "Semi-open",
  open: "Open",
  endgame: "Endgame (phase below 0.35)",
  reduced: "Reduced material (0.35 to 0.70)",
  full: "Full material (0.70 and above)",
};

export const SUBGROUP_LABELS: Record<string, string> = {
  openness_band: "Openness",
  phase_band: "Game phase",
};

export function words(value: string): string {
  return value.replace(/_/g, " ");
}

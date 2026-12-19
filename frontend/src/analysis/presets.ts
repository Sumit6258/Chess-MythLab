// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Analysis presets and device-aware defaults for the browser engine.

export type PresetId = "quick" | "standard" | "deep";

export interface Preset {
  id: PresetId;
  label: string;
  description: string;
  /** Search depth in plies; the search also stops at movetimeMs, whichever comes first. */
  depth: number;
  movetimeMs: number;
  /** Lines searched per position: the best move plus alternatives. */
  multipv: number;
}

export const PRESETS: Record<PresetId, Preset> = {
  quick: {
    id: "quick",
    label: "Quick",
    description: "Depth 10, at most 0.3 s a position. Finds clear mistakes; suits phones.",
    depth: 10,
    movetimeMs: 300,
    multipv: 2,
  },
  standard: {
    id: "standard",
    label: "Standard",
    description: "Depth 14, at most 1 s a position. A good balance for most games.",
    depth: 14,
    movetimeMs: 1000,
    multipv: 3,
  },
  deep: {
    id: "deep",
    label: "Deep",
    description: "Depth 18, at most 3 s a position. Slower and more reliable in sharp positions.",
    depth: 18,
    movetimeMs: 3000,
    multipv: 3,
  },
};

export const PRESET_ORDER: PresetId[] = ["quick", "standard", "deep"];

export interface DeviceProfile {
  /** A phone, a low-memory device or a data-saving connection. */
  constrained: boolean;
  hashMb: number;
  defaultPreset: PresetId;
}

interface NavigatorHints {
  deviceMemory?: number;
  hardwareConcurrency?: number;
  connection?: { saveData?: boolean };
}

/** Choose a hash size and default preset from what the browser says about the device. */
export function deviceProfile(
  nav: NavigatorHints | undefined = typeof navigator === "undefined" ? undefined : (navigator as NavigatorHints),
  coarsePointer: boolean = typeof window !== "undefined" && window.matchMedia?.("(pointer: coarse)").matches === true,
): DeviceProfile {
  const lowMemory = nav?.deviceMemory !== undefined && nav.deviceMemory <= 4;
  const fewCores = nav?.hardwareConcurrency !== undefined && nav.hardwareConcurrency <= 4;
  const saveData = nav?.connection?.saveData === true;
  const constrained = coarsePointer || lowMemory || fewCores || saveData;
  return { constrained, hashMb: constrained ? 16 : 64, defaultPreset: constrained ? "quick" : "standard" };
}

/** An upper estimate of the review time in seconds: every position may use its full time. */
export function estimateSeconds(positions: number, preset: Preset): number {
  return Math.ceil((positions * preset.movetimeMs) / 1000);
}

export function formatDuration(seconds: number): string {
  if (seconds < 60) return `${seconds} s`;
  const minutes = Math.round(seconds / 60);
  return minutes < 60 ? `${minutes} min` : `${Math.floor(minutes / 60)} h ${minutes % 60} min`;
}

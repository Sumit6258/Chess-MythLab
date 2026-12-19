// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Pure helpers for the Position Foundry page. Unit-tested without a DOM.

import type { DatasetKind, Job, PositionFilters } from "../types/api";

// ------------------------------------------------------------------ dataset form

export interface FormState {
  kind: DatasetKind;
  name: string;
  path: string;
  maxGames: string;
  skipOpeningPlies: string;
  perGame: string;
  minGap: string;
  games: string;
  minPlies: string;
  maxPlies: string;
  seed: string;
  fenText: string;
  sourceDatasetId: string;
  sourceQuietOnly: boolean;
}

export const initialForm: FormState = {
  kind: "pgn",
  name: "",
  path: "",
  maxGames: "",
  skipOpeningPlies: "10",
  perGame: "4",
  minGap: "4",
  games: "1000",
  minPlies: "10",
  maxPlies: "120",
  seed: "0",
  fenText: "",
  sourceDatasetId: "",
  sourceQuietOnly: true,
};

/** Parse a whole number; "" is undefined, anything else invalid is NaN. */
export function wholeNumber(value: string): number | undefined {
  const trimmed = value.trim();
  if (trimmed === "") return undefined;
  return /^-?\d+$/.test(trimmed) ? Number(trimmed) : Number.NaN;
}

type Built = { params: Record<string, unknown>; error?: undefined } | { params?: undefined; error: string };

export interface BuildOptions {
  /** Use this uploaded file instead of a path (public server). */
  uploadId?: string;
  /** The public server needs the size of a PGN dataset to be known in advance. */
  requireMaxGames?: boolean;
}

/** Convert form fields to API parameters, or explain what is wrong. The server validates again. */
export function buildParams(form: FormState, options: BuildOptions = {}): Built {
  if (!form.name.trim()) return { error: "Give the dataset a name." };
  const seed = wholeNumber(form.seed) ?? 0;
  const perGame = wholeNumber(form.perGame) ?? 4;
  if (Number.isNaN(seed) || seed < 0) return { error: "The seed must be a non-negative whole number." };
  if (Number.isNaN(perGame) || perGame < 1) return { error: "Positions per game must be at least 1." };
  switch (form.kind) {
    case "pgn": {
      if (options.uploadId === undefined && !form.path.trim()) {
        return { error: "Enter the path of a .pgn or .pgn.zst file on this computer." };
      }
      const maxGames = wholeNumber(form.maxGames);
      if (options.requireMaxGames && maxGames === undefined) {
        return { error: "Set 'max games' so the size of the dataset is known in advance." };
      }
      const skip = wholeNumber(form.skipOpeningPlies) ?? 10;
      const gap = wholeNumber(form.minGap) ?? 4;
      if ([maxGames ?? 1, skip, gap].some((n) => Number.isNaN(n) || n < 0)) {
        return { error: "Max games, skipped plies and gap must be whole numbers." };
      }
      return {
        params: {
          kind: "pgn",
          ...(options.uploadId === undefined ? { path: form.path.trim() } : { upload_id: options.uploadId }),
          max_games: maxGames ?? null,
          skip_opening_plies: skip,
          max_per_game: perGame,
          min_gap_plies: Math.max(1, gap),
          seed,
        },
      };
    }
    case "random": {
      const games = wholeNumber(form.games);
      const minPlies = wholeNumber(form.minPlies);
      const maxPlies = wholeNumber(form.maxPlies);
      if ([games, minPlies, maxPlies].some((n) => n === undefined || Number.isNaN(n) || n < 1)) {
        return { error: "Games and ply limits must be whole numbers of at least 1." };
      }
      if ((minPlies as number) > (maxPlies as number)) return { error: "Minimum plies cannot exceed maximum plies." };
      return {
        params: { kind: "random", games, min_plies: minPlies, max_plies: maxPlies, max_per_game: perGame, seed },
      };
    }
    case "fen_list":
      if (!form.fenText.trim()) return { error: "Paste at least one FEN, one per line." };
      return { params: { kind: "fen_list", text: form.fenText } };
    case "transform":
      if (!form.sourceDatasetId) return { error: "Choose the dataset to transform." };
      return {
        params: {
          kind: "transform",
          source_dataset_id: form.sourceDatasetId,
          transform: "colour_swap",
          filters: form.sourceQuietOnly ? { quiet_only: true } : {},
        },
      };
  }
}

// ------------------------------------------------------------------ filters

/** Text-field form of the filters, so half-typed numbers never reach the API. */
export interface FilterDraft {
  phaseMin: string;
  phaseMax: string;
  opennessMin: string;
  opennessMax: string;
  balanceMin: string;
  balanceMax: string;
  passedMin: string;
  qualityMin: string;
  signature: string;
  sideToMove: "" | "w" | "b";
  bishopPair: "" | NonNullable<PositionFilters["bishop_pair"]>;
  quietOnly: boolean;
  excludeCheck: boolean;
}

export const emptyDraft: FilterDraft = {
  phaseMin: "",
  phaseMax: "",
  opennessMin: "",
  opennessMax: "",
  balanceMin: "",
  balanceMax: "",
  passedMin: "",
  qualityMin: "",
  signature: "",
  sideToMove: "",
  bishopPair: "",
  quietOnly: false,
  excludeCheck: false,
};

function decimal(value: string): number | undefined {
  const trimmed = value.trim();
  if (trimmed === "") return undefined;
  const n = Number(trimmed);
  return Number.isFinite(n) ? n : Number.NaN;
}

/** Validate a draft and convert it to API filters; balance is entered in pawns, sent in centipawns. */
export function draftToFilters(draft: FilterDraft): { filters?: PositionFilters; error?: string } {
  const unit = [
    ["Phase", decimal(draft.phaseMin), decimal(draft.phaseMax)],
    ["Openness", decimal(draft.opennessMin), decimal(draft.opennessMax)],
  ] as const;
  for (const [label, lo, hi] of unit) {
    for (const v of [lo, hi])
      if (v !== undefined && (Number.isNaN(v) || v < 0 || v > 1))
        return { error: `${label} values must be between 0 and 1.` };
    if (lo !== undefined && hi !== undefined && lo > hi) return { error: `${label} minimum exceeds its maximum.` };
  }
  const balanceMin = decimal(draft.balanceMin);
  const balanceMax = decimal(draft.balanceMax);
  if ([balanceMin, balanceMax].some((v) => v !== undefined && Number.isNaN(v)))
    return { error: "Material balance must be a number of pawns." };
  if (balanceMin !== undefined && balanceMax !== undefined && balanceMin > balanceMax)
    return { error: "Balance minimum exceeds its maximum." };
  const quality = decimal(draft.qualityMin);
  if (quality !== undefined && (Number.isNaN(quality) || quality < 0 || quality > 1))
    return { error: "Quality must be between 0 and 1." };
  const passed = wholeNumber(draft.passedMin);
  if (passed !== undefined && (Number.isNaN(passed) || passed < 0))
    return { error: "Passed pawns must be a whole number." };
  const signature = draft.signature.trim().toUpperCase();
  if (signature && !/^[KQRBNP-]+$/.test(signature))
    return { error: "A material signature uses only K Q R B N P and one hyphen." };

  const filters: PositionFilters = {
    phase_min: unit[0][1],
    phase_max: unit[0][2],
    openness_min: unit[1][1],
    openness_max: unit[1][2],
    balance_min: balanceMin === undefined ? undefined : Math.round(balanceMin * 100),
    balance_max: balanceMax === undefined ? undefined : Math.round(balanceMax * 100),
    quality_min: quality,
    passed_pawns_min: passed,
    material_signature: signature || undefined,
    side_to_move: draft.sideToMove || undefined,
    bishop_pair: draft.bishopPair || undefined,
    quiet_only: draft.quietOnly || undefined,
    exclude_check: draft.excludeCheck || undefined,
  };
  for (const key of Object.keys(filters) as (keyof PositionFilters)[])
    if (filters[key] === undefined) delete filters[key];
  return { filters };
}

export const PRESETS: { label: string; draft: FilterDraft }[] = [
  { label: "All positions", draft: emptyDraft },
  { label: "Experiment-ready (quiet, quality 0.7+)", draft: { ...emptyDraft, quietOnly: true, qualityMin: "0.7" } },
  {
    label: "Open middlegames",
    draft: { ...emptyDraft, quietOnly: true, opennessMin: "0.6", phaseMin: "0.3", phaseMax: "0.8" },
  },
  { label: "Both sides keep the bishop pair", draft: { ...emptyDraft, quietOnly: true, bishopPair: "both" } },
  { label: "Endgames with a passed pawn", draft: { ...emptyDraft, phaseMax: "0.3", passedMin: "1" } },
  { label: "Roughly balanced material", draft: { ...emptyDraft, balanceMin: "-1", balanceMax: "1" } },
];

// ------------------------------------------------------------------ jobs and formatting

export const isActive = (job: Job): boolean => job.status === "queued" || job.status === "running";
export const isResumable = (job: Job): boolean => ["interrupted", "cancelled", "failed"].includes(job.status);

export function formatBytes(bytes: number): string {
  if (bytes >= 1024 ** 3) return `${(bytes / 1024 ** 3).toFixed(2)} GB`;
  if (bytes >= 1024 ** 2) return `${(bytes / 1024 ** 2).toFixed(1)} MB`;
  return `${Math.max(1, Math.round(bytes / 1024))} KB`;
}

/** "12.4 MB of 40.0 MB" for byte progress, "350 of 1,000 games" otherwise. */
export function progressLabel(job: Job): string {
  const { progress_done: done, progress_total: total, progress_unit: unit } = job;
  if (job.status === "queued") return "waiting for the worker";
  if (unit === "bytes")
    return total ? `${formatBytes(done)} of ${formatBytes(total)} read` : `${formatBytes(done)} read`;
  const noun = unit ?? "units";
  return total ? `${done.toLocaleString()} of ${total.toLocaleString()} ${noun}` : `${done.toLocaleString()} ${noun}`;
}

export const percent = (share: number | undefined): string =>
  share === undefined ? "n/a" : `${(share * 100).toFixed(1)}%`;

/**
 * What kind of evidence a dataset holds, in words a visitor understands. Synthetic
 * positions are for testing the tools and are never presented as real-game evidence.
 */
export const DATASET_TYPES: Record<string, { label: string; description: string; synthetic: boolean }> = {
  pgn: {
    label: "Real games",
    description: "Positions sampled from recorded games (PGN).",
    synthetic: false,
  },
  fen_list: {
    label: "Imported positions",
    description: "Specific positions pasted or uploaded as FEN, one per line.",
    synthetic: false,
  },
  random: {
    label: "Synthetic",
    description: "Positions from random legal moves. Useful for testing the tools, never evidence about real games.",
    synthetic: true,
  },
  transform: {
    label: "Derived",
    description: "Built from another dataset, for example with colours swapped. Marked as constructed.",
    synthetic: false,
  },
};

export function datasetType(kind: string) {
  return DATASET_TYPES[kind] ?? { label: kind, description: "", synthetic: false };
}

/** Who a dataset belongs to, shown only where it can differ (public mode): curated, or private to the account. */
export function ownerLabel(owner: string | undefined, publicMode: boolean): string | null {
  if (!publicMode) return null;
  return owner === "public" ? "Curated" : owner === "user" ? "Private" : null;
}

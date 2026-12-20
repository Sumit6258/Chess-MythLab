// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// The public site's research catalogue: static JSON written by `mythlab publish`
// in the local research lab (backend/mythlab/publish.py) and served with the
// site from /research/. These are the only files the public site fetches. A
// missing catalogue means nothing is published yet, which is shown as such.

import type { Classification, EvidenceMethod, EvidenceResults } from "../evidence/types";

export const CATALOGUE_FORMAT = "chess-mythlab-research-catalogue";
export const REPORT_FORMAT = "chess-mythlab-experiment-report";
export const FORMAT_VERSION = 1;
/** Report formats this site reads: 1 (plan only) and 2 (adds the analysis). */
export const REPORT_FORMAT_VERSIONS: readonly number[] = [1, 2];

export type OriginType = "real_games" | "imported_positions" | "synthetic" | "derived";

export interface CatalogueDataset {
  id: string;
  name: string;
  origin_type: OriginType;
  source: string | null;
  source_url: string | null;
  licence: string | null;
  source_date: string | null;
  processing: string | null;
  notes: string | null;
  position_count: number;
  game_count: number | null;
  seed: number;
  derived_from: string | null;
  input_sha256: string | null;
  created_at: string | null;
  published_at: string;
  report: string | null;
}

export interface CatalogueExperiment {
  id: string;
  hypothesis_id: string;
  version: number;
  title: string;
  question: string;
  status: "awaiting_evaluation" | "evaluated";
  classification?: Classification;
  label?: string;
  further_investigation?: boolean;
  unit_count: number;
  datasets: string[];
  locked_at: string | null;
  published_at: string;
  report: string;
}

export interface Catalogue {
  format: typeof CATALOGUE_FORMAT;
  format_version: number;
  generated_at: string | null;
  software: string | null;
  datasets: CatalogueDataset[];
  experiments: CatalogueExperiment[];
}

export interface ExperimentReport {
  format: typeof REPORT_FORMAT;
  format_version: number;
  id: string;
  hypothesis_id: string;
  version: number;
  title: string;
  question: string;
  status: "awaiting_evaluation" | "evaluated";
  published_at: string;
  locked_at: string | null;
  spec_sha256: string | null;
  template: { id: string; version: number };
  design: string | null;
  claim: { statement?: string; compare?: string[]; direction?: string };
  arms: { id: string; label: string }[];
  metric: { primary?: string; secondary?: string[] };
  decision: { interval?: number; rope?: number[]; min_units?: number; multiple_comparisons?: string; subgroups?: string[] };
  sample: { n_units?: number; seed?: number; max_units_per_group?: number };
  population: { datasets: string[]; origin: string[]; filters: Record<string, unknown>; constructed_position_checks: string[] };
  evaluator: { engine?: string; profile?: string };
  lock_report: {
    units_requested?: number;
    units_drawn?: number;
    candidates_examined?: number;
    exhausted_population?: boolean;
    counts?: Record<string, number>;
    rejected?: Record<string, number>;
  };
  unit_count: number;
  positions: { pair_id: string; arm: string; fen: string; position_id: string; origin: string }[];
  results: EvidenceResults | null;
  method?: EvidenceMethod | null;
  analysis?: {
    id: string;
    created_at: string;
    code_version: string;
    run_id: string;
    sensitivity_run_id: string | null;
  } | null;
}

export const EMPTY_CATALOGUE: Catalogue = {
  format: CATALOGUE_FORMAT,
  format_version: FORMAT_VERSION,
  generated_at: null,
  software: null,
  datasets: [],
  experiments: [],
};

export class CatalogueError extends Error {}

const REPORT_PATH = /^experiments\/[A-Za-z0-9._-]{1,40}\.json$/;

function researchUrl(path: string): string {
  const base = import.meta.env.BASE_URL || "/";
  return `${base.endsWith("/") ? base : `${base}/`}research/${path}`;
}

/** Fetch a research file. Null when it does not exist (404, or a host answering with its HTML page). */
async function fetchJson(path: string, signal?: AbortSignal): Promise<unknown> {
  const res = await fetch(researchUrl(path), { signal, headers: { Accept: "application/json" } });
  if (res.status === 404) return null;
  if (!res.ok) throw new CatalogueError(`The research file ${path} could not be loaded (status ${res.status}).`);
  const text = await res.text();
  if (/^\s*</.test(text)) return null;
  try {
    return JSON.parse(text) as unknown;
  } catch {
    throw new CatalogueError(`The research file ${path} is not valid JSON.`);
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/** Check the parts the pages rely on; anything else in the file is ignored. */
export function parseCatalogue(value: unknown): Catalogue {
  if (value === null) return EMPTY_CATALOGUE;
  if (!isRecord(value) || value.format !== CATALOGUE_FORMAT) {
    throw new CatalogueError("The research catalogue is not in the expected format.");
  }
  if (value.format_version !== FORMAT_VERSION) {
    throw new CatalogueError(`The research catalogue uses format version ${String(value.format_version)}, which this site does not read.`);
  }
  const datasets = Array.isArray(value.datasets) ? value.datasets.filter(isRecord) : [];
  const experiments = Array.isArray(value.experiments) ? value.experiments.filter(isRecord) : [];
  return {
    ...(value as unknown as Catalogue),
    datasets: datasets.filter((d) => typeof d.id === "string" && typeof d.name === "string") as unknown as CatalogueDataset[],
    experiments: experiments.filter(
      (e) => typeof e.id === "string" && typeof e.report === "string" && REPORT_PATH.test(e.report),
    ) as unknown as CatalogueExperiment[],
  };
}

export async function loadCatalogue(signal?: AbortSignal): Promise<Catalogue> {
  return parseCatalogue(await fetchJson("catalogue.json", signal));
}

export async function loadReport(path: string, signal?: AbortSignal): Promise<ExperimentReport> {
  if (!REPORT_PATH.test(path)) throw new CatalogueError("Not a published report.");
  const value = await fetchJson(path, signal);
  if (!isRecord(value) || value.format !== REPORT_FORMAT) {
    throw new CatalogueError("This report is not available.");
  }
  if (typeof value.format_version !== "number" || !REPORT_FORMAT_VERSIONS.includes(value.format_version)) {
    throw new CatalogueError("This report uses a format this site does not read.");
  }
  return value as unknown as ExperimentReport;
}

export const ORIGIN_LABELS: Record<OriginType, string> = {
  real_games: "Real games",
  imported_positions: "Imported positions",
  synthetic: "Synthetic",
  derived: "Derived",
};

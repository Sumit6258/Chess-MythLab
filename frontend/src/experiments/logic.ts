// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Pure helpers for the experiment builder. Every rule that matters is enforced
// on the server; these only shape what the page shows and sends.

import type {
  Experiment,
  ExperimentSpec,
  ExperimentTemplate,
  Job,
  ParameterValue,
  ParseResult,
  PopulationCount,
} from "../types/api";

/** Template defaults, overlaid with whatever the parser set that the template accepts. */
export function initialParameters(
  template: ExperimentTemplate,
  parsed?: ParseResult | null,
): Record<string, ParameterValue> {
  const out: Record<string, ParameterValue> = {};
  for (const [name, parameter] of Object.entries(template.parameters)) {
    const given = parsed && parsed.template === template.id ? parsed.parameters[name] : undefined;
    out[name] = given !== undefined && parameter.values.includes(given) ? given : parameter.default;
  }
  return out;
}

/** Select options carry strings; give the server the template's own typed value back. */
export function parameterFromInput(template: ExperimentTemplate, name: string, raw: string): ParameterValue {
  const values = template.parameters[name]?.values ?? [];
  return values.find((v) => String(v) === raw) ?? raw;
}

const PIECE_NAMES: Record<string, string> = { B: "bishop", N: "knight" };

/** "f4": "B>N" becomes "bishop on f4 became a knight"; "e5": "N:a5>e5" becomes "knight a5 to e5". */
export function describeChange(square: string, change: string): string {
  const swap = /^([A-Z])>([A-Z])$/.exec(change);
  if (swap) {
    return `${PIECE_NAMES[swap[1] ?? ""] ?? swap[1]} on ${square} became a ${PIECE_NAMES[swap[2] ?? ""] ?? swap[2]}`;
  }
  const move = /^([A-Z]):([a-h][1-8])>([a-h][1-8])$/.exec(change);
  if (move) return `${PIECE_NAMES[move[1] ?? ""] ?? move[1]} moved ${move[2]} to ${move[3]}`;
  return `${square}: ${change}`;
}

export function describeChanges(changed: Record<string, string>): string {
  const parts = Object.entries(changed).map(([square, change]) => describeChange(square, change));
  return parts.length ? parts.join("; ") : "original position";
}

/** Why a lock cannot be requested yet, or null when it can. */
export function lockBlocker(
  experiment: Experiment,
  count: PopulationCount | null,
  evaluatorUsable: boolean | null,
): string | null {
  if (experiment.status !== "draft") return "This experiment is already locked.";
  if (evaluatorUsable === false) return "The engine profile cannot evaluate a locked experiment.";
  const spec = experiment.spec;
  if (count && spec && count.max_units_given_group_limit < spec.decision.min_units) {
    return (
      `At most ${count.max_units_given_group_limit.toLocaleString()} units are possible before the position ` +
      `checks, fewer than the ${spec.decision.min_units.toLocaleString()} the decision settings require.`
    );
  }
  return null;
}

export interface DecisionInput {
  ropeHalfWidth: number;
  interval: number;
  minUnits: number;
  nUnits: number;
  seed: number;
  maxPerGroup: number;
}

export function decisionInput(spec: ExperimentSpec): DecisionInput {
  return {
    ropeHalfWidth: spec.decision.rope[1],
    interval: spec.decision.interval,
    minUnits: spec.decision.min_units,
    nUnits: spec.sample.n_units,
    seed: spec.sample.seed,
    maxPerGroup: spec.sample.max_units_per_group,
  };
}

/** A copy of the spec with the decision and sample settings replaced. */
export function withDecision(spec: ExperimentSpec, input: DecisionInput): ExperimentSpec {
  return {
    ...spec,
    sample: { ...spec.sample, n_units: input.nUnits, seed: input.seed, max_units_per_group: input.maxPerGroup },
    decision: {
      ...spec.decision,
      interval: input.interval,
      rope: [-input.ropeHalfWidth, input.ropeHalfWidth],
      min_units: input.minUnits,
    },
  };
}

export function decisionProblems(input: DecisionInput, maxUnits: number | null): string[] {
  const problems: string[] = [];
  if (!(input.ropeHalfWidth > 0 && input.ropeHalfWidth <= 0.2)) {
    problems.push("The ROPE half-width must be above 0 and at most 0.20 expected score.");
  }
  if (!(input.interval >= 0.8 && input.interval <= 0.99)) problems.push("The interval must be between 0.80 and 0.99.");
  if (!Number.isInteger(input.nUnits) || input.nUnits < 10 || input.nUnits > 20000) {
    problems.push("Units must be a whole number from 10 to 20,000.");
  }
  if (maxUnits !== null && input.nUnits > maxUnits) {
    problems.push(`At most ${maxUnits.toLocaleString()} units per experiment are allowed here.`);
  }
  if (!Number.isInteger(input.minUnits) || input.minUnits < 10 || input.minUnits > input.nUnits) {
    problems.push("Minimum units must be at least 10 and no more than the units requested.");
  }
  if (!Number.isInteger(input.seed) || input.seed < 0) problems.push("The seed must be a whole number of 0 or more.");
  if (!Number.isInteger(input.maxPerGroup) || input.maxPerGroup < 1 || input.maxPerGroup > 50) {
    problems.push("Units per group must be a whole number from 1 to 50.");
  }
  return problems;
}

export const shortSha = (sha: string | null): string => (sha ? `${sha.slice(0, 12)}…` : "none");

/** The outcome of a finished lock job, read from its result. */
export function lockOutcome(job: Job): { done: boolean; locked: boolean; message: string | null } {
  if (job.status === "queued" || job.status === "running") return { done: false, locked: false, message: null };
  if (job.status !== "completed") {
    return { done: true, locked: false, message: job.status_reason ?? `The lock job ended as ${job.status}.` };
  }
  const result = job.result ?? {};
  const locked = result.locked === true;
  const message = typeof result.message === "string" ? result.message : null;
  return { done: true, locked, message };
}

/** Stored positions arrive as one row per arm; group them back into units. */
export function groupByUnit<T extends { pair_id: string; arm: string }>(rows: T[]): [string, Record<string, T>][] {
  const units = new Map<string, Record<string, T>>();
  for (const row of rows) {
    const unit = units.get(row.pair_id) ?? {};
    unit[row.arm] = row;
    units.set(row.pair_id, unit);
  }
  return [...units.entries()];
}

/** Template ids read as words in lists: "minor_piece_pair_substitution" stays exact elsewhere. */
export function templateTitle(templates: ExperimentTemplate[], id: string): string {
  return templates.find((t) => t.id === id)?.title ?? id;
}

const PLAIN_VALUES: Record<string, Record<string, string>> = {
  openness: { any: "Any", open: "Open", semi_open: "Semi-open", closed: "Closed" },
  phase: { any: "Any", opening: "Opening", middlegame: "Middlegame", endgame: "Endgame" },
  queens: { any: "Either", present: "Queens on the board", absent: "Queens off the board" },
  quiet: { true: "Yes", false: "No" },
};

function armLabel(template: ExperimentTemplate, id: string): string {
  const label = template.arms.find((a) => a.id === id)?.label ?? id;
  return label.replace(/\s*\(original position\)$/i, "");
}

/** The two arms a template compares, given its parameters. */
export function comparedArms(template: ExperimentTemplate, parameters: Record<string, ParameterValue>): [string, string] {
  const compare = parameters.compare;
  if (typeof compare === "string" && compare.includes("_vs_")) {
    const [a, b] = compare.split("_vs_");
    return [a ?? "", b ?? ""];
  }
  const fixed = template.compare;
  return [fixed?.[0] ?? template.arms[0]?.id ?? "", fixed?.[1] ?? template.arms[1]?.id ?? ""];
}

/** A template parameter value in words, for select options. */
export function valueText(
  template: ExperimentTemplate,
  name: string,
  value: ParameterValue,
  parameters: Record<string, ParameterValue>,
): string {
  if (name === "compare" && typeof value === "string" && value.includes("_vs_")) {
    const [a, b] = value.split("_vs_");
    return `${armLabel(template, a ?? "")} vs ${armLabel(template, b ?? "")}`;
  }
  if (name === "direction") {
    const [a, b] = comparedArms(template, parameters).map((id) => armLabel(template, id));
    if (value === "greater") return `${a} scores higher than ${b}`;
    if (value === "less") return `${a} scores lower than ${b}`;
    return "Either way (no claimed direction)";
  }
  if (name === "eval_window_cp") {
    return typeof value === "number" ? `Within ${value / 100} pawns` : "No limit";
  }
  const words = PLAIN_VALUES[name]?.[String(value)];
  return words ?? String(value).replaceAll("_", " ");
}

/** Origins that match the chosen datasets: games give game positions, FEN lists give imported ones. */
export function originsFor(kinds: string[], allowed: string[]): string[] {
  const wanted = new Set<string>();
  for (const kind of kinds) {
    if (kind === "pgn") wanted.add("game_derived");
    if (kind === "fen_list") wanted.add("imported_fen");
  }
  const out = allowed.filter((o) => wanted.has(o));
  return out.length ? out : allowed.includes("game_derived") ? ["game_derived"] : allowed.slice(0, 1);
}

// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// The Evidence Engine's result for one experiment, as the local lab stores it
// and as `mythlab publish` copies it into a static report (an allow-listed
// subset of the same shape; optional fields may be absent there).

export type Classification =
  | "supported"
  | "contradicted"
  | "no_meaningful_difference"
  | "inconclusive"
  | "insufficient_samples";

export type Direction = "greater" | "less" | "two_sided";

export interface Decision {
  classification: Classification;
  label: string;
  reasons: string[];
  by_confidence_interval?: Classification;
  by_credible_interval?: Classification;
}

export interface Histogram {
  start: number;
  width: number;
  counts: number[];
}

export interface Descriptive {
  n: number;
  mean?: number;
  median?: number;
  sd?: number;
  min?: number;
  max?: number;
  dz?: number | null;
  histogram?: Histogram;
}

export interface Credible {
  mean?: number;
  low: number;
  high: number;
  p_above_rope?: number;
  p_inside_rope?: number;
  p_below_rope?: number;
}

export interface Measured {
  descriptive: Descriptive;
  games?: number;
  interval_level: number;
  confidence_interval: [number, number];
  credible: Credible;
  sign_flip?: { p: number; method: string; replicates: number };
  wilcoxon?: { statistic: number; p: number; n: number; method: string };
  p_adjusted?: number;
}

export interface ContrastResult extends Measured {
  id: string;
  label: string;
  weights: Record<string, number>;
  direction: Direction;
  primary: boolean;
  mean_score_cp_difference: number | null;
  units_with_cp?: number;
  decision: Decision;
}

export interface SubgroupCell extends Partial<Measured> {
  band: string;
  n: number;
  decision: Decision;
}

export interface ArmSummary {
  id: string;
  label: string;
  mean_expected_score: number | null;
  mean_score_cp: number | null;
}

export interface Counterexample {
  pair_id: string;
  difference: number;
  arms: Record<string, { fen: string | null; expected_score: number }>;
  material_signature?: string | null;
  phase?: number | null;
  openness_index?: number | null;
}

export interface BudgetSensitivity {
  status: "run" | "not_run";
  n?: number;
  mean?: number;
  confidence_interval?: [number, number];
  credible?: { low: number; high: number };
  decision?: Decision;
  agrees?: boolean;
}

export interface Conditions {
  datasets?: string[];
  origin?: string[];
  filters?: Record<string, unknown>;
  evaluator?: {
    kind?: string;
    engine?: string | null;
    binary_sha256?: string | null;
    limit_type?: string | null;
    limit_value?: number | null;
    threads?: number | null;
    hash_mb?: number | null;
    multipv?: number | null;
    options_sent?: Record<string, unknown> | null;
  };
  wdl_sources?: string[];
  trials_stopped_by_time_cap?: number;
  run_id?: string;
  run_finished_at?: string | null;
}

export interface EvidenceResults {
  method_version: number;
  evidence_level: string;
  n_units: number;
  units_expected: number;
  classification: Classification;
  label: string;
  further_investigation: { flag: boolean; reasons: string[] };
  rope: [number, number];
  interval_level: number;
  secondary_interval_level: number;
  evaluation_filter?: { applied: boolean; abs_eval_cp_max?: number; units_before?: number; excluded?: number };
  validation?: { rejected_share: number; rejected?: Record<string, number> };
  arms: ArmSummary[];
  contrasts: ContrastResult[];
  subgroups: Record<string, SubgroupCell[]>;
  sensitivity: {
    budget: BudgetSensitivity;
    openness_thresholds?: { status: string; applies: boolean; note?: string };
  };
  counterexamples: Counterexample[];
  conditions: Conditions;
  notes: string[];
}

export interface EvidenceMethod {
  method_version?: number;
  interval_level?: number;
  rope?: [number, number];
  multiple_comparisons?: string;
  subgroup_min_units?: number;
  bands?: Record<string, Record<string, [number, number]>>;
  bootstrap?: { replicates: number; resampling?: string };
  bayesian_bootstrap?: { replicates: number };
  sign_flip?: { replicates: number };
  seed?: number;
  experiment?: { id?: string; spec_sha256?: string | null };
}

/** Where the result came from, shown under "Reproducibility". */
export interface EvidenceMeta {
  analysisId?: string;
  runId?: string;
  sensitivityRunId?: string | null;
  analysedAt?: string | null;
  codeVersion?: string | null;
  specSha256?: string | null;
}

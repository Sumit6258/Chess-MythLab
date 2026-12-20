// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Types mirroring the backend schemas in backend/app/schemas.

import type { EvidenceMethod, EvidenceResults } from "../evidence/types";

export type Colour = "white" | "black";

export interface LegalMove {
  uci: string;
  san: string;
  from_square: string;
  to_square: string;
  promotion: string | null;
}

export interface PlayedMove {
  ply: number;
  uci: string;
  san: string;
  fen_after: string;
}

export interface Outcome {
  result: string;
  termination: string;
  winner: Colour | null;
}

export interface BoardState {
  fen: string;
  position_id: string;
  turn: Colour;
  fullmove_number: number;
  halfmove_clock: number;
  in_check: boolean;
  check_square: string | null;
  legal_moves: LegalMove[];
  outcome: Outcome | null;
  can_claim_threefold: boolean;
  can_claim_fifty_moves: boolean;
}

export interface BoardStateResponse {
  start_fen: string;
  moves: PlayedMove[];
  state: BoardState;
}

export interface PgnImportResponse extends BoardStateResponse {
  headers: Record<string, string>;
  result: string;
  errors: string[];
  has_variations: boolean;
}

export interface SideFeatures {
  pawns: number;
  knights: number;
  bishops: number;
  rooks: number;
  queens: number;
  material_points: number;
  bishop_pair: boolean;
  isolated_pawns: number;
  doubled_pawns: number;
  passed_pawns: number;
  pawn_islands: number;
  half_open_files: number;
  mobility: number;
  king_ring_attacked: number;
}

export interface PositionFeatures {
  feature_version: number;
  side_to_move: Colour;
  in_check: boolean;
  material_signature: string;
  material_balance_cp: number;
  phase: number;
  open_files: number;
  half_open_files_one_side: number;
  locked_pawn_pairs: number;
  openness_index: number;
  white: SideFeatures;
  black: SideFeatures;
}

export interface FeaturesResponse {
  position_id: string;
  position_key: string;
  features: PositionFeatures;
}

export interface FenProblem {
  code: string;
  message: string;
}

export interface ApiErrorDetail {
  type?: string;
  message?: string;
  problems?: FenProblem[];
  index?: number;
  move?: string;
  retry_after?: number;
}

export interface Finding {
  level: "error" | "warning" | "info";
  message: string;
}

export interface StorageStatus {
  state: string;
  ready: boolean;
  path: string | null;
  message: string;
  free_bytes: number | null;
  total_bytes: number | null;
  same_device_as_repo: boolean | null;
}

export interface Diagnostics {
  system: { name: string; version: string; architecture: string; rosetta_translated: boolean | null };
  python: { version: string; implementation: string; virtualenv_active: boolean };
  cpu: { model: string; logical_cores: number | null; physical_cores: number | null };
  memory: { total_bytes: number; available_bytes: number };
  internal_storage: { free_bytes: number; total_bytes: number };
  data_dir: StorageStatus;
  pytorch: { installed: boolean; version?: string; cuda_available?: boolean };
  stockfish: {
    configured_path: string | null;
    starts: boolean;
    id_name: string | null;
    threads: number;
    hash_mb: number;
  };
  sizes?: {
    venv_bytes: number | null;
    node_modules_bytes: number | null;
    database_bytes: number | null;
    scratch_bytes: number | null;
  };
  verdict: Finding[];
}

export interface About {
  project: string;
  tagline: string;
  version: string;
  owner: string;
  copyright: string;
  footer: string;
  components: { name: string; version: string | null; licence: string }[];
}

// ------------------------------------------------------------------ Position Foundry

export type DatasetKind = "pgn" | "random" | "fen_list" | "transform";
export type DatasetStatus = "building" | "available" | "interrupted" | "cancelled" | "failed" | "removed";

export interface Dataset {
  id: string;
  name: string;
  kind: DatasetKind;
  status: DatasetStatus;
  available: boolean;
  unavailable_reason: string | null;
  row_count: number;
  size_bytes: number;
  seed: number;
  params: Record<string, unknown>;
  parent_dataset_id: string | null;
  job_id: string | null;
  created_at: string;
  updated_at: string;
  /** "local", "public" (curated, read-only for visitors) or "user" (the signed-in visitor's own). */
  owner?: "local" | "public" | "user";
  provenance?: DatasetProvenance | null;
}

export interface DatasetProvenance {
  source_name: string;
  source_url?: string | null;
  licence: string;
  source_date?: string | null;
  retrieved_at?: string | null;
  processing?: string | null;
  notes?: string | null;
}

export interface DatasetDetail extends Dataset {
  manifest: Record<string, unknown> | null;
}

export interface HistogramBin {
  lo: number;
  hi: number;
  count: number;
}

export interface DatasetStats {
  rows: number;
  quiet_share?: number;
  check_share?: number;
  mean_quality?: number;
  mean_phase?: number;
  mean_openness?: number;
  groups?: number;
  distinct_signatures?: number;
  white_to_move_share?: number;
  signature_entropy?: number;
  top_signatures?: { signature: string; count: number; share: number }[];
  positions_per_group?: { mean: number; max: number };
  quality_flags?: Record<string, number>;
  origins?: Record<string, number>;
  histograms?: Record<"phase" | "openness_index" | "quality_score" | "material_balance_cp", HistogramBin[]>;
}

export interface PositionRow {
  row_id: number;
  position_id: string;
  fen: string;
  side_to_move: "w" | "b";
  origin: string;
  source_game_id: string | null;
  source_ply: number | null;
  transform: string | null;
  material_signature: string;
  material_balance_cp: number;
  phase: number;
  openness_index: number;
  bishop_pair_w: boolean;
  bishop_pair_b: boolean;
  passed_pawns_w: number;
  passed_pawns_b: number;
  is_quiet: boolean;
  in_check: boolean;
  quality_score: number;
  quality_flags: string[];
}

export interface PositionPage {
  rows: PositionRow[];
  next_after: number | null;
  matching: number;
}

export interface PositionFilters {
  origin?: string;
  side_to_move?: "w" | "b";
  phase_min?: number;
  phase_max?: number;
  openness_min?: number;
  openness_max?: number;
  balance_min?: number;
  balance_max?: number;
  material_signature?: string;
  quiet_only?: boolean;
  exclude_check?: boolean;
  bishop_pair?: "white" | "black" | "either" | "both" | "none";
  passed_pawns_min?: number;
  quality_min?: number;
}

export type JobStatus = "queued" | "running" | "completed" | "failed" | "cancelled" | "interrupted";

export interface Job {
  id: string;
  type: string;
  payload: Record<string, unknown>;
  status: JobStatus;
  status_reason: string | null;
  progress_done: number;
  progress_total: number | null;
  progress_unit: string | null;
  progress_percent: number | null;
  progress_note: string | null;
  cancel_requested: boolean;
  attempt: number;
  result: Record<string, unknown> | null;
  peak_rss_mb: number | null;
  created_at: string | null;
  finished_at: string | null;
}

export interface JobsResponse {
  worker: { alive: boolean; pid: number | null; current_job: string | null };
  jobs: Job[];
}

// ------------------------------------------------------------------ Engines

export type LimitType = "nodes" | "depth" | "time";
export type OptionValue = string | number | boolean;

export interface EngineProfile {
  id: string;
  engine_id: string;
  name: string;
  threads: number;
  hash_mb: number;
  limit_type: LimitType;
  limit_value: number;
  multipv: number;
  extra_options: Record<string, OptionValue>;
  sent_options: Record<string, OptionValue>;
  reproducible: boolean;
  reproducibility_notes: string[];
  created_at: string | null;
  used_at: string | null;
}

export interface EngineOption {
  type: "check" | "spin" | "combo" | "button" | "string";
  default: OptionValue | null;
  min: number | null;
  max: number | null;
  var: string[];
}

export interface EngineCheck {
  id: string;
  engine_id: string;
  profile_id: string;
  kind: "bench" | "determinism";
  job_id: string | null;
  passed: boolean | null;
  summary: string;
  result: Record<string, unknown>;
  created_at: string | null;
}

export interface Engine {
  id: string;
  display_name: string;
  uci_id_name: string;
  uci_id_author: string;
  /** Absent on the public server, which never shows server paths. */
  binary_path?: string;
  binary_sha256: string;
  status: "active" | "retired";
  registered_at: string | null;
  last_ok_at: string | null;
  last_error: string | null;
  profiles: EngineProfile[];
  options?: Record<string, EngineOption>;
  checks?: EngineCheck[];
}

export interface EngineCandidate {
  path: string;
  resolved: string;
  source: string;
  executable: boolean;
}

export interface ProfileSpec {
  name: string;
  threads: number;
  hash_mb: number;
  limit_type: LimitType;
  limit_value: number;
  multipv: number;
  extra_options?: Record<string, OptionValue>;
}

export interface AnalysisLine {
  multipv: number;
  score_cp: number | null;
  score_mate: number | null;
  white_cp: number | null;
  white_mate: number | null;
  wdl: [number, number, number] | null;
  wdl_source: "engine" | "model_sf" | null;
  expected_score: number | null;
  depth: number | null;
  seldepth: number | null;
  nodes: number | null;
  nps: number | null;
  time_ms: number | null;
  best_move: string | null;
  pv_uci: string[];
  pv_san: string[];
}

export interface AnalysisResult {
  fen: string;
  turn: Colour;
  engine: { id: string; display_name: string; uci_id_name: string; binary_sha256: string };
  profile: EngineProfile;
  limit: { type: LimitType; value: number; cap_seconds: number };
  multipv: number;
  options_sent: Record<string, OptionValue>;
  lines: AnalysisLine[];
  wall_ms: number;
  stopped_by: "limit" | "time_cap";
  reproducible: boolean;
  reproducibility_notes: string[];
  notes: string[];
  engine_peak_rss_mb: number;
  restarts: number;
}

// ------------------------------------------------------------------ public mode

export interface PublicLimits {
  requests_per_minute: number;
  analyses_per_minute: number;
  analyses_per_day: number;
  analysis_max_nodes: number;
  analysis_max_lines: number;
  datasets: number;
  positions_per_dataset: number;
  experiments: number;
  units_per_experiment: number;
  storage_bytes: number;
  upload_bytes: number;
  queued_jobs: number;
  job_runs_per_day: number;
  job_max_minutes: number;
}

export interface AccountUser {
  login: string;
  status: "active" | "pending_deletion";
  created_at: string;
  deletion_requested_at: string | null;
  permanent_deletion_at: string | null;
}

export interface SessionInfo {
  mode: "local" | "public";
  signed_in: boolean;
  user: AccountUser | null;
  sign_in_available: boolean;
  limits: PublicLimits | null;
  privacy: { deletion_grace_days: number; backup_retention_days: number; session_days: number } | null;
}

/** Where the games of a file the lab imported itself came from (local lab only). */
export interface UploadSource {
  kind: string;
  source_name: string;
  source_url: string | null;
  licence: string;
  redistribution: string;
  username?: string;
  months?: string[];
  games?: number;
  retrieved_at?: string;
}

export interface Upload {
  id: string;
  filename: string;
  size_bytes: number;
  sha256: string;
  status: string;
  created_at: string;
  source?: UploadSource;
}

// ------------------------------------------------------------------ Chess.com imports (local lab)

export type ChessComTimeClass = "bullet" | "blitz" | "rapid" | "daily";

export interface ChessComInfo {
  source_name: string;
  contact_configured: boolean;
  max_months: number;
  max_games: number;
  time_classes: ChessComTimeClass[];
  redistribution: string;
}

export interface ChessComImportRequest {
  username: string;
  first_month: string;
  last_month: string;
  time_classes: ChessComTimeClass[] | null;
  rated_only: boolean;
  max_games: number;
  dataset: { name: string; max_per_game: number } | null;
}

export interface AccountInfo {
  user: AccountUser;
  limits: PublicLimits;
  usage: { datasets: number; storage_bytes: number; analyses_today: number; job_runs_today: number };
  uploads: Upload[];
}

// ------------------------------------------------------------------ Experiments (Phase 4)

export type ParameterValue = string | number | boolean;

export interface TemplateParameter {
  label: string;
  values: ParameterValue[];
  default: ParameterValue;
}

export interface TemplateArm {
  id: string;
  label: string;
  transform: Record<string, unknown> | null;
}

export interface ExperimentTemplate {
  id: string;
  version: number;
  title: string;
  principle: string;
  description: string;
  owner: string;
  parameters: Record<string, TemplateParameter>;
  arms: TemplateArm[];
  compare: string[] | null;
  claim_statement: string;
  fixed_filters: Record<string, unknown>;
  constructed_position_checks: string[];
  origins: string[];
}

export interface VocabularyEntry {
  concept: string;
  phrases: string[];
  sets: Record<string, ParameterValue | null>;
  definition: string;
}

export interface Vocabulary {
  version: number;
  entries: VocabularyEntry[];
  ignore: string[];
}

export interface ConceptMatch {
  phrase: string;
  start: number;
  end: number;
  concept: string;
  definition: string;
  sets: Record<string, ParameterValue | null>;
}

export interface UnsupportedPhrase {
  phrase: string;
  start: number;
  end: number;
  suggestions: string[];
}

export interface ParseResult {
  text: string;
  template: string | null;
  parameters: Record<string, ParameterValue>;
  claim: { direction: string | null; first_arm: string } | null;
  concepts: ConceptMatch[];
  unsupported: UnsupportedPhrase[];
  messages: string[];
}

export interface Evaluator {
  profile_id: string;
  name: string;
  engine: string | null;
  limit: string;
  usable: boolean;
  reason: string | null;
}

/** The stored spec. Validated on the server; the builder edits the decision settings. */
export interface ExperimentSpec {
  spec_version: number;
  hypothesis_id: string;
  title: string;
  question: string;
  template: string;
  template_version: number;
  claim: { statement: string; direction: "greater" | "less" | "two_sided"; compare: [string, string] };
  design: string;
  arms: TemplateArm[];
  population: {
    datasets: string[];
    origin: string[];
    filters: Record<string, unknown>;
    constructed_position_checks: string[];
  };
  evaluator: { kind: "engine"; engine_profile_id: string };
  metric: { primary: string; secondary: string[] };
  sample: { n_units: number; seed: number; max_units_per_group: number };
  decision: {
    interval: number;
    rope: [number, number];
    allow_asymmetric_rope?: boolean;
    min_units: number;
    subgroups: string[];
    multiple_comparisons: string;
  };
}

export interface LockReport {
  counts: Record<string, number>;
  rejected: Record<string, number>;
  candidates_examined: number;
  units_requested: number;
  units_drawn: number;
  exhausted_population: boolean;
  evaluator: { engine?: string; profile?: string };
}

export interface Experiment {
  id: string;
  hypothesis_id: string;
  version: number;
  title: string;
  template: string;
  template_version: number;
  question: string;
  status: "draft" | "locked";
  owner: "local" | "public" | "user";
  spec_sha256: string | null;
  unit_count: number;
  parent_version_id: string | null;
  created_at: string;
  updated_at: string;
  locked_at: string | null;
  lock_report: LockReport | null;
  spec?: ExperimentSpec;
}

export interface CreateExperimentBody {
  template_id: string;
  template_version?: number | null;
  parameters: Record<string, ParameterValue>;
  title?: string | null;
  question: string;
  datasets: string[];
  origins: string[];
  engine_profile_id: string;
  n_units: number;
  seed: number;
  max_units_per_group: number;
}

export interface PopulationCount {
  rows_scanned: number;
  after_stored_column_filters: number;
  eligible: number;
  groups: number;
  max_units_given_group_limit: number;
  n_units_requested: number;
  deferred_filters: string[];
  note: string;
}

export interface UnitArm {
  fen: string;
  position_id: string;
  changed: Record<string, string>;
}

export interface PreviewUnit {
  pair_id: string;
  position_id: string;
  dataset_id: string;
  group_id: string;
  origin: string;
  owner: "w" | "b";
  arms: Record<string, UnitArm>;
  features: Record<string, number | string | boolean>;
}

export interface PreviewResult {
  units: PreviewUnit[];
  rejected_so_far: Record<string, number>;
  candidates_examined: number;
  counts: Record<string, number>;
  arms: string[];
}

export interface StoredPosition {
  pair_id: string;
  arm: string;
  position_id: string;
  fen: string;
  group_id: string;
  origin: string;
  features: Record<string, unknown>;
}

export interface StoredPositionPage {
  rows: StoredPosition[];
  next_after: number | null;
}

// ------------------------------------------------------------------ runs and analyses (local lab)

export interface RunReadiness {
  ready: boolean;
  reason: string | null;
  profile_id?: string;
  profile?: EngineProfile;
  engine?: { id: string; uci_id_name: string };
  estimate_seconds?: number | null;
}

export interface ExperimentRun {
  id: string;
  experiment_id: string;
  purpose: "primary" | "sensitivity_budget";
  evaluator_kind: string;
  engine_profile_id: string;
  status: "in_progress" | "complete";
  trials: number;
  expected_trials: number;
  job_id: string | null;
  job_status: JobStatus | null;
  engine: { uci_id_name?: string; binary_sha256?: string } | null;
  created_at: string | null;
  finished_at: string | null;
}

export interface BudgetCandidate {
  profile_id: string;
  name: string;
  limit_value: number;
  usable: boolean;
  reason: string | null;
}

export interface RunsOverview {
  experiment_id: string;
  runs: ExperimentRun[];
  analysis: {
    id: string;
    classification: string;
    created_at: string;
    run_id: string;
    sensitivity_run_id: string | null;
  } | null;
  primary_readiness: RunReadiness | null;
  budget_candidates: BudgetCandidate[];
}

export interface ExperimentAnalysis {
  id: string;
  experiment_id: string;
  run_id: string;
  sensitivity_run_id: string | null;
  classification: string;
  code_version: string;
  created_at: string | null;
  method: EvidenceMethod;
  results: EvidenceResults;
}

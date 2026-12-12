// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Types mirroring the backend schemas in backend/app/schemas.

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

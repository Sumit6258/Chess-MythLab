# Data Model

Status: The position identifier scheme (section 1), the position dataset schema (section 2) and the `data_dirs`, `datasets`, `jobs`, `engines`, `engine_profiles` and `engine_checks` tables are implemented in version 0.3.0. The remaining tables, the evaluation shards and the experiment specification are the design for later phases; every schema change goes through an Alembic migration and this document.

Chess MythLab stores data in two places:

- **SQLite on internal storage** (`mythlab.db`, WAL mode): metadata, experiment specifications, runs, trial results, jobs, model registry. Small, transactional, always available.
- **Parquet on the external HDD** (`$CHESSMYTHLAB_DATA_DIR`): bulk position datasets, bulk engine evaluations, training sets, checkpoints. Large, append-mostly, may be disconnected.

The rule for choosing: if losing access to the HDD should not prevent **reading a finished report**, the data belongs in SQLite. That is why the positions actually used by an experiment are copied into SQLite, even though the dataset they came from lives on the HDD.

---

## 1. Identifiers

| Entity | Format | How it is made | Why |
|---|---|---|---|
| Position | `pos_` + first 16 hex chars of SHA-256 of the normalised position key | Deterministic | The same position always gets the same ID across datasets and machines, which makes deduplication and leakage control simple |
| Normalised position key | First four FEN fields (placement, side to move, castling, en passant) with en passant written only when a legal en passant capture exists | python-chess `board.fen(en_passant="legal")` minus the move counters | Move counters do not change the position; a phantom en passant square would split one position into two |
| Dataset | `ds_` + ULID | Random, time-ordered | Sortable by creation time |
| Experiment | `MYTH-0001`, `MYTH-0002` ... | Sequential | Short, human-friendly identifiers for reports and citations |
| Experiment version | `MYTH-0001.v2` | Increment on change after lock | Locked specs are immutable |
| Run | `run_` + ULID | Random, time-ordered | |
| Model | `mythnet-<arch>-v<major>.<minor>.<patch>` | Semantic version | Readable in model cards and UI |

Python's built-in `hash()` is never used for identifiers because it is randomised per process.

---

## 2. Parquet: position dataset schema (implemented, schema version 1)

One dataset = one folder `datasets/<dataset_id>/` on the external drive containing `manifest.json` and `part-00000.parquet`, `part-00001.parquet` and so on, compressed with zstd. Part files are written to a temporary name and renamed only when complete, so a reader never sees half a part. Removing a dataset moves the whole folder to `trash/<dataset_id>-<timestamp>/` in the data directory; nothing is deleted by the application.

The schema is flat and declared explicitly, so every part has identical column types even when a column is entirely null in one part.

| Column | Type | Description |
|---|---|---|
| `row_id` | int64 | Dataset-wide sequence number starting at 1, in generation order; the keyset pagination cursor |
| `position_id` | string | Deterministic ID (section 1); unique within a dataset |
| `fen` | string | Full FEN including move counters as found |
| `side_to_move` | string | `w` or `b` |
| `origin` | string | `game_derived`, `constructed`, `random_legal` or `imported_fen` |
| `source` | string | `pgn:<first 12 hex of file SHA-256>`, `generator:random_play_v1`, `fen_list:line<n>` or `dataset:<parent dataset ID>` |
| `source_game_id` | string, nullable | Stable ID of the game: `<file short ID>:<game index>` for PGN input, `rnd:<seed>:<index>` for random play |
| `source_ply` | int32, nullable | Ply index within that game |
| `group_id` | string | Leakage group: the game ID for game-derived positions; constructed positions inherit their parent's group |
| `parent_position_id` | string, nullable | For constructed positions: the original position |
| `transform` | string, nullable | For constructed positions: the transform name, for example `colour_swap` |
| `generation_method` | string | Name and version of the generator |
| `seed` | int64 | Dataset seed |
| `material_signature` | string | Canonical form such as `KQRRBBNPPPPPPP-KQRRBNNPPPPPPP` |
| `material_balance_cp` | int32 | Material difference from White's view, using the fixed table P 100, N 300, B 300, R 500, Q 900 |
| `phase` | float32 | 0 (endgame) to 1 (opening) from non-pawn material |
| `openness_index` | float32 | Documented formula (methodology section 4) |
| `open_files`, `half_open_files_one_side`, `locked_pawn_pairs` | int8 | Pawn structure counts |
| `isolated_pawns_w/b`, `doubled_pawns_w/b`, `passed_pawns_w/b` | int8 | Per-side pawn features |
| `king_ring_attacked_w/b` | int8 | Squares around each king attacked by the opponent |
| `bishop_pair_w`, `bishop_pair_b` | bool | Bishops on both square colours |
| `mobility_w`, `mobility_b` | int16 | Pseudo-legal move counts; the side not to move is counted with the turn flipped on a copy |
| `in_check` | bool | Side to move is in check |
| `is_quiet` | bool | Quiet test version 2: not in check, no capture that wins material by static exchange, no promotion available |
| `quality_score` | float32 | 0 to 1: 1 minus the penalties of all flags, floored at 0 |
| `quality_flags` | list of string | Every reason for a penalty (table below) |
| `feature_version`, `quality_version` | int16 | Versions of the feature extractor and the quality rules |
| `bitboards` | binary (96 bytes) | 12 packed little-endian 64-bit piece bitboards, White P N B R Q K then Black, for fast ML loading |

Quality flags and penalties (quality version 2):

| Flag | Penalty | Condition |
|---|---|---|
| `in_check` | 0.3 | Side to move is in check |
| `winning_capture` | 0.3 | A capture wins material by static exchange |
| `promotion_available` | 0.2 | A pawn can promote |
| `random_play` | 0.4 | Origin is `random_legal` |
| `constructed` | 0.1 | Origin is `constructed` |
| `lopsided_material` | 0.2 | Material balance of at least 900 centipawns either way |
| `tablebase_region` | 0.1 | Five pieces or fewer, including kings |
| `game_over` | 0.5 | Checkmate, stalemate or another automatic game end |

Scores never remove positions; filters decide what an experiment uses.

`manifest.json` contains: dataset ID, name, kind, parent dataset ID, creation and completion times, all parameters, seed, units processed, rows written, duplicates skipped, every part file with its size and SHA-256, statistics including the input file name, size and SHA-256, schema, feature, quality and quiet-test versions, the run fingerprint (code and library versions, platform) and the ownership block from `mythlab.provenance`.

## 3. Parquet: engine evaluation shards

`evals/<run_id>/part-XXXX.parquet`, used for bulk labelling (training data), not for experiment trials (those go to SQLite).

| Column | Type |
|---|---|
| `position_id` | string |
| `engine_profile_id` | string |
| `score_cp` | int32, nullable |
| `score_mate` | int16, nullable |
| `wdl_w`, `wdl_d`, `wdl_l` | int16 (per mille), nullable |
| `depth`, `seldepth` | int16 |
| `nodes` | int64 |
| `time_ms` | int32 |
| `best_move_uci` | string |
| `pv_uci` | string (space separated, truncated to 12 plies) |
| `label_source` | string: `local_engine`, `lichess_eval_db`, `syzygy` |

---

## 4. SQLite: metadata tables

Types are SQLite affinities as SQLAlchemy will declare them. JSON columns are stored as text and validated by Pydantic on read and write.

### Storage and datasets

**`data_dirs`**: `id` (datadir_id from marker), `path_last_seen`, `created_at`, `last_seen_at`, `layout_version`

**`datasets`** (implemented): `id`, `name`, `kind` (`pgn`, `random`, `fen_list`, `transform`), `status` (`building`, `available`, `interrupted`, `cancelled`, `failed`, `removed`; indexed), `data_dir_id` (FK), `relpath`, `params_json`, `seed`, `parent_dataset_id`, `row_count`, `size_bytes`, `job_id`, `created_at`, `updated_at`, `owner_id` (indexed; migration 0004), `provenance_json` (source name, URL, licence, period, retrieval date, processing; migration 0004)

Part files, their sizes and hashes are recorded in the dataset's `manifest.json` rather than in a separate table, so the dataset folder is self-describing when copied or inspected without the database. A dataset whose data directory is not connected, or is a different drive, is reported as unavailable instead of failing.

### Engines

**`engines`** (implemented): `id`, `display_name`, `uci_id_name`, `uci_id_author`, `binary_path`, `binary_sha256` (indexed), `binary_size`, `binary_mtime_ns`, `detected_options_json`, `status` (`active`, `retired`; indexed), `registered_at`, `last_ok_at`, `last_error`

An engine is one specific binary. Size and modification time allow a cheap check before every use; the SHA-256 is recomputed only when they change, and a different hash makes the engine refuse to run. Registering the same path again after an upgrade creates a new engine. Retired engines keep their profiles and checks for provenance.

**`engine_profiles`** (implemented): `id`, `engine_id` (FK, indexed), `name` (unique per engine), `threads`, `hash_mb`, `limit_type` (`nodes`, `depth`, `time`), `limit_value` (nodes, plies or milliseconds), `multipv`, `extra_options_json`, `created_at`, `used_at`

Profiles are immutable from creation: a `before_update` listener rejects every change except `used_at`. A different configuration is a new profile, so a result always points at exactly the configuration that produced it. MultiPV belongs to the profile because several lines share one node budget and change the main line.

**`engine_checks`** (implemented): `id`, `engine_id` (FK, indexed), `profile_id` (FK), `kind` (`bench`, `determinism`), `job_id`, `passed` (null for benchmarks), `summary`, `result_json`, `created_at`

`result_json` holds the full measurement: per-position results, the UCI options sent, the reference-set version, the machine and the run fingerprint.

### Public mode (migration 0004)

`owner_id` on `datasets` and `jobs` is `local` for everything created in local mode (existing rows are assigned to it), `public` for curated content created by the administrator on the public server, or a `users.id`. Rules: [PUBLIC_MODE.md](PUBLIC_MODE.md).

**`users`**: `id`, `github_id` (unique), `login`, `status` (`active`, `pending_deletion`; indexed), `created_at`, `last_login_at`, `deletion_requested_at`

**`sessions`**: `id_hash` (SHA-256 of the cookie value; the value itself is never stored), `user_id` (FK, cascade, indexed), `created_at`, `expires_at` (indexed), `last_seen_at`

**`oauth_states`**: `state_hash`, `binding_hash`, `code_verifier`, `return_to`, `created_at` (indexed). One row per sign-in in progress; single use, ten minutes.

**`quota_usage`**: `subject` (`user:<id>` or `ip:<salted hash>`), `metric` (`analysis`, `job_run`), `window_start` (minute or UTC day; indexed), `count`. Primary key on the first three. Rows older than three days are pruned.

**`uploads`**: `id`, `owner_id` (indexed), `filename` (cleaned display name), `data_dir_id` (FK), `relpath` (`uploads/<owner>/<id>.pgn[.zst]`, generated), `size_bytes`, `sha256`, `status` (`available`, `removed`; indexed), `created_at`

**`published_profiles`**: `profile_id` (FK to `engine_profiles`, primary key), `min_tier` (`anonymous`, `signed_in`), `published_at`. A separate table, so engine profiles stay immutable.

**`deletion_ledger`**: `id`, `object_type` (`dataset`, `upload`, `user`), `object_id` (unique with `object_type`), `owner_id` (indexed), `requested_at`, `purge_after` (indexed), `purged_at`, `cancelled_at`. Never pruned; holds identifiers and times only. Mirrored to `system/deletion-ledger.jsonl` in the data directory.

### Experiments

**`experiments`** (implemented, migration 0006): `id` (`MYTH-0001.v1`), `hypothesis_id` (`MYTH-0001`; indexed), `version` (unique with `hypothesis_id`), `owner_id` (indexed), `title`, `template_id`, `template_version`, `question_text`, `spec_json` (canonical JSON), `spec_sha256` (set at lock), `status` (`draft`, `locked`; Phase 5 adds run states in its own table), `unit_count`, `lock_report_json` (counts, rejections, units drawn, evaluator), `parent_version_id` (FK to `experiments`), `created_at`, `updated_at`, `locked_at`

**`experiment_positions`** (implemented, migration 0006): `id`, `experiment_id` (FK, cascade), `pair_id` (`U00001`), `arm`, `position_id`, `fen`, `group_id`, `origin` (the dataset origin for the original arm, `constructed` for variants), `features_json` (owner, dataset, changed squares, phase, openness, quiet, material signature). Unique on (`experiment_id`, `pair_id`, `arm`). A copy of the exact positions used, so reports work when the data drive is disconnected.

A locked experiment never changes. A SQLAlchemy `before_update` listener refuses any change to a row whose stored status is `locked` and any change to a stored position; three SQLite triggers refuse the same through raw SQL (`experiments_locked_are_immutable`, `experiment_positions_are_immutable`, `experiment_positions_only_while_draft`). Locking inserts the positions first and sets the status last, in one transaction. Deletion is allowed only for drafts and for account deletion in public mode. A dataset that a locked experiment uses cannot be removed.

**`runs`** (implemented, migration 0007): `id`, `experiment_id` (FK, cascade), `purpose` (`primary` or `sensitivity_budget`), `evaluator_kind` (`engine`), `engine_profile_id` (FK), `owner_id`, `status` (`in_progress`, `complete`), `expected_trials`, `job_id`, `fingerprint_json` (code version, libraries, OS, engine identity and binary SHA-256, profile, options sent), `created_at`, `finished_at`. At most one run of each purpose per experiment.

**`trials`** (implemented, migration 0007): one row per evaluation of one arm of one unit.
`id`, `run_id` (FK, cascade), `item_key` (`<pair_id>:<arm>`), `pair_id`, `arm`, `position_id`, `fen`, `colour_perspective` (the side that owns the pieces under study; every score below is from that side), `score_cp`, `score_mate`, `wdl_w`, `wdl_d`, `wdl_l`, `wdl_source` (`engine` or `model_sf`), `expected_score`, `depth`, `nodes`, `time_ms`, `best_move_uci`, `pv_uci`, `stopped_by` (`limit` or `time_cap`), `created_at`

Unique index on (`run_id`, `item_key`). The worker inserts with "insert or ignore" and commits after every evaluation, which makes resume idempotent. Trials are never changed: an ORM listener and the `trials_are_immutable` trigger refuse it.

**`games`**: `id`, `run_id`, `pair_id`, `start_position_id`, `white_agent`, `black_agent`, `result` (`1-0`, `0-1`, `1/2-1/2`, `*`), `termination`, `plies`, `pgn` (standard PGN, untouched by watermarks), `created_at`

**`analyses`** (implemented, migration 0007): `id`, `run_id` (FK, cascade), `sensitivity_run_id` (FK, set null), `experiment_id`, `classification`, `method_json` (contrasts, interval level, ROPE, correction, subgroup bands, replicate counts, seed), `results_json` (the full result, see `backend/mythlab/evidence/analysis.py`), `code_version`, `created_at`. Re-analysing adds a record; the latest is the experiment's current result. `games` waits for engine games (E2).

### Jobs

**`jobs`** (implemented): `id`, `type`, `payload_json`, `status` (`queued`, `running`, `completed`, `failed`, `cancelled`, `interrupted`; indexed), `progress_done`, `progress_total`, `progress_unit`, `progress_note`, `cancel_requested`, `attempt`, `checkpoint_json`, `result_json`, `status_reason`, `peak_rss_mb`, `created_at`, `started_at`, `heartbeat_at`, `finished_at`

**`worker_heartbeats`** (implemented, migration 0005): `worker_id` (primary key; one worker, `main`), `hostname`, `pid`, `heartbeat_at`, `current_job_id`, `stopped`, `version`. Written by the worker at most every 10 seconds, read by `/api/ready`, `/api/jobs` and `mythlab worker-health`.

`checkpoint_json` holds the job handler's resume state; for dataset generation it is the number of fully written units. `status_reason` explains every non-successful end in plain words, for example which signal stopped the worker or that the memory ceiling was reached. Interrupted, cancelled and failed jobs can be resumed.

### Models

**`models`**: `id`, `architecture`, `config_json`, `train_dataset_id`, `val_dataset_id`, `test_dataset_id`, `split_strategy_json`, `metrics_json`, `baseline_metrics_json`, `checkpoint_relpath`, `checkpoint_sha256`, `size_bytes`, `param_count`, `train_seconds`, `peak_rss_mb`, `batch_size`, `seed`, `model_card_relpath`, `created_at`, `code_version`

### Retrieval (Phase 9, sketch only)

**`documents`**: `id`, `title`, `source_path`, `sha256`, `licence_note`, `ingested_at`
**`chunks`**: `id`, `document_id`, `ordinal`, `text`, `char_start`, `char_end`

---

## 5. Experiment specification (Pydantic, version 1)

This is the contract between the Myth Compiler, the Simulation Arena and the Evidence Engine. Example for the bishop-pair template:

```yaml
spec_version: 1
hypothesis_id: MYTH-0001
title: Bishop pair versus two knights in open middlegames
question: Does the bishop pair outperform two knights in open positions?
template: minor_piece_pair_substitution
template_version: 1

claim:
  statement: "Arm BB scores higher than arm NN for the side that owns the pieces"
  direction: greater          # greater | less | two_sided
  compare: [BB, NN]

design: paired_counterfactual

arms:
  - id: BB
    label: Bishop pair (original position)
    transform: null
  - id: BN
    label: Bishop and knight
    transform: {type: replace_piece, piece: B, with: N, select: one_of_pair, rule: seeded_random}   # a "worse bishop" rule would bias the result
  - id: NN
    label: Two knights
    transform: {type: replace_piece, piece: B, with: N, select: both}

population:
  datasets: [ds_01J...]
  origin: [game_derived]
  filters:
    owner_has_bishop_pair: true
    opponent_minor_pieces: {exactly: {B: 1, N: 1}}
    queens_on_board: any
    phase: {min: 0.3, max: 0.8}
    openness_index: {min: 0.6}       # "open", see methodology section 4
    is_quiet: true
    abs_eval_cp_max: 150             # measured on the original position
  constructed_position_checks: [legal, side_not_to_move_not_in_check, no_hanging_substituted_piece]

evaluator:
  kind: engine
  engine_profile_id: prof_01J...     # nodes-limited, Threads=1, Hash=128

metric:
  primary: expected_score            # from the engine's WDL model, owner's perspective
  secondary: [score_cp]

sample:
  n_units: 1000                      # position triples
  seed: 20261212
  max_units_per_group: 2             # at most 2 positions from the same game

decision:
  interval: 0.95
  rope: [-0.02, 0.02]                # differences under 2 percentage points of expected score count as practically zero
  min_units: 200
  subgroups: [openness_band, phase_band]
  multiple_comparisons: holm
```

Validation rules enforced by Pydantic validators:

Validation rules (implemented in `backend/mythlab/compiler/spec.py`):

- Unknown fields are an error at every level, including inside arms, transforms and filters.
- Arm IDs are unique, exactly one arm has no transform (the original position), and every arm ID in `claim.compare` exists.
- Every filter key is registered in `backend/mythlab/compiler/population.py` with a definition and a value check; unknown keys are an error, not ignored. Filters marked as evaluation filters (`abs_eval_cp_max`) are stored now and applied in Phase 5.
- `constructed_position_checks` includes `legal`; `population.datasets` lists no dataset twice.
- `rope` contains zero and is symmetric unless `allow_asymmetric_rope: true` is set explicitly; `min_units` is at most `n_units`.
- A spec created from a template must keep the template's arms, fixed filters, checks and allowed origins (`check_against_template`).
- The engine profile is checked when locking, not when parsing: it must exist, be visible to the caller, belong to an active engine, be reproducible (node or depth limit) and have a passed determinism check.
- `spec_sha256` is the SHA-256 of the canonical JSON form (sorted keys, no spaces) and is stored at lock time.

Template parameters (`openness`, `phase`, `queens`, `quiet`, `eval_window_cp`, `compare`, `direction`) are not part of the spec; `build_spec` turns them into filters and the claim. The vocabulary that maps questions to them is in [VOCABULARY.md](../research/VOCABULARY.md).

---

## 6. Leakage control for MythNet

Positions from one game are strongly correlated. Splitting row by row would let the model see near duplicates of test positions during training. Rules:

1. Split by `group_id`, never by row. Groups are assigned to train, validation or test by a hash of the group ID and the split seed, so the assignment is deterministic and stable when the dataset grows.
2. Deduplicate by `position_id` across the whole dataset before splitting. Transpositions reaching the same position from different games produce the same ID; such a position is assigned to the split of the first group that contains it and removed from the others.
3. Constructed positions inherit the `group_id` of their parent, so an original and its counterfactual never land in different splits.
4. Colour-swapped copies (used for augmentation) inherit the group of the original.
5. The split procedure writes a manifest listing group counts and row counts per split; a test asserts zero position-ID overlap between splits.

---

Copyright © 2026 Sumit Suman. All rights reserved.

# Chess MythLab: Architecture

Status: Version 0.3.0 implements the foundation (storage contract, diagnostics, chess core, metadata database, board API and explorer UI), the Position Foundry with its job system, and local engine integration. Sections describing later modules are the agreed design and are marked as planned.

| Area | State in 0.3.0 |
|---|---|
| `mythlab.storage`, `mythlab.diagnostics`, `mythlab.provenance` | Implemented |
| `mythlab.chess` (validation, identity, replay, PGN, features v1) | Implemented |
| `mythlab.database` (SQLite, Alembic migrations, `data_dirs`, `datasets`, `jobs`) | Implemented |
| `mythlab.position_foundry`, `mythlab.jobs`, `mythlab.engines` | Implemented |
| FastAPI `/api/system/*`, `/api/board/*`, `/api/health`, `/api/datasets/*`, `/api/jobs/*`, `/api/engines/*` | Implemented |
| Frontend shell, Specimen Board, Explorer with engine analysis, Position Foundry, Engines, System and About pages | Implemented |
| Compiler, simulation, evidence, MythNet, reports, retrieval | Planned |

This document describes how Chess MythLab is structured, the reasons for that structure, and the constraints behind each decision. Related documents:

- [HARDWARE_AND_STORAGE.md](HARDWARE_AND_STORAGE.md): the fixed machine constraints and the budgets derived from them
- [DATA_MODEL.md](DATA_MODEL.md): tables, files and identifiers
- [../research/EXPERIMENT_METHODOLOGY.md](../research/EXPERIMENT_METHODOLOGY.md): what an experiment is and how evidence is classified

---

## 1. Design goals, in priority order

1. **Scientific honesty.** Every number shown can be traced to stored data, a configuration and a code version. No fabricated metrics, no hidden defaults.
2. **Runs on the target machine.** 8 GB RAM, CPU only, 5 GB free internal storage, a 1 TB external HDD. These are requirements, not tuning targets.
3. **Recoverable by design.** Any long operation can be cancelled or interrupted (crash, power loss, HDD unplugged) and resumed without corrupting metadata.
4. **Chess-first interface.** The board is the primary object on every screen.
5. **Teachable code.** Clear module boundaries, typed interfaces, small pure functions, tests next to every algorithm.

When goals conflict, the earlier goal wins. For example, a faster training loop that cannot report its own provenance is rejected.

---

## 2. System shape: a local-first modular monolith

Chess MythLab is one Python package plus one React application. There are no microservices, no message broker, no Redis, no containers required.

```mermaid
flowchart LR
    subgraph Browser
        UI[React + TypeScript UI<br/>Specimen Board, reports]
    end

    subgraph Internal_SSD["Internal storage (fast, small)"]
        API[FastAPI process<br/>app/]
        CORE[mythlab core library<br/>pure Python]
        DB[(SQLite metadata<br/>mythlab.db, WAL mode)]
        SCR[Scratch dir<br/>capped, e.g. 1 GB]
    end

    subgraph Worker_Process["Worker process (one job at a time)"]
        W[mythlab worker]
        SF[[Stockfish UCI process<br/>1 thread, 128 MB hash]]
    end

    subgraph External_HDD["External HDD: CHESSMYTHLAB_DATA_DIR"]
        PQ[(Parquet shards<br/>positions, evals, training sets)]
        PGN[(Raw PGN / JSONL imports<br/>kept compressed)]
        CK[(Model checkpoints<br/>reports, backups)]
        TB[(Syzygy tablebases<br/>optional)]
    end

    UI -- REST JSON --> API
    API --> CORE
    W --> CORE
    CORE --> DB
    CORE --> PQ
    CORE --> PGN
    CORE --> CK
    CORE --> SCR
    W -- UCI over stdin/stdout --> SF
    CORE -. probe .-> TB
```

### 2.1 Processes

| Process | Started by | Responsibility | Why separate |
|---|---|---|---|
| `uvicorn app.main:app` | developer | Serve the REST API and, in production, the built frontend | Must stay responsive while heavy work runs |
| `mythlab worker` | developer, or `mythlab serve --worker` | Pull one job at a time from the SQLite job table, run it, write results, honour cancellation | CPU-heavy work isolated from the API; survives API reloads; crash recovery is simpler |
| Stockfish | the worker | Engine analysis over UCI | External program, GPL, user-installed |
| Vite dev server | developer (dev only) | Hot reload for the frontend | Replaced by static files in production |
| `mythlab <command>` | developer | CLI for diagnostics, storage, imports, training | Everything the UI can do should be scriptable and testable |

**Why not FastAPI `BackgroundTasks` or Celery?** `BackgroundTasks` runs inside the API process, so a code reload or crash kills the job and a CPU-bound task blocks the event loop. Celery needs a broker (Redis or RabbitMQ), which costs RAM and setup for a single-user machine. A SQLite-backed job table with one worker process gives durable jobs, cancellation and resume for almost no cost. This is the same idea as a "transactional outbox": the database is the queue.

**Single-slot rule.** The worker runs exactly one job at a time. Training, engine analysis and dataset generation are all job types, so they can never compete for the 8 GB of RAM. This rule is enforced in code, not by convention.

### 2.2 Dependency direction

```
frontend  ──HTTP──▶  app/ (FastAPI adapters, request/response schemas)
                          │
                          ▼
                     mythlab/ (core library: no web imports)
                          │
                          ▼
              python-chess, Polars, zstandard, PyTorch (lazy), SQLAlchemy
```

Rule: `mythlab` never imports `app`. The core library must be usable from the CLI, from tests and from a notebook without a web server. FastAPI routes are thin: validate input, call a service in `mythlab`, map the result to a response schema.

PyTorch is imported lazily (only inside `mythlab.ml`) so that the API and worker do not pay its import cost (roughly a few hundred MB of RSS) unless a training or inference job is running.

---

## 3. Repository layout

The layout separates source code from bulk data, for three reasons driven by the storage design:

1. `datasets/` and `models/checkpoints/` are **not** inside the repository. They live under `CHESSMYTHLAB_DATA_DIR` on the HDD. The repository keeps only small, versioned configuration (`models/configs/`) and documentation.
2. A `storage/` module is added to the core library. Every file path for bulk data is resolved through it.
3. Experiment templates are versioned YAML files in the repository (`backend/mythlab/compiler/templates/`), because they are source code for experiments, not data.

The tree shows the intended layout. In version 0.3.0, `backend/mythlab/` contains `chess`, `database`, `diagnostics`, `engines`, `jobs`, `position_foundry`, `provenance` and `storage`; folders for planned modules are added when those modules are implemented.

```
chess-mythlab/                     (internal storage)
├── backend/
│   ├── app/                       FastAPI: api/, schemas/, deps.py, main.py
│   ├── mythlab/
│   │   ├── chess/                 board helpers, FEN/PGN, feature extraction
│   │   ├── storage/               data-dir contract, health, atomic writes, shards, scratch
│   │   ├── diagnostics/           hardware and environment report
│   │   ├── provenance/            ownership metadata, run fingerprints, export stamping
│   │   ├── position_foundry/      sources, filters, transforms, quality scoring, dedupe
│   │   ├── engines/               UCI adapter, engine registry, benchmarks
│   │   ├── compiler/              templates, rule-based parser, spec validation
│   │   ├── simulation/            designs: paired evaluation, matches, color swap
│   │   ├── jobs/                  job table, worker loop, cancellation, heartbeats
│   │   ├── evidence/              statistics, decision rule, counterexamples
│   │   ├── ml/                    encoders, datasets, models, training, model cards
│   │   ├── reports/               HTML/JSON/PNG/SVG/PDF export with provenance
│   │   ├── retrieval/             (Phase 9) ingestion, BM25, embeddings
│   │   └── cli.py
│   ├── migrations/                Alembic
│   ├── tests/
│   └── pyproject.toml
├── frontend/
│   └── src/ components/ chessboard/ experiments/ visualisations/ pages/ services/ types/
├── models/configs/                small YAML model configs (versioned)
├── docs/
├── scripts/
├── .env.example
└── .gitignore
```

```
$CHESSMYTHLAB_DATA_DIR/            (external HDD)
├── .mythlab-datadir.json          marker file: identity + layout version
├── imports/                       raw PGN / JSONL, kept compressed (.zst)
├── datasets/<dataset_id>/         manifest.json + part-0000.parquet ...
├── evals/<run_id>/                engine evaluation shards
├── models/<model_id>/             checkpoint.pt, model_card.md, metrics.json
├── reports/<experiment_id>/       exported HTML/PDF/PNG/SVG/JSON
├── tablebases/syzygy/             optional, user-downloaded
├── caches/                        pip/uv/npm download caches (optional)
└── backups/                       SQLite snapshots
```

---

## 4. Core modules

### 4.1 `mythlab.storage`: the data-dir contract

This module exists because of one dangerous failure mode: on Linux and macOS, when an external drive is unplugged, its mount point often still exists as an **empty folder on the internal disk**. A naive program then writes gigabytes into that folder and fills the 5 GB of free internal space. On Windows the drive letter simply disappears, which is safer but must still be reported clearly.

Contract:

- `CHESSMYTHLAB_DATA_DIR` is read from the environment (or `.env`). No path is hardcoded and no drive letter is assumed.
- The directory is considered valid **only** if it contains `.mythlab-datadir.json` with a known `datadir_id`. The marker is created once, explicitly, by `mythlab storage init`. The application never creates it implicitly.
- SQLite records which `datadir_id` each dataset belongs to. If the marker is missing or its ID differs, every dataset on it is reported as `unavailable`, never `deleted`.
- Before any write job starts, a health check verifies: marker present, directory writable, free space above the job's estimated need plus a safety margin.
- All bulk writes are atomic: write `name.parquet.partial` in the destination directory, `fsync`, then `os.replace()` to the final name. The manifest is written last. The SQLite row is committed only after the manifest exists. A crash at any point leaves either the old state or an orphaned `.partial` file, which `mythlab storage doctor` reports. Orphans are never deleted automatically.
- Cleanup and archiving are explicit commands (`storage archive`, `storage prune --dry-run` first). Nothing is deleted without a user action and a confirmation.

### 4.2 `mythlab.chess`

Thin, well-tested layer over python-chess, which is the single source of truth for rules. Responsibilities: FEN and PGN parsing with clear error types, normalised position keys, colour-swapped positions (`board.mirror()`), and feature extraction (material signature, pawn structure, mobility, king safety, openness index). Feature functions are pure: `Board -> dataclass`. This makes them easy to property-test with Hypothesis (for example: features of a mirrored position equal the colour-swapped features of the original).

### 4.3 `mythlab.position_foundry`

Produces position datasets. Sources, in order of preference:

1. **Game-derived positions** from PGN files (local collections, or Lichess CC0 data streamed in compressed form). These are reachable by construction.
2. **Counterfactual positions** made by applying a controlled transform to a game-derived position (for example: replace a bishop with a knight on the same square). These are legal but not verified as reachable and are labelled `constructed`.
3. **Random-play positions**. Supported for testing and baselines, labelled `random_legal`, and excluded from experiments by default. Random play produces mostly meaningless positions; the system says so instead of pretending otherwise.

Every position passes validation (`board.is_valid()`), deduplication by normalised key, quality scoring (quietness, evaluation band, material sanity) and is written to Parquet shards with full provenance. See [DATA_MODEL.md](DATA_MODEL.md).

Streaming is mandatory: PGN files are read game by game from a compressed stream; positions are buffered in a bounded list (50,000 rows by default) and flushed to a Parquet part file. Memory use stays flat regardless of input size.

**Implementation notes (0.2.0).**

| File | Responsibility |
|---|---|
| `sources.py` | Source file checks and SHA-256, streaming `.pgn` and `.pgn.zst` games with byte offsets for progress, FEN list parsing |
| `sampling.py` | Per-game random stream derived from SHA-256 of the dataset seed and the game index; choice of plies with an opening skip, a cap per game and a minimum gap |
| `quality.py` | Static exchange evaluation (swap list with x-rays and promotion bonuses), quiet test version 2, quality score version 2 with named penalty flags |
| `records.py` | The Parquet schema, record construction and the 12-bitboard encoding |
| `transforms.py` | Colour swap; derived rows inherit the parent's game group and record the parent position ID |
| `writer.py` | Buffered, deduplicating, atomic part writer that can reopen a partly written dataset |
| `reader.py` | Filters, keyset pagination, statistics and streaming export, all through lazy Polars scans |
| `service.py`, `jobs.py` | Dataset records, availability checks, removal to `trash/`, and the `foundry.generate` job handler |

The per-game random stream is what makes resume exact. A job's checkpoint records how many units (games, lines or rows) were fully written before the last part was flushed. On resume, the writer reloads the position keys already stored, the producer skips the finished units, and each remaining game draws from the same stream it would have used in an uninterrupted run. Units are only checkpointed after their part is on disk, so a crash between a flush and a checkpoint repeats some units, and deduplication discards the repeated positions.

### 4.3.1 `mythlab.sources`: games from Chess.com

`mythlab.sources` brings real games from outside the lab, only when the owner asks. It holds one source today, the Chess.com Published-Data API, and runs only in local mode (its API routes answer 404 in public mode and the job refuses to run there).

- `chesscom.py` is a small client on the Python standard library. It requests only `https://api.chess.com/pub/player/<name>/games/...`, validates the username before it reaches a URL, sends one request at a time with a minimum gap, retries 429 and server errors a bounded number of times, limits every response (64 MB, gzip included) and caches answers with their ETag under `cache/chesscom/` in the data directory.
- `jobs.py` is the `chesscom_import` job. It fixes the list of months on its first run, walks them newest first, keeps standard chess only (optionally by time class, rated games and a game cap) and appends each kept game to a partial file. After each month it saves a checkpoint with the month index and the file length; a resumed run cuts the file back to that length and continues, so a cancelled, interrupted or crashed import gives the same file. Waits between requests stop promptly on cancel or shutdown; a request already in progress finishes first (at most 30 seconds per attempt).
- The finished file is adopted as an upload with a `<upload id>.source.json` record beside it (`position_foundry/uploads.py`). Any dataset built from it takes its provenance from that record (`provenance.py`), with a licence marked `not-cleared`, and `mythlab publish` refuses it.

### 4.4 `mythlab.engines`

A UCI adapter built on `chess.engine.SimpleEngine` (synchronous, which is simpler inside a worker). Responsibilities:

- Engine registry: path, `id name` string reported by the engine, SHA-256 of the binary, detected options.
- Engine profiles: threads, hash, limit type (`nodes` preferred, `depth`, or `time`), MultiPV. Defaults: 1 thread, 128 MB hash.
- **Reproducibility choice:** experiments use node limits, not time limits. Time limits depend on machine load (a browser tab can change results); a fixed node count with one thread and a cleared hash should give the same result on every run. Phase 3 includes a test that verifies this on the machine in use rather than assuming it.
- Lifecycle: start, health check, restart on crash, clean shutdown, always inside `try/finally` so no orphan engine processes remain.
- If no engine is configured, engine-dependent features are disabled with setup instructions; everything else keeps working. Executables are never downloaded automatically.

**Implementation notes (0.3.0).**

| File | Responsibility |
|---|---|
| `uci.py` | `EngineSession`: start in a new process group, configure, search with a fresh `game` token so python-chess sends `ucinewgame` (Stockfish clears its hash on it), restart once after a crash or hang, confirmed shutdown |
| `registry.py` | Registration by path, SHA-256 of the binary, re-verification before use (size and modification time first, the hash only when they differ), detection of existing programs, retirement |
| `profiles.py` | Profile validation against the engine's reported options, the number of cores and `CHESSMYTHLAB_ENGINE_MAX_HASH_MB`; reproducibility flags |
| `slot.py` | File lock that allows one engine process at a time across the API and the worker |
| `checks.py`, `positions.py` | Benchmark and determinism check as `engine.bench` and `engine.determinism` jobs, on eight versioned reference positions |
| `analysis.py` | Capped analysis for the API and the command line: one fresh engine process per request, node and time caps, notes whenever the result differs from the stored profile |
| `logs.py` | `logs/engine-<id>.log` next to the database, rotated at 512 KB with two backups |

Profiles are immutable from the moment they are created, not only once used: a SQLAlchemy `before_update` listener rejects any change except the `used_at` timestamp.

Timeouts deserve a note. python-chess can time out a command itself, but after such a timeout its handling of the lost connection fails and the exit code is never recorded, so its event-loop thread waits forever. The session therefore never asks python-chess to time out a search: a watchdog timer kills the engine's process group when a search overruns its cap plus a grace period, and python-chess sees an ordinary engine termination. For the same reason the session never reaps the engine process itself; it waits for the exit code python-chess reports. The only exception is a failed handshake, after which python-chess's loop has already ended and the leftover process is collected explicitly.

Engine processes cannot outlive Chess MythLab: a normal shutdown sends `quit` and confirms the exit; a crash or hang ends with SIGKILL to the engine's process group; and if the Python process itself is killed, the engine's standard input closes and the engine quits.

### 4.5 `mythlab.compiler` (Myth Compiler)

Turns a hypothesis into a validated `ExperimentSpec` (Pydantic model, schema in [DATA_MODEL.md](DATA_MODEL.md)).

- Phase 4: template-driven builder plus a rule-based concept extractor (a vocabulary of chess concepts mapped to template parameters). The output is always shown to the user as a structured interpretation that must be confirmed.
- The compiler never invents variables. If a phrase maps to nothing in the vocabulary, it is reported as unsupported.
- A spec is **locked** (hashed and frozen) before it can run. Editing a locked spec creates a new version. This is the software equivalent of pre-registration.

Implemented in Phase 4:

| Module | Role |
|---|---|
| `spec.py` | `ExperimentSpec` v1, canonical JSON and SHA-256 |
| `templates.py`, `templates/*.yaml` | the two templates and `build_spec`, which turns parameters into filters and the claim |
| `vocabulary.yaml`, `vocabulary.py`, `extract.py` | rule-based question parsing ([VOCABULARY.md](../research/VOCABULARY.md)) |
| `population.py` | the filter registry, Polars filters on stored columns, counts and the deterministic draw |
| `transforms.py` | piece replacement and rim-knight relocation with the constructed-position checks |
| `service.py` | drafts, versions, counts, previews, locking, verification, purge |
| `jobs.py` | the `experiment.lock` and `experiment.verify` worker jobs |

The draw orders eligible positions by `sha256(seed:position_id)`, skips positions beyond the per-game limit, and builds every arm of a unit; a unit is kept only if all its variants pass the checks. Because the order depends only on the spec and the dataset contents, a redraw reproduces the stored units exactly, which is what `verify` checks. Locking and verification run in the worker with progress and cancellation and write nothing until the draw is complete. The HTTP layer is `backend/app/api/experiments.py`; the command line is `mythlab experiment`.

### 4.6 `mythlab.simulation` and `mythlab.jobs`

Implemented for the paired counterfactual design at evidence level E1 (Milestone 4); colour-swapped engine games (E2) are not implemented yet.

- `runs.py`: readiness, run creation and estimates. A run evaluates every unit and arm of a locked experiment with one profile: `primary` (the locked profile) or `sensitivity_budget` (the same engine and options at four times the node limit). Each experiment has at most one run of each purpose; starting an unfinished run resumes it. Before a run starts, and again when its job starts, the profile must be usable: engine active, binary SHA-256 unchanged, profile reproducible, determinism check passed (methodology 9.1).
- `jobs.py`: the `experiment.run` job. It reads which trials exist, evaluates the rest one by one through `EngineSession` (cleared engine state per search, the profile's node limit and MultiPV) and inserts each trial with INSERT OR IGNORE on the unique `(run_id, item_key)` index, committing after every evaluation. A worker killed at any moment loses at most the search in flight, and the resumed job adds exactly the missing trials (tested by killing a real worker process). Scores are stored from the side that owns the pieces under study.

Runs and analyses are local-lab only: their routes answer 404 in public mode and their jobs refuse to start there.

Job table fields: `status`, `progress_done`, `progress_total`, `cancel_requested`, `heartbeat_at`, `attempt`. The worker checks `cancel_requested` between items and updates `heartbeat_at` every few seconds. On start-up, any job whose heartbeat is stale is marked `interrupted` and can be resumed.

Implemented in 0.2.0 (`mythlab/jobs`): jobs are claimed with a conditional `UPDATE`, so two workers can never take the same job, and a file lock (`worker.lock`) allows only one worker per database. The worker samples its own resident memory between units and stops the job as `interrupted` if it passes `CHESSMYTHLAB_WORKER_MEMORY_CEILING_MB` (1,500 MB by default). The first SIGINT, SIGTERM or SIGHUP finishes the current unit, checkpoints and exits; a second signal exits at once. A worker started by `mythlab serve --worker` also watches its parent process and stops gracefully if the server disappears. Since migration 0005 the worker records its liveness in the database (`worker_heartbeats`, written at most every 10 seconds unless its state changes), so a process in another container, such as the public server's API, can tell whether it is alive; `mythlab worker-health` reads the same row. Database migrations take a file lock, so the API and the worker can start against a fresh database at the same time.

### 4.7 `mythlab.evidence` (Evidence Engine)

Implemented for E1 (Milestone 4) in plain Python, without NumPy or SciPy, so the backend gains no dependency:

- `stats.py`: descriptive statistics and histogram, the cluster bootstrap interval (resampling games), the sign-flip test (flipping games; exact up to 16 games), the Wilcoxon signed-rank test (checked against SciPy's exact and asymptotic methods), the Bayesian bootstrap with Dirichlet weights on games, and Holm's adjustment. Every method takes its own `random.Random`, seeded from the spec's seed and the test's name, so a stored seed reproduces every number on any machine.
- `classify.py`: the decision rule of methodology section 7.
- `analysis.py`: pure functions from units to a JSON-ready result: contrasts (C1 for every experiment, C2 for the bishop-pair template), the evaluation filter `abs_eval_cp_max`, subgroups, the budget sensitivity comparison, counterexamples and the stored method.
- `service.py`: loads trials, stores analyses, the `experiment.analyse` job, `reproduce` (repeat from stored trials and compare every value) and `resample_trials` (search a seeded sample again).
- `publishing.py`: the allow-list of what `mythlab publish` copies into a static report.

The Dirichlet posterior for win/draw/loss counts, pentanomial statistics and Benjamini-Hochberg wait for engine games (E2) and exploratory scans.

### 4.8 `mythlab.ml` (MythNet)

Local PyTorch, CPU only, trained from scratch. Progression: hand-crafted features with a linear model and gradient boosting (scikit-learn) as baselines, then a small MLP on a 768-dimensional piece-square encoding plus features, then (only if the MLP is beaten by nothing simpler and data allows) a small residual CNN. Datasets are stored as packed bitboards (12 unsigned 64-bit integers per position, 96 bytes), so 500,000 positions take under 50 MB. See [HARDWARE_AND_STORAGE.md](HARDWARE_AND_STORAGE.md) for why this matters more than batch size.

### 4.8.1 `mythlab.puzzles`

Puzzles for the training pages, from the Lichess puzzle database (CC0). `download.py` fetches the file once into `<data dir>/imports/lichess-puzzles/` (data directory ready, external disk unless allowed, free space and size cap, resumable `.download` file, SHA-256 recorded). `lichess.py` streams the `.csv.zst` row by row. `validate.py` replays every line with python-chess. `selection.py` gives every puzzle a priority from SHA-256 of the seed and its ID, keeps for each of 6 bands times 10 motifs a heap of the best candidates (four times the cell's target), validates only candidates entering a heap, and then picks round robin per band, skipping duplicate IDs, solver positions and source games and moving the share of a motif that runs dry to the others. Memory and validation work therefore do not grow with the file (about 40,000 rows a second on a laptop CPU; the 6.2 million row file takes a few minutes). `engine_check.py` optionally confirms each solving move with a registered engine profile under capped limits, holding the engine slot. `collections.py` writes the immutable collection with its provenance and report under `<data dir>/puzzles/<id>/`, and the public packs (an index plus one compact file per band). `GET /api/puzzles/index.json` and `GET /api/puzzles/<band>.json` serve the newest collection read-only in the local lab.

### 4.9 `mythlab.provenance` and `mythlab.reports`

One module owns ownership and provenance metadata so it is consistent everywhere:

- `OWNER = "Sumit Suman"`, `COPYRIGHT = "Copyright © 2026 Sumit Suman. All rights reserved."`, project name and version.
- `run_fingerprint()`: code version (Git commit if available, otherwise package version plus a "dirty" flag), Python and library versions, OS, engine identity, seeds.
- Exporters stamp metadata into the right place for each format: SVG `<metadata>`, PNG `tEXt` chunks (Author, Copyright, Software), PDF document info (Author, Creator), HTML `<meta name="author">`, JSON `"provenance"` block.
- Chess data is never touched: PGN and FEN exports remain standard. Provenance for a PGN export goes into a sidecar JSON file, not into PGN headers or comments.

---

## 5. Rules authority and the frontend

python-chess on the backend is the rules authority. In the local research lab every board answer comes from it. The public static site (Cloudflare Pages, no backend) answers in the browser instead, with chess.js (BSD-2-Clause): it generates legal moves and SAN, checks FEN syntax, detects checkmate, stalemate and insufficient material, and reads and writes PGN. `frontend/src/board/rules.ts` adds the few position checks chess.js does not make (castling rights, en passant square, the side not to move in check, more than two checkers, too much material), the 75-move and fivefold endings, the draw claims and the lab's position ID, and reports problems with the API's codes and messages. `pgn.ts` wraps chess.js's PGN reader and writer. No python-chess code is copied or translated into the browser (see [THIRD_PARTY_AUDIT.md](../legal/THIRD_PARTY_AUDIT.md)), and the browser does not try to match python-chess on edge cases: it can differ in error wording, Shredder-style castling letters, a full-move number of 0, early draw claims and PGN files with illegal moves, which the browser refuses whole. A fixture generated by the backend (`backend/tests/board_parity.py`, written to `frontend/src/board/parity.fixture.json`) records the backend's legal moves, SAN, FEN after each move, check and position IDs for a set of games; the frontend tests compare the browser rules with it, and a backend test fails if the fixture falls out of date. `frontend/src/board/service.ts` chooses the server or the browser rules by build mode, and both raise the same error shape. The build mode is decided in `frontend/src/build-mode.ts`; see [DEPLOYMENT.md](../setup/DEPLOYMENT.md).

In the local lab:

- Every request carries the start position and the full list of UCI moves (`POST /api/board/state`). The backend replays them with python-chess and returns the move history in SAN, every legal move (UCI and SAN), check status, claimable draws and the game outcome.
- Sending the whole history, rather than a single FEN, is deliberate: threefold and fivefold repetition can only be decided with the history, and the server keeps no session state.
- A move is made by sending the same history plus one move. Locally, the round trip is a few milliseconds, which is fast enough for drag and drop.

Static research: the public site cannot run Python, so research is exported as static JSON with `mythlab publish` (`backend/mythlab/publish.py`): a catalogue of datasets with source and licence, and one read-only report per locked experiment. Engine analysis, dataset building and experiment runs stay in the local lab.

Board component: `react-chessboard` (MIT licence), with a custom SVG overlay layer for heatmaps, arrows and structure annotations. Chessground (used by Lichess) is excellent but GPL-3.0; see [../legal/LICENSING.md](../legal/LICENSING.md).

Charts: Apache ECharts (tree-shakeable, so the bundle only contains the chart types used). Plotly.js was considered and rejected for bundle size.

### 5.1 Game review in the browser

The analysis board's game review (`frontend/src/analysis/`) runs Stockfish in the browser in both the local lab and the public site, with no server involved. The engine is Stockfish.js 19.0.2, lite single-threaded WebAssembly, served unmodified from `/engine/` (licensing in [THIRD_PARTY_AUDIT.md](../legal/THIRD_PARTY_AUDIT.md)).

- `engine.ts` starts the engine in its own Web Worker only when a review begins, completes the UCI handshake and runs one search at a time with `go depth D movetime T`. The engine receives the game's start and moves (`position fen ... moves ...`), so it sees repetitions. A watchdog asks the engine to stop when a search overruns its time plus a grace period, and terminates the worker if it does not answer; cancelling works the same way, so the CPU is always released.
- `presets.ts`: Quick (depth 10, 0.3 s, 2 lines), Standard (depth 14, 1 s, 3 lines) and Deep (depth 18, 3 s, 3 lines). Phones, low-memory devices and data-saving connections default to Quick with a 16 MB hash; others to Standard with 64 MB.
- `review.ts` analyses every position that is not already finished, in order, and judges each move by expected score, the Elo formula E = 1 / (1 + 10^(-cp/400)) from the mover's side, with a forced mate counted as 1 or 0. A move's loss is the best line's expected score minus the played move's: its own line when the engine searched it, otherwise the next position's evaluation. From 0.08 it is an inaccuracy, from 0.15 a mistake, from 0.25 a blunder; a move with no alternative is "only move". A missed mate is a forced mate the move did not keep; a missed win is a best line of at least 0.85 answered by a move below 0.70. Each side also gets the average centipawn loss, with scores capped at 1,000 centipawns. These thresholds are Chess MythLab's own choices.
- Analysis pauses while the tab is hidden, results are cached for the page's lifetime, and the review fills in position by position.
- The interface shows an evaluation graph (White's expected score, with marks for inaccuracies, mistakes, blunders and missed wins), marks in the move list, the engine's best move as an arrow, the judgement of each move, and up to three engine lines from the position before and after it, which open on a preview board without changing the game.

### 5.2 Chess.com games on the analysis board

`frontend/src/sources/chesscom.ts` lets the analysis board, in both builds, list a player's recent standard games and load one into the board and the game review. The browser fetches the player's archive list and the newest month (and the month before when the newest has fewer than ten games) from `https://api.chess.com`, in sequence, with plain GETs that carry no cookies, no referrer and no custom headers. It runs only when a visitor presses "Find games", keeps nothing, and fails with instructions to paste the PGN when the browser cannot read the answer (a network failure or a CORS refusal look the same to the page). The static site's CSP allows this one outside origin in `connect-src`.

### 5.3 Practice from custom positions

`frontend/src/practice/` adds a position editor and games against the browser engine, in both builds, with no server involved beyond the board service.

- `editor.ts` holds the editor's rules as pure functions: placing and moving pieces, the castling rights a placement allows, building the FEN, reading a pasted FEN, and `problems()`, which explains why a position cannot be played. After its own checks (kings, back-rank pawns, piece counts, the side not to move in check) it calls `board/rules.ts` `parseFen`, so a position the editor accepts is one the board accepts, and it refuses positions that are already over.
- `PracticeGame.tsx` checks every move with the board service (python-chess in the local lab, chess.js on the public site) and asks the engine only for the reply. `levels.ts` defines six levels as Stockfish's Skill Level plus a depth and time limit; `UciEngine.setSkillLevel` sends the option through the same queue as searches. A search is cancelled (UCI `stop`, with the engine's watchdog behind it) when the moves, the level or the page change, and the worker is terminated when the game is left.
- `game.ts` decides whose move a ply is, what a take-back removes (the player's last move and the reply), how the result reads, and rewrites the exported PGN's headers with chess.js.
- `session.ts` keeps the game in progress in `localStorage` under `chess-mythlab-practice`, and checks stored data before using it.
- The analysis board reads `moves=` next to `fen=` in its link (at most 1,200 UCI moves, otherwise ignored), which is how a practice game opens for review.

### 5.3.1 Puzzles in the browser

`frontend/src/puzzles/` reads the packs from `/research/puzzles/` on the public site and from `/api/puzzles/` in the local lab (`data.ts`, which checks the format and drops malformed puzzles). The index lists the bands; choosing one downloads that band's file only, cached for the page's lifetime. `PuzzleTrainer.tsx` shows the position before the opponent's move, plays it, and judges each move: the stored move, or any move the board service reports as checkmate. The board is locked while a move is checked, so a fast second move cannot be judged against a stale position. `progress.ts` keeps the level, motif and solved IDs in `localStorage` under `chess-mythlab-puzzles` (at most 5,000 IDs) and picks an unsolved puzzle next.

### 5.3.2 Game links

`frontend/src/links/gameLinks.ts` parses a link with the URL parser and accepts only exact Lichess and Chess.com hosts and known game paths; the request URL is built from the validated game ID, never from the pasted text. A Lichess game is one GET to `lichess.org/game/export/<id>` with only the CORS-safelisted `Accept` header, so there is no preflight. Lichess documents its cross-origin header for successful answers only, so a missing game can look like a blocked connection; the message covers both. A Chess.com game is found by `findGame` in `sources/chesscom.ts`, which reads one player's monthly archives one at a time, newest first, at most 12. Variant games are refused, because the board plays standard chess.

Share links are hash routes: `#/explorer?fen=...&moves=...&ply=...`, `#/puzzles?band=...&id=...` and `#/practice?fen=...`. The part after `#` is not sent to the server, and player names are not included.

### 5.3.3 Learning progress

`frontend/src/learning/store.ts` keeps one versioned record in `localStorage` under `chess-mythlab-progress`: puzzle attempts and solved IDs, practice results and review summaries, each list capped. It is separate from the lab's database, datasets and experiments, and works the same in both builds. Every entry is validated on load and on import. `mergeProgress` unions two records, so importing the same file twice changes nothing. An unreadable record is copied to `chess-mythlab-progress-unreadable` before a new one starts; if that copy fails, saving stays off and the page says so.

Nothing derived is stored. `stats.ts` replays the rating from the attempts, so merged records give the same rating on every device. `glicko.ts` implements Glickman's published algorithm and is tested against the worked example in his paper. Each first try is one rating period against the puzzle's Lichess rating (deviation 80). A new rating starts at 1500 with deviation 200, not the paper's 350, so one early miss does not cost over 400 points.

### 5.3.4 Learn

`frontend/src/course/` is the interactive course. `lessons.ts` and `master.ts` hold the units as typed data (`types.ts`: read, collect, move, tap, choice, play and demo steps), `steps.tsx` plays each kind of step with chess.js, and `Board.tsx` wraps the shared board. `App.tsx` imports the course lazily, so its lessons are a separate file fetched only when Learn is opened. It makes no other requests.

`progress.ts` keeps finished lessons and stars in `localStorage` under `chess-mythlab.course.progress.v1`, separate from the learning progress record and from research data. The page saves only after a change. A record it cannot read is copied to `chess-mythlab.course.progress.unreadable` first, and if the copy fails nothing is saved over it. Importing merges or, after a confirmation, replaces. Lesson and unit IDs are the keys of saved progress, so they must not change once published.

### 5.4 Themes and the Support dialog

Colour tokens are role names (surfaces, text, accent, evidence, charts) defined in `frontend/src/styles/tokens.css`; `:root[data-theme="light"]` redefines them for the light theme. Components read only tokens, so both themes apply everywhere. Colours that depict White and Black (`--side-white`, `--side-black`, the evaluation bar) and the board squares do not change between themes. `frontend/src/theme/theme.ts` sets the attribute and keeps the choice in `localStorage` under `chess-mythlab-theme`; `public/theme-boot.js`, a same-origin script in `index.html`, applies it before the first paint because the CSP forbids inline scripts.

The About page's Support dialog (`frontend/src/support/`) shows a fixed Solana address, pinned by a test, and a QR code drawn in the browser by qrcode-generator (MIT), which is imported only when the dialog opens. It makes no network requests and does not interact with wallets.

---

## 6. API boundaries

All routes under `/api`. JSON in and out. Interactive OpenAPI documentation is served at `/docs` while the API runs. Errors from the chess core use a structured body, for example `{"detail": {"type": "fen_error", "message": ..., "problems": [...]}}` with HTTP 422. Pydantic schemas in `app/schemas` are separate from SQLAlchemy models, so the database can change without breaking the API.

| Resource | Routes | Phase |
|---|---|---|
| Health | `GET /health` | 1 (implemented) |
| System | `GET /system/diagnostics?sizes=`, `GET /system/storage`, `GET /system/about` | 1 (implemented) |
| Board | `POST /board/state`, `GET /board/features?fen=`, `POST /board/pgn/import`, `POST /board/pgn/export` | 1 (implemented) |
| Datasets | `GET /datasets`, `POST /datasets` (creates a job), `GET /datasets/{id}` (with manifest), `GET /datasets/{id}/stats`, `POST /datasets/{id}/remove` (exact name required) | 2 (implemented) |
| Positions | `GET /datasets/{id}/positions?after=&limit=&<filters>`, `GET /datasets/{id}/positions/{position_id}`, `GET /datasets/{id}/export?format=fen|csv&limit=&<filters>` | 2 (implemented) |
| Engines | `GET /engines?include_retired=`, `GET /engines/candidates`, `POST /engines` (register a path), `GET /engines/{id}` (options, profiles, checks), `POST /engines/{id}/retire`, `POST /engines/{id}/profiles`, `POST /engines/{id}/checks` (queues a benchmark or determinism job), `POST /engines/{id}/analyse` (synchronous, capped), `GET /engines/{id}/log?lines=` | 3 (implemented) |
| Jobs | `GET /jobs` (with worker status), `GET /jobs/{id}`, `POST /jobs/{id}/cancel`, `POST /jobs/{id}/resume` | 2 (implemented) |
| Experiments | `GET/POST /experiments`, `POST /experiments/{id}/lock`, `POST /experiments/{id}/verify`, `POST /experiments/{id}/versions` | 4 (implemented) |
| Compiler | `POST /compiler/interpret` (text to proposed spec, never auto-saved) | 4 |
| Runs and evidence (local lab only) | `GET /experiments/{id}/runs` (runs, readiness, budget profiles, latest analysis), `POST /experiments/{id}/runs` (queues or resumes a run), `POST /experiments/{id}/analyses` (queues an analysis), `GET /experiments/{id}/analysis` | 5, 6 (implemented for E1) |
| Puzzles | `GET /puzzles/index.json`, `GET /puzzles/{band}.json` (newest collection, read-only, same format as the static packs) | Milestone 6 (implemented) |
| Models | `GET /models`, `GET /models/{id}`, `POST /models/train` (job) | 7 |
| Reports | `GET /reports/{experiment_id}?format=html|json|pdf` | 6, 8 |

Progress reporting: the Explore data page polls `GET /jobs` every 2 seconds while a job is active and every 10 seconds otherwise; the worker writes progress at most every 2 seconds. Server-sent events can replace polling later without changing the job model.

Large lists are always paginated with keyset pagination (`?after=<row_id>&limit=50`, at most 200), never by returning everything. Unknown filter names are rejected with HTTP 422, so a misspelt filter cannot silently return unfiltered data.

---

## 7. Technology choices and alternatives considered

| Concern | Choice | Alternatives considered | Reason |
|---|---|---|---|
| Rules | python-chess | own move generator | Correctness; own generator is a later learning exercise at most |
| API | FastAPI + Pydantic v2 | Django | Async-friendly, schema-first and lighter; Django brings an ORM and admin interface the project does not need |
| Metadata DB | SQLite (WAL) + SQLAlchemy 2 + Alembic | PostgreSQL | Zero setup, one file, enough for one user; Postgres stays an optional deployment target |
| Bulk data | Parquet on HDD, written and queried with Polars | CSV, SQLite for everything, thousands of JSON files, DuckDB | Columnar, compressed, sequential reads suit an HDD; lazy scans read only the needed columns; one library for both writing and querying keeps the install small |
| DataFrames | Polars, not pandas by default | pandas | Lower memory, lazy scans, streaming; pandas only where a library requires it |
| Jobs | SQLite job table + one worker process | Celery + Redis, RQ, APScheduler | No extra services, durable, simple cancellation |
| ML | PyTorch CPU + scikit-learn | TensorFlow, JAX | Requirement, ecosystem, CPU wheels |
| Board UI | react-chessboard + SVG overlay | chessground (GPL), own SVG board | Licence and overlay freedom |
| Charts | ECharts | Plotly, Recharts, D3 | Bundle size versus capability |
| Static report figures | Matplotlib (Agg backend) | Plotly + Kaleido | Kaleido ships a headless browser; Matplotlib is lighter and supports PNG/SVG/PDF metadata |
| Packaging | uv (pip as fallback) | Poetry, conda | Fast, lockfile, cache location configurable to the HDD |

Dependency ranges are declared in `backend/pyproject.toml` and `frontend/package.json` and were verified on Python 3.14 and Node.js LTS in December 2026.

---

## 8. Security and privacy posture

- No network calls at runtime except those the user explicitly triggers (for example a dataset download command, which prints the URL and asks first, or a Chess.com import, which names the player and months). No telemetry, no analytics, no fonts or scripts from CDNs; fonts are self-hosted.
- No secrets are needed for core features. `.env` is gitignored; `.env.example` documents variables without values.
- File uploads (PGN, documents) are size-limited, parsed in streaming mode and never executed.
- The API binds to `127.0.0.1` by default.
- The public site runs the same code with `CHESSMYTHLAB_MODE=public`, which adds GitHub sign-in (its only outbound calls), per-account ownership, rate limits and quotas, route gating and redaction. See [PUBLIC_MODE.md](PUBLIC_MODE.md) and [DEPLOYMENT.md](../setup/DEPLOYMENT.md).

---

## 9. Open design questions

| Question | Needed by | Current default |
|---|---|---|
| Use of Lichess CC0 game and evaluation data alongside local PGN collections | Phase 2 | Support both; download only on an explicit command that shows the URL first |
| Static, read-only public demo of finished reports | Phase 10 | Not planned until reports exist |
| Exploration of Apple-silicon acceleration (MPS) for MythNet | Phase 7 | CPU only, which is the supported baseline |

---

Copyright © 2026 Sumit Suman. All rights reserved.

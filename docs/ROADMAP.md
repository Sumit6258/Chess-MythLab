# Roadmap

Status: Phases 0 to 3 are complete (version 0.3.0). Later phases are planned work; their scope may narrow as results come in. No release dates are committed.

## Minimum viable product: one complete experiment

The first major milestone is a vertical slice rather than a broad feature set:

> Explore positions on a real board, build a dataset of game-derived positions, configure the bishop-pair experiment, lock it, run it against a local Stockfish with a fixed profile, and read a classified result with intervals, limitations and counterexamples that open on the board. The same run can be reproduced from the command line.

The MVP spans Phases 1 to 6 and is restricted to:

- one design: paired counterfactual static evaluation (evidence level E1);
- one fully wired template (bishop pair), plus "knight on the rim" to show that the template system generalises;
- one evaluator: a local UCI engine;
- a results view with board, distribution, interval, classification and counterexamples.

Outside the MVP: MythNet, engine-versus-engine matches, natural-language compilation beyond rules, research memory, PDF export and deployment.

## Phase overview

| Phase | Theme | Key output | Resource gate | State |
|---|---|---|---|---|
| 0 | Research and architecture | Architecture, data model, methodology, design system | none | Complete |
| 1 | Foundation and visual chessboard | Diagnostics, storage contract, chess core, metadata database, board API, explorer UI | none | Complete (0.1.0) |
| 2 | Position Foundry | Streaming PGN import, filters, deduplication, Parquet datasets, job worker, position browser | data directory initialised on the external drive | Complete (0.2.0) |
| 3 | Local engine infrastructure | UCI adapter, immutable engine profiles, benchmark, determinism check, analysis | a locally installed UCI engine | Complete (0.3.0) |
| 3.1 | Public deployment | Public mode (sign-in, ownership, limits, gating, deletion), container image, deployment and restore procedure | owner approval of hosting (Stage C) | Stages A and B and deployment readiness implemented. On hold: paid hosting is not approved, and local use comes first |
| 3.2 | Public static site (Milestone 1.5) | Separate local and static builds; board rules in the browser on chess.js; a published research catalogue (`mythlab publish`) with read-only reports; Cloudflare Pages free tier | owner review and deployment | Complete |
| 3.3 | Browser game review (Milestone 2) | Stockfish WebAssembly in a Web Worker; every position evaluated; best moves, inaccuracies, mistakes, blunders, missed wins and mates; evaluation graph; alternative lines; presets, progress, cancellation | owner review; engine source mirror (in place) | Implemented and tested; awaiting the owner's review |
| 3.4 | Games from Chess.com (Milestone 3) | Local import job from the Published-Data API (serial requests, retries, ETag cache, resumable per month) into uploads and datasets with not-cleared provenance that is never published; a browser game loader on the analysis board for review | owner review; live check of the API and of browser access (CORS) on the owner's machine | Implemented and tested against a simulated API; awaiting the owner's review |
| 3.5 | Simulation Arena and Evidence Engine, E1 (Milestone 4) | Resumable runs of locked experiments with idempotent trials; statistics, classification, subgroups, budget sensitivity, counterexamples, reproduce; local run panel and report; evidence in published reports | owner review | Implemented and tested with a scripted engine; awaiting the owner's review |
| 3.6 | Custom position practice (Milestone 5) | Position editor with validation; games against browser Stockfish at six levels with hints, take-back, resign, draw claims, PGN export and review on the analysis board; session kept in the browser. Alongside: light theme, optional Support dialog, typography refinements | owner review | Implemented and tested; awaiting the owner's review. Next: puzzles (Milestone 6), then game links and learning progress (Milestone 7) |
| 3.7 | Puzzles (Milestone 6) | Resumable download of the Lichess puzzle database (CC0) to the data drive; streaming, validated, deduplicated selection of about 3,000 puzzles balanced across six levels and ten motifs, with provenance and an optional engine check; static packs loaded one level at a time; Puzzles page with hints, solutions and progress in the browser | owner review; the owner downloads the source file and publishes the first collection | Implemented and tested with constructed puzzle files; awaiting the owner's review. Next: game links and learning progress (Milestone 7) |
| 3.8 | Game links and learning progress (Milestone 7) | Open a Lichess or Chess.com game from its link in the browser; Chess MythLab share links for games, positions and puzzles; Progress page with puzzle rating, accuracy, streaks, practice results and review history, kept in the browser with versioned export and import | owner review | Implemented and tested; the live Lichess and Chess.com requests are for the owner to confirm |
| 3.9 | Learn (added by the owner outside the milestones) | Interactive chess course, 82 lessons in 17 units; progress in the browser with export and import; loaded only when opened | none | Implemented and tested |
| 4 | Experiment builder and Myth Compiler | Templates, specification validation, locking and versioning, history | none | Implemented; awaiting review |
| 5 | Simulation Arena | Paired evaluation runs with resume and cancel; colour-swapped game pairs | none | Evaluation runs implemented (3.5); game pairs planned |
| 6 | Evidence Engine | Statistics, classification, sensitivity analysis, counterexamples, report view | none | Implemented for E1 (3.5); E2 statistics and HTML export planned |
| 7 | MythNet | Baselines, MLP, training pipeline, model cards | storage guard passes for the PyTorch install | Planned |
| 8 | Research visualisation | Heatmaps, structure overlays, comparisons, exports, end-to-end browser tests | storage guard passes for one Playwright browser | Planned |
| 9 | Research memory and local NLP | BM25 and TF-IDF retrieval with citations, compiler improvements | none | Planned |
| 10 | Engineering hardening | Accessibility and performance review, security review, demo experiments | none | Planned |

---

## Phase 1: Foundation and visual chessboard (complete)

Delivered in 0.1.0:

- `mythlab.provenance`: owner, copyright, version, run fingerprints
- `mythlab diagnose`: hardware, storage and tool report (CLI, API and System page)
- `mythlab.storage`: settings, marker-based data-directory contract, `storage init|status|doctor`, crash-safe atomic writes, internal free-space guard
- `mythlab.chess`: FEN validation with typed problems, deterministic position keys and IDs, colour swap, history replay with full draw rules, streaming PGN reader, PGN import and export, feature extraction version 1
- SQLite with WAL, SQLAlchemy 2 models and an Alembic baseline migration
- FastAPI routes under `/api/system`, `/api/board` and `/api/health`
- React interface: application shell, Specimen Board (drag and click moves, legal-move hints, last move, check, castling, en passant, promotion picker), SAN move list with navigation, FEN and PGN import and export, feature card, System and About pages

Verification: backend unit, property-based and API tests (pytest, Hypothesis), Ruff, mypy in strict mode; frontend unit and component tests (Vitest), TypeScript strict type checking; a production build exercised in a browser. See [setup/DEVELOPMENT.md](setup/DEVELOPMENT.md).

## Phase 2: Position Foundry (complete)

Delivered in 0.2.0:

- `mythlab.position_foundry`: streaming reader for `.pgn` and `.pgn.zst`, deterministic per-game sampling (opening skip, cap per game, minimum ply gap, seed), static exchange evaluation, quiet-position test version 2, quality score version 2 with named flags, colour-swap transform with lineage, FEN list import, random-play generator labelled `random_legal`
- Parquet parts (zstd) with an explicit schema, a dataset-wide `row_id`, deduplication by position key, atomic part writes and a provenance manifest
- Polars read layer: filters, keyset pagination, diversity statistics and streaming FEN or CSV export
- `mythlab.jobs`: SQLite job table, single-worker lock, heartbeats and stale detection, progress, cancel, resume from checkpoints, memory ceiling, graceful SIGINT, SIGTERM and SIGHUP handling
- Command line (`worker`, `foundry`, `jobs`, `datasets`, `serve --worker`), API routes under `/api/datasets` and `/api/jobs`, and the Position Foundry page

DuckDB was replaced by Polars for the read layer: Polars covers both writing and reading, so one columnar library is installed instead of two.

Exit criteria, as measured during development (Linux, 2 CPU cores; a synthetic PGN of 30,000 random-play games, 4.8 MB compressed):

| Criterion | Result |
|---|---|
| At least 100,000 positions from a PGN source | 119,764 positions in 3 parts, 8.6 MB on disk, 84 s |
| Peak memory recorded and within budget | 264 MB peak resident memory, against a 1,500 MB default ceiling |
| Interruption and resume without duplicates | Stopped with SIGINT at 31%, resumed: identical rows, order and bitboards to the uninterrupted run |
| Tests for deduplication, seed reproducibility, feature correctness | Covered by the backend suite, including crash-between-flush-and-checkpoint and memory-ceiling interruptions |

Query timings on the same dataset: first page 28 ms, deep page 8 ms, a three-condition filter 17 ms, full statistics 47 ms, export of 16,844 quiet positions as FEN 27 ms. These figures come from synthetic games on a different machine from the reference Mac; real-game throughput on the reference hardware has not been measured yet.

## Phase 3: Local engine infrastructure (complete)

Delivered in 0.3.0:

- `mythlab.engines`: engine registry with binary SHA-256 and re-verification before every use, detection from the configured path, `PATH` and the usual install locations (nothing is downloaded), immutable profiles validated against the engine's options and this machine, a cross-process engine slot, per-engine rotating logs
- Engine sessions: cleared state before every search, own process group, watchdog for hung engines, one restart after a crash or hang, confirmed shutdown
- Benchmark and determinism check as background jobs; capped analysis with MultiPV
- Command line (`mythlab engine ...`), API routes under `/api/engines`, the Engines page and the Explorer's analysis card
- A scripted fake UCI engine for the test suite; real-engine tests skipped when no engine is installed

Exit criteria, as measured during development (Linux, 2 CPU cores, the Debian build of Stockfish 16; the reference Mac has not been measured yet):

| Criterion | Result |
|---|---|
| Tests run against a fake engine, so CI needs no Stockfish | 40 engine tests and 6 API tests need no real engine (all engine processes in them are the fake engine); 4 real-engine tests are skipped without one |
| Determinism: same position, same node limit, cleared hash, identical score and best move | Default profile (200,000 nodes, 1 thread): identical move, score, nodes, depth and line in all 8 reference positions, over 3 repeats plus a fresh process each |
| Determinism is a measured property, not an assumption | With 2 threads, results differed in 7 of 8 positions. A 200 ms time limit happened to agree on an idle machine; such a profile is reported as not reproducible in general and never passes |
| Benchmark | 618,000 nodes per second with 1 thread and Hash 128; engine start-up 138 ms; engine peak memory 277 MB; about 0.32 s per 200,000-node evaluation |
| No orphan processes | Verified after normal shutdown, an engine crash, a hung engine, SIGKILL of the parent process, and SIGTERM to `mythlab serve --worker` during a running benchmark |

Findings that shaped the implementation:

- MultiPV changes the main line: with 3 lines and 300,000 nodes the best move in a test position was d4, with 1 line it was Bb5. MultiPV is therefore part of a profile.
- When a node limit stops a MultiPV search part-way through an iteration, lines can come from different depths, so a lower-ranked line may show a higher score. The interface shows the engine's ranking and the depth of each line.
- python-chess's own command timeouts left its event-loop thread waiting forever after a hung engine. Timeouts are therefore enforced by a watchdog that kills the engine, which python-chess handles as an ordinary termination.

## Phase 4: Experiment builder and Myth Compiler

1. Pydantic `ExperimentSpec` version 1 with validators
2. YAML templates: bishop pair, knight on the rim
3. Rule-based concept extraction with a documented vocabulary; unsupported phrases are reported, never guessed
4. Builder interface with live population counts, arm previews on boards, decision settings and locking
5. Persistence, versioning and history

Exit criteria: a locked specification cannot be modified; unknown variables are rejected.

State: implemented. A locked experiment is refused by the ORM and by SQLite triggers; unknown fields are rejected at every level of the spec and in every request body; `mythlab experiment verify` redraws a locked experiment and matches its hash and every stored position (tests in `backend/tests/test_compiler.py` and `test_api_experiments.py`). Arm previews use the boards; end-to-end browser tests stay in Phase 8.

## Phase 5: Simulation Arena

1. Paired counterfactual executor: build arms, validate, evaluate, store trials idempotently
2. Progress, cancellation, resume and interruption detection
3. Colour-swapped game pairs between engine profiles, with PGN stored per game
4. Live run view

Exit criteria: a worker killed mid-run resumes to completion with no duplicate or missing trials.

State: items 1, 2 and 4 implemented (Milestone 4). `backend/tests/test_simulation.py` kills a real worker process with SIGKILL mid-run, resumes the job and checks that every unit and arm has exactly one trial. Item 3 (engine games, E2) is not implemented.

## Phase 6: Evidence Engine

1. Statistics module tested against reference values
2. Classification rule exactly as specified in the methodology
3. Subgroups, Holm correction, sensitivity analysis
4. Counterexample selection
5. Report view and JSON and HTML export with provenance

Exit criteria: simulated data with known effects (zero, inside the ROPE, clearly positive, clearly negative) produces the expected classifications at the expected rates.

State: items 1 to 4 implemented for E1 (Milestone 4); the report view is the local lab's Evidence panel and the published report, and JSON export is `mythlab experiment report --json` plus `mythlab publish`. HTML export is not implemented. `backend/tests/test_evidence.py` checks the exit criterion with 40 simulated experiments for each of five effects (zero, inside the ROPE, on its boundary, clearly positive, clearly negative).

## Phase 7: MythNet

1. Training set builder with group-based splits and a leakage test
2. Baselines: material formula, linear regression, gradient boosting
3. MythNet-MLP 0.1 on piece-square inputs plus features
4. Batch-size probe, training loop with early stopping, rolling checkpoints on the external drive
5. Evaluation: MAE, RMSE, calibration, outcome-bucket accuracy, breakdown by position type, comparison with engine evaluations
6. Model cards generated from stored metrics
7. Then: pairwise comparison head, concept probing, an optional small CNN

Exit criteria: MythNet outperforms the baselines on the held-out test set, or its model card states that it does not.

## Phase 8: Research visualisation

Heatmaps (control, attacks, king danger), pawn-structure overlays, outposts and weak squares, multi-board comparison, evaluation graphs, experiment comparison, PNG, SVG and PDF export with metadata, and end-to-end browser tests with a single browser.

## Phase 9: Research memory and local NLP

Ingestion, chunking, BM25 and TF-IDF retrieval with citations and source tracking. A trained embedding model or small Transformer is added only if BM25 is measurably insufficient on a labelled evaluation set.

## Phase 10: Engineering hardening

Accessibility review, performance review, security review, demonstration experiments built from real stored results, and release notes.

---

Copyright © 2026 Sumit Suman. All rights reserved.

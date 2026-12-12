# Roadmap

Status: Phases 0 to 2 are complete (version 0.2.0). Later phases are planned work; their scope may narrow as results come in. No release dates are committed.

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
| 3 | Local engine infrastructure | UCI adapter, immutable engine profiles, benchmark, determinism check, analysis | a locally installed UCI engine | Planned |
| 4 | Experiment builder and Myth Compiler | Templates, specification validation, locking and versioning, history | none | Planned |
| 5 | Simulation Arena | Paired evaluation runs with resume and cancel; colour-swapped game pairs | none | Planned |
| 6 | Evidence Engine | Statistics, classification, sensitivity analysis, counterexamples, report view | none | Planned |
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

## Phase 3: Local engine infrastructure

1. Engine registry and detection from a configured path (no downloads)
2. Engine profiles, immutable once used; defaults `Threads=1`, `Hash=128`
3. `mythlab engine bench`
4. Determinism check: same position, same node limit, cleared hash, identical score and best move across runs. If this does not hold on a machine, the methodology is adjusted and documented.
5. Capped single-position analysis endpoint with MultiPV
6. Engine logs, crash restart, no orphan processes

Exit criteria: tests run against a scripted fake UCI engine so continuous integration does not need Stockfish; real-engine tests are skipped when no engine is configured.

## Phase 4: Experiment builder and Myth Compiler

1. Pydantic `ExperimentSpec` version 1 with validators
2. YAML templates: bishop pair, knight on the rim
3. Rule-based concept extraction with a documented vocabulary; unsupported phrases are reported, never guessed
4. Builder interface with live population counts, arm previews on boards, decision settings and locking
5. Persistence, versioning and history

Exit criteria: a locked specification cannot be modified; unknown variables are rejected.

## Phase 5: Simulation Arena

1. Paired counterfactual executor: build arms, validate, evaluate, store trials idempotently
2. Progress, cancellation, resume and interruption detection
3. Colour-swapped game pairs between engine profiles, with PGN stored per game
4. Live run view

Exit criteria: a worker killed mid-run resumes to completion with no duplicate or missing trials.

## Phase 6: Evidence Engine

1. Statistics module tested against reference values
2. Classification rule exactly as specified in the methodology
3. Subgroups, Holm correction, sensitivity analysis
4. Counterexample selection
5. Report view and JSON and HTML export with provenance

Exit criteria: simulated data with known effects (zero, inside the ROPE, clearly positive, clearly negative) produces the expected classifications at the expected rates.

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

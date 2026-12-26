![Project Screenshot](chess-mythlab.png)

# Chess MythLab

**Don't just believe chess principles. Test them.**

**Live site:** [https://chess.sumitsuman.com](https://chess.sumitsuman.com)

Chess MythLab is a computational laboratory for chess. Its goal is to turn widely repeated chess wisdom, such as "the bishop pair is better than two knights" or "a knight on the rim is dim", into controlled, reproducible experiments, and to report what the evidence supports, what it contradicts and what it cannot yet decide, always together with the conditions under which it was measured.

It is not a playing site or an engine wrapper. Chess engines are optional external instruments; the experiment design, statistics and machine-learning components are developed as part of the project. Alongside the research, the public site offers free training tools: an analysis board with game review, practice from any position against Stockfish in the browser, and puzzles from the Lichess puzzle database.

## Project status

**Version 0.3.0 plus unreleased work: experiment builder, Simulation Arena, Evidence Engine, practice from custom positions, puzzles, game links and learning progress.** The chess core, storage layer, diagnostics, an interactive position explorer, the Position Foundry for reproducible position datasets, local UCI engine integration (registry, immutable profiles, benchmark, determinism check and capped analysis), the experiment builder with the Myth Compiler (templates, question parsing, validated specifications, locking, versioning and verification), and the evaluation of locked experiments are implemented and tested. Evaluation is engine belief (evidence level E1): every unit and arm is searched with the locked profile, and the Evidence Engine classifies the result exactly as the methodology describes. Engine games (E2) and MythNet are not implemented yet. No experimental findings have been published yet.

| Available | In development |
|---|---|
| Interactive board with complete chess rules | Engine games from experiment positions (evidence level E2) |
| FEN and PGN import and export | MythNet, a locally trained evaluation model |
| Position identity and feature extraction | |
| Practice from custom positions against Stockfish in the browser | |
| Puzzles at six levels, balanced across tactical motifs (Lichess puzzle database, CC0) | |
| Games opened from Lichess and Chess.com links; share links | |
| Learning progress in the browser, with export and import | |
| Interactive chess course: 82 lessons in 17 units, from the first moves to master level | |
| Light and dark themes | |
| Position Foundry: reproducible, resumable position datasets | |
| Local engines: registry, profiles, benchmark, determinism check, analysis | |
| Experiment builder and Myth Compiler: templates, locking, versions, verification | |
| Simulation Arena and Evidence Engine: resumable runs, intervals, tests, classification, published reports | |
| Hardware and storage diagnostics, external-drive storage with crash-safe writes | |

## Features

**Position explorer**
- Board with drag-and-drop and click-to-move, legal-destination hints, last-move and check highlighting, and a promotion picker that offers all four pieces
- Castling, en passant, promotion, checkmate, stalemate, insufficient material, the 75-move rule and fivefold repetition, plus claimable threefold repetition and fifty-move draws
- SAN move list with keyboard and click navigation; playing from an earlier position replaces the later moves
- FEN loading with specific error messages for impossible positions; PGN import (main line, with reported errors) and standard PGN export

**Practice** (`frontend/src/practice`)
- Position editor: place pieces from a palette, drag to move or remove, side to move, castling rights, FEN in and out, with validation before a game starts
- Games against Stockfish 19 in the browser at six levels (skill setting plus a short search; not ratings), with hints, take-back, restart, resign, draw claims and PGN export
- Review any practice game on the analysis board; the game in progress survives a reload

**Puzzles** (`backend/mythlab/puzzles`, `frontend/src/puzzles`)
- About 3,000 puzzles from the Lichess puzzle database (CC0), balanced across six levels and ten motifs (forks, pins, skewers, discovered attacks, sacrifices, checkmates and more)
- Every solution replayed with python-chess; duplicates by ID, position and source game removed; Lichess IDs, ratings, themes and provenance kept
- Each level is its own file, so a visitor downloads only the level being played; hints, solutions, and solved puzzles remembered in the browser

**Game links and progress** (`frontend/src/links`, `frontend/src/learning`)
- Open a public Lichess or Chess.com game from its link; copy a link to any game, position or puzzle on Chess MythLab
- Puzzle rating (Glicko-2), accuracy by motif and level, streaks, practice results and reviewed games
- Kept in the browser only: no account and no sync; JSON export and import move it between devices

**Learn** (`frontend/src/course`)
- Interactive course: 82 short lessons in 17 units, with moves made on the board and a reason for every answer
- Finished lessons and stars kept in the browser only, with JSON export and import (merge or replace)

**Position Foundry** (`backend/mythlab/position_foundry`)
- Datasets from PGN files (plain or `.pgn.zst`), random legal play, FEN lists, or a colour-swap transform of an existing dataset
- Deterministic sampling: the same input, parameters and seed always give the same dataset in the same order
- Quiet-position test based on static exchange evaluation, and a quality score with named penalty flags, so experiment inputs can be screened before use
- Parquet storage on the external drive with deduplication, a manifest recording the source file hash, parameters, seed and software versions, and explicit labels on every constructed position
- Generation runs in a background worker with progress, cancellation, a memory ceiling and graceful shutdown; interrupted jobs resume from the last saved part and finish with exactly the same result as an uninterrupted run
- Diversity statistics and histograms, filtering on position features, a position browser, and streaming FEN or CSV export

**Local engines** (`backend/mythlab/engines`)
- Engines are installed by the user and registered by path; nothing is downloaded. Each engine is identified by the SHA-256 of its binary, and a changed binary is refused until registered again
- Immutable profiles fix threads, hash, search limit and number of lines; a profile with a node limit and one thread is marked reproducible
- Every search starts from a cleared engine state; crashed or hung engines are restarted once; no engine process is ever left running, even after a forced quit
- A benchmark measures speed and memory on the machine in use, and a determinism check verifies that a profile returns the same move and score on repeated runs, including from a fresh process
- Capped analysis with up to five lines and the engine's own win/draw/loss figures, on the Analysis board, the API and the command line

**Experiment builder and Myth Compiler** (`backend/mythlab/compiler`)
- Questions in plain words are mapped to a template through a documented vocabulary; phrases outside it are reported, never guessed
- Two templates: bishop pair versus bishop and knight versus two knights on the same squares, and a rim knight moved to the nearest valid central square
- Strict, versioned specifications: unknown fields are rejected at every level, and the canonical JSON is hashed when the experiment is locked
- Live population counts and arm previews on boards; every constructed position must be legal, leave the side not to move out of check and not leave the substituted piece hanging
- Locking draws every unit deterministically from the seed and stores the spec and positions permanently; a locked experiment cannot be changed, only followed by a new version, and `mythlab experiment verify` redraws it and checks every stored position

**Chess core** (`backend/mythlab/chess`)
- python-chess as the rules authority in the local lab; the public static site checks moves in the browser with chess.js
- Stateless replay of start position plus move list, so repetition rules are applied correctly
- Deterministic position IDs from a normalised position key (en passant kept only when a capture is legal)
- Feature extraction, version 1: material signature and balance, game phase, bishop pair, isolated, doubled and passed pawns, pawn islands, open and half-open files, locked pawn pairs, an openness index, mobility and king-zone pressure
- Streaming PGN reader with flat memory use

**Storage and diagnostics**
- Bulk data confined to an external drive identified by a marker file; the application never creates the data folder or the marker on its own and refuses folders on the repository's disk by default
- Atomic writes (`F_FULLFSYNC` on macOS), a read-only storage doctor that reports interrupted writes without deleting anything, and a free-space guard for internal storage
- `mythlab diagnose`: OS and architecture (including Rosetta detection), CPU, memory, internal and external storage, environment sizes, PyTorch and Stockfish availability, with a verdict tied to measured values

## How it is built

| Layer | Technology |
|---|---|
| Core library | Python 3.12+ (developed on 3.14), python-chess, Pydantic, Polars, zstandard |
| API | FastAPI, Uvicorn, SQLAlchemy 2, Alembic, SQLite in WAL mode |
| Interface | React 19, TypeScript, Vite, react-chessboard, self-hosted IBM Plex and Source Serif 4 |
| Quality | pytest, Hypothesis, Ruff, mypy (strict), Vitest, Testing Library |

The core library has no web dependencies; the FastAPI layer is a thin adapter over it, and every feature is also available from the `mythlab` command line. Design details are in [docs/architecture/ARCHITECTURE.md](docs/architecture/ARCHITECTURE.md).

## Quick start

Requirements: Python 3.12 or newer, Node.js 22.12 or newer, and optionally an external drive for data.

```bash
git clone https://github.com/Sumit6258/chess-mythlab.git
cd chess-mythlab
cp .env.example .env                    # set CHESSMYTHLAB_DATA_DIR to a folder on the external drive

cd frontend && npm ci && npm run build && cd ..

cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
mythlab diagnose
mythlab storage init
mythlab serve --worker                  # http://127.0.0.1:8000, with the background job worker
```

Engine features need a locally installed UCI engine such as Stockfish (GPL-3.0, installed separately, for example with `brew install stockfish`):

```bash
mythlab engine detect
mythlab engine register /opt/homebrew/bin/stockfish
mythlab engine bench ENGINE_ID --now
mythlab engine check ENGINE_ID --now
```

A first dataset can be built from the Explore data page or from the command line:

```bash
mythlab foundry random --name "Random baseline" --games 1000 --seed 1
mythlab foundry pgn /path/to/games.pgn.zst --name "Club games" --seed 1
mythlab datasets list
```

Real games of one player can also come from the Chess.com Published-Data API, from the Import from Chess.com card on the same page or from the command line. Imported games stay in the local lab: Chess.com grants no licence to redistribute them, so datasets built from them are never published.

```bash
mythlab chesscom archives PLAYER
mythlab chesscom import PLAYER --from 2026-09 --to 2026-11 --time-class blitz --dataset "PLAYER blitz" --now
```

A locked experiment is evaluated, analysed and checked from its page in the local lab or from the command line:

```bash
mythlab experiment run MYTH-0001.v1 --now
mythlab experiment analyse MYTH-0001.v1 --now
mythlab experiment reproduce MYTH-0001.v1 --sample 20
```

Full instructions, including macOS notes and troubleshooting: [docs/setup/INSTALLATION.md](docs/setup/INSTALLATION.md).

## Testing

```bash
cd backend && python -m pytest && ruff check . && python -m mypy
cd frontend && npm run typecheck && npm test
```

The backend suite includes rules tests for edge cases, Hypothesis property tests on randomly generated legal positions, a simulated hard crash during a file write, a check that database models match their migrations, interruption tests showing that cancelled, crashed and resumed dataset jobs reproduce an uninterrupted run exactly, and engine tests against a scripted fake UCI engine that crashes, hangs or answers randomly on demand, so no engine is needed to run the suite. See [docs/setup/DEVELOPMENT.md](docs/setup/DEVELOPMENT.md).

## Design principles

- **Traceable numbers.** Every result will be linked to a locked specification, dataset manifests, engine identity, seeds and code version.
- **Engine evaluations are not proof.** Findings will be labelled by evidence level (engine belief, engine play, tablebase result, human game outcomes), and these levels are never pooled.
- **No universal verdicts.** Classifications state the conditions tested: supported, contradicted, no meaningful difference, inconclusive, or insufficient samples.
- **Local by design.** No external AI services and no telemetry; models are trained and run on the local machine. A local installation makes no runtime network calls of its own; the only outbound requests are Chess.com imports, made one at a time and only when the lab owner asks for them. The public site at chess.sumitsuman.com is a static build with no backend and no tracking: its analysis board checks moves in the browser, can load a player's recent games from Chess.com when a visitor asks, and shows research only when it is published from the local lab.
- **Modest hardware.** The reference target is 8 GB of RAM, CPU only, limited internal storage and an external drive for bulk data.

## Documentation

| Document | Contents |
|---|---|
| [Architecture](docs/architecture/ARCHITECTURE.md) | System structure, modules, API, technology choices |
| [Hardware and storage](docs/architecture/HARDWARE_AND_STORAGE.md) | Reference hardware, resource budgets, macOS behaviour, diagnostics |
| [Data model](docs/architecture/DATA_MODEL.md) | Identifiers, database tables, dataset schemas, experiment specification |
| [Experiment methodology](docs/research/EXPERIMENT_METHODOLOGY.md) | Designs, metrics, statistics, decision rule, reproducibility |
| [Myth Compiler vocabulary](docs/research/VOCABULARY.md) | Every phrase the question parser understands and what it sets |
| [Datasets and models](docs/research/DATA_AND_MODELS.md) | Current state, data sources, manifest and model-card requirements |
| [Prior work](docs/research/PRIOR_WORK.md) | Research and tools this project relates to |
| [Roadmap](docs/ROADMAP.md) | Milestones and phase plan |
| [Design system](docs/design/DESIGN_SYSTEM.md) and [wireframes](docs/design/WIREFRAMES.md) | Visual identity and layouts |
| [Installation](docs/setup/INSTALLATION.md) and [development](docs/setup/DEVELOPMENT.md) | Set-up, commands, tests, conventions |
| [Public mode](docs/architecture/PUBLIC_MODE.md) and [deployment](docs/setup/DEPLOYMENT.md) | How the public site works and how it is deployed, backed up and restored |
| [Licensing](docs/legal/LICENSING.md) and [third-party audit](docs/legal/THIRD_PARTY_AUDIT.md) | Copyright status, third-party licences and distribution obligations |

## Contributing, support and security

Chess MythLab is developed and maintained by one person. Bug reports and well-scoped suggestions are welcome through GitHub issues; see [CONTRIBUTING.md](CONTRIBUTING.md), [SUPPORT.md](SUPPORT.md) and [GOVERNANCE.md](GOVERNANCE.md). Security issues should be reported privately as described in [SECURITY.md](SECURITY.md). Participation is governed by the [Code of Conduct](CODE_OF_CONDUCT.md). Changes are recorded in [CHANGELOG.md](CHANGELOG.md).

## Citation

Citation metadata is provided in [CITATION.cff](CITATION.cff).

## Licence

Copyright © 2026 Sumit Suman. All rights reserved. The repository is published for reading and evaluation; no licence to reuse, modify or redistribute the code is granted. See [LICENSE.md](LICENSE.md). Third-party components remain under their own licences; see [docs/legal/LICENSING.md](docs/legal/LICENSING.md) and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Author

Chess MythLab is created and maintained by **Sumit Suman**.

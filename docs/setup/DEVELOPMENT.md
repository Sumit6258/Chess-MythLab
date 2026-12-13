# Development and Testing

This guide covers the code layout, quality checks and conventions used in Chess MythLab. Installation is described in [INSTALLATION.md](INSTALLATION.md).

## 1. Layout

```
backend/
  mythlab/            core library (no web imports)
    chess/            validation, position identity, replay, PGN, features
    compiler/         Myth Compiler: spec, templates, vocabulary, population, transforms, locking jobs
    database/         SQLAlchemy models, sessions, migrations runner
    diagnostics/      hardware and environment report
    engines/          UCI sessions, registry, profiles, engine slot, logs, checks, analysis
    jobs/             SQLite job queue, single worker, checkpoints, signals
    position_foundry/ sources, sampling, quality, Parquet writer and reader, dataset jobs
    provenance/       ownership metadata and run fingerprints
    storage/          data-directory contract, atomic writes, guards, doctor
    cli.py            `mythlab` command
    cli_engine.py     `mythlab engine` commands
    cli_experiment.py `mythlab experiment` commands
    config.py         typed settings (CHESSMYTHLAB_* variables)
  app/                FastAPI adapters: routes, schemas, dependencies
  migrations/         Alembic environment and revisions
  tests/              pytest suite and fixtures
frontend/
  src/chessboard/     Specimen Board, move list, promotion picker, pure game logic
  src/components/     application shell, feature card
  src/engines/        Engines page parts, Explorer analysis panel, pure engine helpers
  src/experiments/    experiment builder parts, arm boards, job watcher, pure builder logic
  src/foundry/        Position Foundry components, form and filter logic, shared job poller
  src/pages/          Explorer, Position Foundry, Experiments, Engines, System, About, Account, Privacy
  src/services/       typed API client
  src/styles/         design tokens and styles
docs/                 architecture, research, design and setup documents
```

The dependency rule is one-directional: `app` imports `mythlab`; `mythlab` never imports `app`.

## 2. Backend checks

From `backend/` with the virtual environment active:

```bash
python -m pytest              # unit, property-based and API tests
ruff check .                  # lint
ruff format --check .         # formatting
python -m mypy                # strict type checking of mythlab and app
```

Test design:

- Every test builds its own `Settings` with temporary folders (`tests/conftest.py`), so the suite never reads the real `.env` or touches an external drive.
- Rules tests (`test_rules.py`) cover castling through and out of check, en passant timing and pins, all promotion pieces, checkmate, stalemate, insufficient material, and threefold and fivefold repetition.
- Property-based tests (`test_properties.py`) generate random legal positions with Hypothesis and check invariants such as "colour swap twice is the identity" and "features are colour-symmetric".
- `test_storage.py` simulates a hard crash in a subprocess (`os._exit` mid-write) and verifies that the previous file survives and that the doctor reports the orphan without deleting it.
- `test_database.py` fails if a model changes without a matching migration.
- `test_provenance_and_cli.py` checks that every Python source file carries the copyright header.
- `test_foundry_core.py` covers sources (plain and zstd PGN, byte progress, variants, FEN lists), deterministic sampling, static exchange values including x-rays and promotions, a Hypothesis bound check for static exchange, the quiet test, quality flags and colour-swap lineage.
- `test_dataset_storage.py` checks the writer (deduplication, atomic parts, reopening) and compares every reader filter with an independent Polars query, along with pagination, statistics and exports.
- `test_jobs.py` covers the queue state machine, stale jobs and the single-worker lock, and interrupts dataset generation by cancellation, graceful shutdown, the memory ceiling and a crash between a part flush and its checkpoint. In each case the resumed dataset must equal an uninterrupted reference row for row.
- `test_worker_lifecycle.py` starts a real `mythlab serve --worker`, stops it with SIGTERM and with SIGKILL, and checks that the worker never outlives the server; it also runs six concurrent first-start migrations against one fresh database.
- `test_engines.py` runs the engine code against `tests/fake_uci_engine.py`, a scripted UCI engine with deterministic, noisy, crashing, crash-once, hanging, silent, non-UCI and minimal modes. It covers registration and binary verification, profile validation and immutability, cleared state before each search, crash restart, the hang watchdog, the engine slot across processes, log rotation, the analysis caps, both check jobs, the command line, and that an engine exits when its parent process is killed with SIGKILL.
- `test_api_engines.py` exercises the engine routes, including the busy (409), changed-binary (409) and crashed-engine (502) responses.
- `test_engines_real.py` repeats key checks against a real engine: a mate in one, a determinism check, MultiPV ranking and the SIGKILL orphan test. It uses `CHESSMYTHLAB_TEST_ENGINE` if set, otherwise the usual install locations, and is skipped when no engine is found.
- `test_api_foundry.py` exercises the dataset and job routes, including rejection of unknown filter names and the typed-name confirmation for removal.
- `test_compiler.py` covers the experiment spec (unknown fields at every level, invalid values, a stable hash), templates, the vocabulary (table-driven questions, unsupported phrases, consistency), transforms (only the intended squares change, seeded choices, nearest valid square, and a Hypothesis test that every accepted variant is legal), population counts against an independent count from the stored FENs, the deterministic draw, locking, verification (including a tampered position), versions, draft removal, the dataset guard and the account purge. Locked experiments are tested against both the ORM listener and the SQLite triggers.
- `test_api_experiments.py` exercises the experiment routes and jobs end to end, an interrupted lock that leaves the draft unchanged and then resumes, a draft changed after the lock request, the `mythlab experiment` command line, and public mode: isolation between accounts, limits, unpublished profiles and account deletion. `tests/compiler_fixtures.py` builds seeded FEN datasets and a profile with a recorded determinism check.
- `test_storage.py::TestInspect::test_not_writable` is skipped when tests run as root, because root ignores file permissions.

## 3. Frontend checks

From `frontend/`:

```bash
npm run typecheck             # TypeScript strict mode
npm test                      # Vitest: game logic, highlights, components, Foundry logic and pages, API client, provenance
npm run build                 # production build into dist/
```

The interface holds no chess rules. `src/chessboard/game.ts` manages history and navigation only; legality, SAN and outcomes always come from the API.

## 4. Database migrations

Schema changes are made in `backend/mythlab/database/models.py` and captured in a new revision under `backend/migrations/versions/`. The test suite compares the models with the migrated schema and fails on any difference. The API and `mythlab storage init` apply pending migrations automatically; `mythlab db upgrade` applies them explicitly.

## 5. Conventions

| Topic | Convention |
|---|---|
| Python style | Ruff (rules configured in `pyproject.toml`), line length 100, type hints everywhere, `mypy --strict` clean |
| TypeScript style | `strict`, `noUncheckedIndexedAccess`, no unused locals or parameters |
| File headers | Every source file starts with the project name and copyright line |
| Errors | The chess core raises typed errors (`FenError`, `MoveError`, `PgnError`); the API maps them to HTTP 422 with a structured body |
| Determinism | Identifiers are derived with SHA-256, never Python's `hash()`; random processes take explicit seeds |
| Files | Bulk writes go through `mythlab.storage.atomic`; nothing is deleted automatically |
| Chess data | PGN and FEN exports stay standard; provenance never goes inside them |
| Generated data | Datasets, databases, checkpoints, engine binaries and tablebases are never committed (see `.gitignore`) |

## 6. Continuous integration

`.github/workflows/ci.yml` runs the backend checks (pytest, Ruff, mypy) and the frontend checks (type check, Vitest, build) on every push and pull request. The backend suite includes `tests/test_public_mode.py`, which runs the application in public mode: cross-account isolation, gated routes, CORS and request checks, sign-in, limits, uploads, redaction, deletion and restore.

`.github/workflows/container.yml` is started by hand from the Actions tab. It builds the public-server image and smoke-tests it (see [DEPLOYMENT.md](DEPLOYMENT.md)).

## 7. Public mode during development

Public mode can be run without Docker by setting, in `.env`:

```
CHESSMYTHLAB_MODE=public
CHESSMYTHLAB_ALLOWED_ORIGINS=http://localhost:5173
CHESSMYTHLAB_FRONTEND_URL=http://localhost:5173
CHESSMYTHLAB_PUBLIC_API_URL=http://localhost:8000
```

Then start the API with `mythlab serve --worker`, prepare it once with `mythlab admin bootstrap` (registers `CHESSMYTHLAB_STOCKFISH_PATH` and publishes two profiles), and start the frontend with `VITE_API_BASE=http://localhost:8000 npm run dev`. Remove the lines to return to local mode; the database works in both.

## 8. Locked server requirements

The server image installs exactly the versions and SHA-256 hashes in `backend/requirements/server.lock.txt`. After changing dependencies in `pyproject.toml`, regenerate it and review the difference:

```bash
cd backend
uv pip compile pyproject.toml --python-version 3.14 --python-platform x86_64-manylinux_2_28 \
  --generate-hashes --no-header --output-file requirements/server.lock.txt
```

Every new package is added to docs/legal/THIRD_PARTY_AUDIT.md and THIRD_PARTY_NOTICES.md with its licence.

---

Copyright © 2026 Sumit Suman. All rights reserved.

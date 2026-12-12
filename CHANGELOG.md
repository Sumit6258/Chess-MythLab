# Changelog

All notable changes to Chess MythLab are documented in this file. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses [semantic versioning](https://semver.org/).

## [Unreleased]

Public deployment (planned release 0.3.1). Implements Stages A and B of the approved deployment plan; no new research features.

### Added

- Deployment mode `CHESSMYTHLAB_MODE` (`local` by default, or `public`). Local mode keeps every earlier behaviour; public mode refuses to start without exact allowed origins, the frontend URL and the API URL.
- GitHub sign-in for public mode: OAuth authorization code with PKCE, single-use state bound to the starting browser, server-side sessions whose cookie is Secure, HttpOnly and SameSite=Lax and stored only as a hash. Only the GitHub user number and login are kept. Implemented with the standard library; no new dependency.
- Ownership: datasets and jobs carry an `owner_id`; visitors see curated content and their own, and another account's object answers 404. Curated datasets are read-only for visitors.
- Limits: per-minute request limits, analysis limits per minute and per day, node, line and time caps per tier, per-account dataset, position, storage and upload limits, at most one running and three queued jobs per account, a run-time limit per visitor job, and round-robin job claiming across accounts. Every limit is a setting; engine limits start low.
- PGN uploads (`POST /api/uploads`), streamed to the data directory with size, type and content checks, replacing server file paths in public mode. Uploads also work locally and move to `trash/` when removed.
- Published engine profiles: the administrator chooses which reproducible profiles visitors may use (`mythlab engine publish`); registration, profile creation, checks, logs, diagnostics and storage status do not exist in public mode.
- Permanent deletion in public mode after a seven-day grace period, for datasets, uploads and accounts, with a deletion ledger kept in the database and as a file in the data directory, reapplied at every start and after a restore so deleted data never returns. Account deletion signs the user out everywhere.
- Dataset provenance (source, URL, licence, period, retrieval date, processing), required for curated public datasets and stored in `provenance.json`.
- `GET /api/session`, `GET /api/ready`, account routes, and administrator commands: `mythlab admin bootstrap`, `mythlab engine publish|unpublish|published`, `mythlab deletions list|purge|reapply`, `mythlab users list|signout-all`, `mythlab capacity`.
- Security headers, CORS for the configured origins only, origin and client-header checks on state-changing requests, a request-body size limit, redaction of server paths and internal errors, and no OpenAPI pages in public mode.
- Container image (`deploy/docker/Dockerfile`) with hash-locked Python packages and Stockfish 17 from Debian, a Compose stack with Litestream and cloudflared, environment templates, and a manual Container workflow that builds and smoke-tests the image.
- Frontend: configurable API address (`VITE_API_BASE`), sign-in and account page, privacy notice, PGN upload in the dataset form, curated badges and source details, read-only engine page and hidden administration on the public site, and Cloudflare Pages headers (`frontend/public/_headers`).
- Root `LICENSE.md` with the existing "All rights reserved" notice, a link to the live site in the README, and a third-party licence audit (`docs/legal/THIRD_PARTY_AUDIT.md`).

### Fixed

- The frontend no longer treats an HTML page returned with status 200 as empty data. This is why requests to `/api/*` on the deployed site failed silently: the static host answered with its index page. The client now reports that the API is not reachable at that address.

### Changed

- When the public server runs `mythlab serve --worker`, the worker is restarted automatically if it exits unexpectedly.
- Dataset creation and removal requests reject unknown fields.

## [0.3.0] - 2026-12-12

Local engine infrastructure release (Phase 3).

### Added

- Engine registry: a locally installed UCI engine is registered by path. Registration starts it once to read its UCI name, author and options, records the SHA-256 of the binary, and creates a `default` profile. Nothing is ever downloaded; `mythlab engine detect` only lists existing programs in the configured path, on `PATH` and in the usual install locations.
- Binary verification before every use. A changed binary (for example after `brew upgrade stockfish`) is refused with an explanation; registering the path again creates a new engine, so stored results stay tied to the exact binary that produced them.
- Engine profiles: threads, hash, search limit (nodes, depth or time), MultiPV and extra UCI options, validated against the options the engine reports and against this machine (cores, a hash ceiling). Profiles are never edited; the database refuses changes. A profile is marked reproducible only with a node or depth limit and one thread.
- Engine sessions: every search starts from a cleared engine state (`ucinewgame`), the engine runs in its own process group, hung or crashed engines are killed and restarted once, and processes are always stopped and confirmed gone. A killed parent leaves no engine behind, because the engine sees end of input and quits.
- One engine at a time across the API and the worker, enforced by a file lock; a refused request names what holds the engine.
- Benchmark job: speed (nodes per second), engine start-up time, peak engine memory and estimated seconds per evaluation at 50,000, 200,000 and 1,000,000 nodes, on eight fixed reference positions.
- Determinism check job: each reference position is searched several times in one process and once in a fresh process. The check passes only when best move and score never change and the profile is reproducible in principle.
- Capped single-position analysis with MultiPV (up to 5 lines), engine win/draw/loss figures and expected score, through the API, the command line and the Explorer.
- Per-engine log files with every UCI line sent and received, rotated at 512 KB with two backups.
- Command line: `mythlab engine detect|register|list|show|retire|profile|bench|check|analyse|log`.
- API: `/api/engines` (list, candidates, register, detail, retire, profiles, checks, analyse, log).
- Web interface: Engines page (registration with detected candidates, profiles, checks with per-position results, engine log) and an Engine analysis card in the Explorer.
- `mythlab diagnose` lists registered engines.
- Tests run against a scripted fake UCI engine (deterministic, noisy, crashing, hanging, silent and minimal modes), so continuous integration needs no engine. Tests against a real engine run when one is installed and are skipped otherwise.

### Changed

- The Foundry and Engines pages share one job poller; the job strip labels engine jobs by engine and profile, and a queued job reads "waiting for the worker".

## [0.2.0] - 2026-12-12

Position Foundry release (Phase 2).

### Added

- Position Foundry: builds datasets of positions from PGN files (`.pgn` or zstandard-compressed `.pgn.zst`), from random legal play, from FEN lists, and by transforming an existing dataset (colour swap).
- Deterministic sampling: each game gets its own random stream derived from the dataset seed and the game index, so the same inputs and seed always produce the same dataset, in the same order.
- Static exchange evaluation with x-rays and promotion bonuses, used by quiet-position test version 2 (not in check, no winning capture, no promotion available) and position quality score version 2 with named penalty flags.
- Dataset storage in Parquet parts with an explicit, flat schema, a dataset-wide `row_id`, deduplication by position key, atomic part writes and a `manifest.json` with full provenance (source file SHA-256, parameters, seed, software fingerprint, counts).
- Constructed positions are always labelled: transformed rows carry `origin=constructed`, the transform name, the parent position ID and the parent's game group, so they can never be mistaken for positions from real games.
- Background jobs: a SQLite job queue, a single-worker lock, progress reporting in the most meaningful unit (bytes read for PGN files), cancellation, a per-job memory ceiling, stale-job detection, and graceful SIGINT, SIGTERM and SIGHUP handling.
- Resumable generation: progress is checkpointed after every part is written, and a resumed job produces exactly the dataset an uninterrupted job would have produced.
- Dataset statistics: overview figures, normalised material-signature entropy, top signatures, positions per game, quality flag counts, origins and histograms for phase, openness, quality and material balance.
- Filtering by origin, side to move, phase, openness, material balance, exact material signature, quiet positions, check, bishop pair, passed pawns and quality; keyset pagination; streaming FEN and CSV export.
- Dataset removal moves the dataset folder into `trash/` inside the data directory; nothing is deleted automatically.
- Command line: `worker`, `foundry pgn|random|fen|transform`, `jobs list|show|cancel|resume`, `datasets list|show|export|remove`, and `serve --worker`.
- API: `/api/datasets` (list, create, detail, statistics, positions, single position, export, remove) and `/api/jobs` (list with worker status, detail, cancel, resume).
- Web interface: Position Foundry page with a job strip, dataset list, dataset creation form, diversity statistics with interactive histograms and table views, filter presets and a full filter editor, a position browser with a read-only board, export links, removal with typed-name confirmation, and an "Open in Explorer" link. The Explorer accepts `#/explorer?fen=...` links.
- New dependencies: Polars (MIT) for columnar storage and queries, and zstandard (BSD-3-Clause) for compressed PGN input.

### Fixed

- `mythlab serve --worker` stopped with SIGTERM no longer leaves the worker process running. A worker started by `serve` also stops gracefully if the server process disappears without cleanup.
- Database migrations are serialised across processes. Before this, the API and the worker could both migrate a fresh database at the same moment and one of them would fail.

## [0.1.0] - 2026-12-12

Foundation release.

### Added

- Architecture, data model, experiment methodology, design system, roadmap and hardware documentation.
- `mythlab` command-line interface: `version`, `diagnose`, `storage init|status|doctor`, `db upgrade`, `position inspect`, `serve`.
- Hardware and environment diagnostics with a verdict, including Rosetta detection on macOS.
- External data-directory contract based on a marker file, crash-safe atomic writes (`F_FULLFSYNC` on macOS), a read-only storage doctor and an internal free-space guard.
- Chess core on python-chess: FEN validation with specific problem reports, deterministic position keys and IDs, colour swap, stateless history replay with all draw rules, streaming PGN reader, PGN import and export.
- Position feature extraction, version 1.
- SQLite metadata database (WAL mode) with an Alembic baseline migration and a data-directory registry.
- FastAPI endpoints: `/api/health`, `/api/system/diagnostics`, `/api/system/storage`, `/api/system/about`, `/api/board/state`, `/api/board/features`, `/api/board/pgn/import`, `/api/board/pgn/export`.
- Web interface: application shell, Specimen Board with drag and click moves, legal-move hints, check and last-move highlighting and a promotion picker; SAN move list with navigation; FEN and PGN tools; position feature card; System and About pages; responsive layout.
- Test suites: pytest with Hypothesis property tests and a simulated crash test; Vitest component and unit tests.
- Continuous integration workflow, community health files and third-party notices.

[0.3.0]: https://github.com/Sumit6258/chess-mythlab/releases/tag/v0.3.0
[0.2.0]: https://github.com/Sumit6258/chess-mythlab/releases/tag/v0.2.0
[0.1.0]: https://github.com/Sumit6258/chess-mythlab/releases/tag/v0.1.0

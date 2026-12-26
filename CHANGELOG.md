# Changelog

All notable changes to Chess MythLab are documented in this file. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses [semantic versioning](https://semver.org/).

## [Unreleased]

### Added (Learn)

- A Learn page (`#/learn`) in both builds: an interactive chess course of 82 lessons in 17 units, from how the pieces move to opening theory, calculation, positional play, theoretical endgames and classic games. Moves are made on the board and every answer gets a reason. Tests check that every stored line and demo is legal and that the course data is complete. Progress is kept in the browser with JSON export and import.
- The home page links to the course, and the Privacy page says that its progress is kept in the browser.

### Fixed (Learn)

- Opening Learn no longer writes over stored course progress that cannot be read (damaged, or from a newer version). That record is copied to `chess-mythlab.course.progress.unreadable` and the page says so; if it cannot be copied, it is left in place and nothing is saved over it.
- Importing course progress offers a merge, which keeps the best stars for each lesson, next to a confirmed replace.

### Changed (Learn)

- The course is a separate file, downloaded only when Learn is opened. If it cannot be loaded, the page offers a reload.
- Learn has its own navigation icon instead of sharing the analysis board's.

### Added (Milestone 7: game links and learning progress)

- Game links on the analysis board. A Lichess link opens that game at the linked move, fetched by the browser from `lichess.org/game/export/<id>`. A Chess.com link needs the username of either player, because the Chess.com public API has no lookup by game number; the browser then searches that player's last 12 months, newest first. Only Lichess and Chess.com game URLs are accepted, checked before any request. Requests carry no cookies or referrer, can be cancelled, time out after 20 seconds and are capped in size. Missing games, rate limits, blocked connections, variant games and bad links are explained, with a button to paste the PGN instead.
- Copy link buttons for games and positions (with the current move), puzzles and practice positions. The links are Chess MythLab URLs that hold only the position, moves or puzzle ID.
- A Progress page (`#/progress`) in both builds: puzzle rating with its history, first-try accuracy by motif and level, weakest motifs, activity calendar and streaks, practice results by engine level, and reviewed games that can be reopened. The rating is Glicko-2 against each puzzle's Lichess rating; only the first try at a puzzle counts, and a hint, a wrong move or the shown solution counts as a miss.
- Progress is kept in the browser only, with no account, server or sync. Export writes a versioned JSON file. Import checks every entry, shows what the file holds before anything changes, and merges by default; replacing or resetting needs a confirmation. Damaged, foreign and newer-version files are refused with a reason. A stored record that cannot be read is copied aside, never overwritten.

### Changed (Milestone 7)

- The Content-Security-Policy `connect-src` in `frontend/public/_headers` allows `https://lichess.org` as well as `https://api.chess.com`.
- Puzzles solved before this version are carried over into the progress record.

### Fixed (Milestone 6)

- `mythlab puzzles build` rejected every row of the real Lichess puzzle database. The database writes game links as `https://lichess.org/game/<id>...`, but the reader only accepted `https://lichess.org/<id>...`, so every row was counted as unreadable. Both forms are now accepted, and the source game ID used for duplicate detection is taken from the matched pattern (with the old slicing it would have been `game` for every puzzle, leaving one puzzle in the whole selection). The test fixtures now use the real link form, and regression tests use real records from the database.
- The build report lists how many rows reached each stage (read, readable, rating range, listed motif, quality filters, rules check, selected) with the reasons rows stopped at each; an empty build prints the same breakdown instead of a bare error.

### Added (Milestone 6: puzzles)

- `mythlab puzzles download` fetches the Lichess puzzle database (`lichess_db_puzzle.csv.zst`, CC0) into `<data dir>/imports/lichess-puzzles/` on the external drive. It refuses a data directory on the repository's disk unless allowed, checks free space and a 3 GB cap, keeps an interrupted download as a `.download` file and continues it with an HTTP Range request, and records the URL, size, SHA-256 and time in `source.json`.
- `mythlab puzzles build` streams the file without unpacking it and keeps a deterministic selection (3,000 by default) balanced across six difficulty bands (by Lichess puzzle rating) and ten motifs: forks, pins, skewers, discovered attacks, sacrifices, checkmates, deflections, decoys, hanging pieces and promotions. Quality filters keep puzzles with a settled rating, high popularity and enough plays. Every selected solution is replayed with python-chess (legal position, every move legal, no early end, mate themes matching the line). Duplicates by ID, by the position the solver sees and by source game are skipped. Memory stays flat however large the file. An optional `--engine` check confirms each solving move with a local engine profile at capped limits. The collection keeps the original Lichess IDs, ratings, themes and game links, the source file's hash and the full selection report, under `<data dir>/puzzles/`.
- `mythlab puzzles publish` writes the public packs: `research/puzzles/index.json` plus one compact file per band. `list` and `show` describe collections. The local lab serves the newest collection at `GET /api/puzzles/index.json` and `GET /api/puzzles/<band>.json`, in the same format.
- A Puzzles page (`#/puzzles`) in both builds: choose a level and optionally a motif, and only that level's file is downloaded. The opponent's move plays first; every move is checked by the board service; any checkmate counts, as on Lichess. There are hints in two steps, show solution, try again, skip, next puzzle, links to analyse the puzzle on the board or practise from its position, and the Lichess puzzle and game links. Level, motif and solved puzzles are kept in the browser; the next puzzle is an unsolved one. Links such as `#/puzzles?band=b3&id=...` open a given puzzle.

### Added (Milestone 5: custom position practice)

- A Practice page (`#/practice`, in both builds): a position editor and games against Stockfish 19 running in the browser. The editor places pieces from a palette by click, moves them by drag, removes them by dragging off the board or with the eraser, sets the side to move and the castling rights the placement allows, and reads or copies a FEN. Practice starts only from a playable position: one king each, no pawns on the first or eighth rank, plausible material, the side not to move not in check, the analysis board's own position checks, and a game that is not already over.
- Six engine levels combine Stockfish's Skill Level with a short search (depth 1 and 0.1 s up to depth 16 and 1.5 s). They are not ratings and make no Elo claims. Every search is bounded by depth and time and is cancelled when the game changes under it, the level changes or the page is left.
- During a game: hints (a full-strength search drawn as an arrow), take-back of the player's last move and the reply, restart, resign with confirmation, draw claims when threefold repetition or the fifty-move rule allows them, earlier positions from the move list, PGN download and copy with practice headers and the result, and a link that opens the game on the analysis board for review. The game in progress is kept in the browser's storage, so a reload continues it.
- The analysis board opens a start position plus moves from a link (`#/explorer?fen=...&moves=e2e4,e7e5`), and has a "Practise from here" link for the current position.
- `UciEngine.setSkillLevel`, queued like searches and clamped to 0 to 20.

### Added (alongside Milestone 5)

- A light theme. The dark theme stays the default; a pawn button in the header switches themes (a white pawn in the dark theme, a black pawn in the light theme), and the choice is kept in the browser. `public/theme-boot.js` applies a saved choice before the first paint, as the CSP allows no inline scripts. Every page, board panel, chart, modal and component reads the same tokens; colours that depict White and Black, and the board squares, stay the same in both themes.
- An optional Support link at the bottom of the About page. It opens a dialog with the Solana (SOL) network, the existing public receiving address, a QR code of that address alone and a Copy address button. It states that support is entirely optional; it connects no wallet, requests no transaction and sends no request. The QR code is drawn by qrcode-generator 2.0.4 (MIT), loaded only when the dialog opens.
- A shared modal component with focus moved in and kept inside, Escape and backdrop to close, and focus returned to the opener.

### Changed (alongside Milestone 5)

- Typography and consistency: medium and semibold weights of IBM Plex Sans and Source Serif 4 for buttons, labels and headings, a slightly larger body size and line height, consistent 36 px controls (44 px on phones) and card padding, and sentence case where two pages still had all-capital labels.
- The header stays in view while scrolling. The home page lists Practice and describes the in-browser game review on the public site.

### Added (Milestone 4: Simulation Arena and Evidence Engine, evidence level E1)

- Runs of locked experiments in the local lab: every unit and arm is searched with the locked engine profile from a cleared engine state, after rechecking the binary's SHA-256, the profile and its passed determinism check. Each evaluation is stored once as a trial (migration 0007: `runs`, `trials`, `analyses`); cancelling, a crash or a killed worker loses at most the search in flight, and resuming adds exactly the missing trials. Scores are from the side that owns the pieces under study.
- An optional budget sensitivity run with a profile identical to the locked one at four times the node limit.
- The Evidence Engine, on the Python standard library with stored seeds: descriptive statistics, the effect and d_z, a bootstrap interval and a Bayesian credible interval that resample by game, a sign-flip permutation test, a Wilcoxon signed-rank test, Holm adjustment, the classification rule of the methodology with the further investigation flag, subgroups by openness and phase band, the evaluation filter for balanced positions, counterexamples, and the pair-synergy contrast (C2) for the bishop-pair template.
- `mythlab experiment run`, `runs`, `analyse`, `report` and `reproduce` (repeat an analysis from the stored trials and compare every value, optionally searching a sample of positions again), and local-lab API routes for runs and analyses.
- An Evaluation panel on locked experiments with readiness, an estimate from the latest benchmark, progress, cancel and resume, and an evidence report: classification and conditions, intervals against the ROPE, the spread of differences, tables, subgroups, sensitivity, counterexamples on boards and reproducibility details.
- `mythlab publish` includes an experiment's latest analysis in its report (report format 2, copied through an allow-list); the public report page shows the same evidence read-only and still reads format 1.

### Changed (Milestone 4)

- `docs/research/EXPERIMENT_METHODOLOGY.md`: status, a phase band definition for subgroups, and implementation notes for the choices the code makes.

### Added (Milestone 3: games from Chess.com)

- Local lab: one player's games can be imported from the Chess.com Published-Data API over a range of up to 24 months, from the new Import from Chess.com card on the Explore data page or with `mythlab chesscom archives` and `mythlab chesscom import`. Requests go one at a time with a pause between them, bounded retries on 429 and server errors, timeouts, a size limit and ETag revalidation; the User-Agent carries the contact set in `CHESSMYTHLAB_CHESSCOM_CONTACT`, as Chess.com asks.
- The import runs as a background job, newest month first, keeping standard chess only, with optional time classes, rated games only and a game cap. It reports progress per month, can be cancelled and resumes from the last finished month with an identical result.
- Imported games become an upload with a record of their source, and can build a dataset straight away or later. Those datasets carry Chess.com provenance marked as not cleared for redistribution, and `mythlab publish` refuses them and anything derived from them.
- Public site and local lab: "Load a game from Chess.com" on the analysis board lists a player's recent standard games, fetched by the browser only when asked, and loads the chosen one into the board and the game review. When the browser cannot read Chess.com's answer, the page explains how to paste the game's PGN instead.

### Changed (Milestone 3)

- `frontend/public/_headers`: `connect-src` also allows `https://api.chess.com`, for the analysis board's Chess.com game loader. The Privacy page describes the request.
- `GET /api/uploads` in the local lab includes the source of files the lab imported itself.

### Changed (game review usability)

- Inaccuracies, mistakes and blunders are labelled in the move list with ?!, ? and ?? chips on their severity colours, explained in a legend under the moves.
- Selecting a flagged move shows the move played next to the engine's best move, with both evaluations and a plain-language reason (the opponent's best answer, an allowed or missed mate, a missed win, or a drawn position).
- The evaluation graph says how to use it, the best-move arrow is a stronger blue that reads on both square colours and is named under the board, and engine lines stand out, with the first move of each line in bold and the best line marked.

### Added (Milestone 2: game review in the browser)

- Game review on the analysis board: Stockfish 19 (Stockfish.js 19.0.2, lite single-threaded WebAssembly) runs in the browser in its own Web Worker and evaluates every position of the game, or the current position when there are no moves. Nothing is sent to a server, and the engine (1.9 MB) is downloaded only when a review starts.
- Each move is judged by the expected score it gave away: best move, good move, inaccuracy (?!), mistake (?), blunder (??) or only move, with missed mates and missed wins, and a summary per side with the average centipawn loss.
- An evaluation graph with marks that can be clicked or stepped through with the keyboard, review marks in the move list, the best move as an arrow on the board, and engine lines before and after each move that open on a preview board.
- Quick, Standard and Deep presets with an estimate of the time; phones and low-memory devices default to Quick with a smaller hash. Progress, cancellation that always releases the engine, a pause while the tab is hidden, and a watchdog for an engine that stops answering.
- The engine is a pinned npm dependency. The build copies it unmodified into `/engine/` with SHA-256 checks, the GPL text and a notice naming its exact source; the About page links both. Licensing review in `docs/legal/THIRD_PARTY_AUDIT.md`.

### Changed

- `frontend/public/_headers`: `script-src` allows `'wasm-unsafe-eval'` so the engine's WebAssembly can compile.

### Fixed

- The current move in the move list became unreadable while the pointer rested on it.

### Added (Milestone 1.5: local research lab and public static site)

- Two build modes. `local` (the default for `npm run dev` and `npm run build`) is the research lab: requests go to `/api`, which the dev server forwards to `VITE_API_BASE` (default `http://127.0.0.1:8000`). `static` (`npm run build:static`, `VITE_APP_MODE=static`, or any Cloudflare Pages build) is the public site and sends no API request at all. Conflicting settings stop the build instead of falling back to the site's own origin.
- Browser board rules for the static site (`frontend/src/board/`), built on chess.js (BSD-2-Clause): FEN validation reported with the API's problem codes, legal moves, game endings, draw claims, the lab's position IDs, and PGN import and export through chess.js. Move generation is compared in tests with reference output from the backend; validation, endings, claims and PGN are tested against the rules of chess. No python-chess code is copied or translated into the browser.
- `mythlab publish`: writes the public research catalogue (`catalogue.json`, format version 1) and read-only experiment reports from the local lab. Only documented datasets owned by the lab and locked experiments are published; paths and account data are excluded and checked for; unmeasured experiments carry no result.
- Static Explore data and Experiments pages that read the catalogue, with an honest empty state; engines, system status and accounts explain that they belong to the local lab.

### Fixed

- The public site showed "The API address returned a web page instead of data." because the Pages build called `/api` on its own origin, where Pages answers with the site's HTML.
- PGN import answered a malformed FEN tag or an unknown variant with a server error; it is now a 422 client error like other bad input.

### Changed

- `frontend/public/_headers`: `connect-src` allows only the site's own origin.

### Changed (product clarity)

- A home page is now the first screen: what the lab is for, a pair of boards showing the core idea (one position, one change), how a test works with the honest state of each step, questions that can be built today, and those still in development.
- Navigation in plain words, grouped: Home and Analysis board; a Research lab group with Explore data (the Position Foundry) and Experiments; Lab settings with Engines, System status and About. Old links keep working. On phones a Menu button opens the full, labelled navigation instead of a row of icons.
- Explore data explains what a dataset is when there are none, labels every dataset by the kind of evidence it holds (real games, imported positions, synthetic, derived; curated or private on a public server), and marks synthetic data as never evidence about real games. The jobs panel appears only when something is running or can be resumed.
- Experiments shows worked examples when nothing is selected, opens the builder directly from a question link on the home page, shows where an experiment is in the workflow (results are marked as in development), describes template settings in words instead of internal values, and picks position origins that match the chosen datasets.
- The analysis board explains itself, loads a FEN or a PGN from one panel that says how they differ, and keeps the detailed position features behind a disclosure.
- Panel titles, badges and tags are sentence case; tracked capital labels are gone.
- `docs/setup/DEPLOYMENT.md` and the roadmap now say plainly that hosting is on hold and not approved, and that the Lichess archive route is superseded.

Public deployment (Stages A and B of the approved deployment plan, then deployment readiness) and Phase 4, the experiment builder and Myth Compiler. Nothing has been provisioned or deployed.

### Added (Phase 4: experiment builder and Myth Compiler)

- `ExperimentSpec` version 1 (`backend/mythlab/compiler/spec.py`): strict Pydantic models that reject unknown fields at every level, validate arms, the claim, population filters, sample and decision settings (symmetric ROPE containing zero), and serialise to canonical JSON with a SHA-256 hash.
- Two YAML templates: `minor_piece_pair_substitution` (bishop pair versus bishop and knight versus two knights, on the same squares) and `knight_rim_relocation` (a rim knight moved to the nearest valid square of c3 to f6). Templates fix the arms, the owner rule, the fixed filters and the constructed-position checks; a hand-edited spec must still match its template.
- Rule-based question parsing with a documented vocabulary (`backend/mythlab/compiler/vocabulary.yaml`, `docs/research/VOCABULARY.md`): longest-phrase matching, word order that flips the claimed direction, and every phrase outside the vocabulary reported with similar phrases. Nothing is guessed.
- Population counts and a deterministic unit draw: dataset filters run as Polars expressions on the stored columns, units are ordered by `sha256(seed:position_id)`, at most a set number of units per game, and every constructed variant must be legal, leave the side not to move out of check and not leave the substituted piece hanging (static exchange evaluation).
- Persistence, versioning and history (migration 0006): experiments `MYTH-0001.v1`, `.v2` and so on, with parent links and one open draft per hypothesis. A locked experiment and its stored positions cannot change: the ORM refuses the update and SQLite triggers refuse raw SQL.
- Locking and verification as background jobs (`experiment.lock`, `experiment.verify`) with progress, cancellation and the public run-time limit. Nothing is written until the draw is complete, so an interrupted lock leaves the draft unchanged and a resumed one produces the same units. Verification redraws every unit and compares the spec hash and every stored position.
- Locking needs a reproducible engine profile (fixed node or depth limit) with a passed determinism check on this server. Engine evaluation of the units is Phase 5.
- API: `GET /api/templates`, `GET /api/templates/{id}/{version}`, `GET /api/vocabulary`, `POST /api/compiler/parse`, `GET /api/compiler/evaluators`, and `/api/experiments` routes for create, edit, count, preview, lock, verify, versions, history, removal of drafts, the canonical spec file and the stored positions. Public mode applies the dataset ownership rules, needs a sign-in to build, count or preview, and limits experiments and units per account (`CHESSMYTHLAB_USER_MAX_EXPERIMENTS`, `CHESSMYTHLAB_USER_MAX_EXPERIMENT_UNITS`).
- Command line: `mythlab experiment templates|parse|create|list|show|edit|count|preview|lock|verify|new-version|history|export|remove`.
- Frontend: an Experiments page with question compiling (recognised and unrecognised phrases marked), a builder form, live population counts, arm previews on boards with the changed squares marked, decision settings, locking with a typed confirmation and job progress, and the locked record with its lock report, verification, versions and stored units.
- Account deletion removes the account's experiments; a dataset used by a locked experiment cannot be removed.

### Added (deployment readiness)

- Separate `api` and `worker` Compose services sharing the database and data directory; the worker records a heartbeat in the database (migration 0005), `mythlab worker-health` reports it, and `/api/ready` reports a stopped worker.
- Nightly backups: `mythlab backup db|verify|restore-db|manifest|verify-data|prune|status`, `deploy/backup/nightly.sh` (dated database snapshots, dataset manifests, rclone 1.76.1 sync to R2 with dated history, integrity checks and 30-day retention), `restore.sh`, a local restore drill run in CI, and a systemd timer. Litestream syncs every 10 seconds.
- Private image publishing: a release workflow that refuses to push unless the GHCR package exists and is private, never overwrites a tag, records provenance and an SBOM, and prints the digest-pinned image reference. Third-party images are pinned by digest with `deploy/pin-images.sh`.
- A CORS contract (`backend/app/cors_contract.json`) checked against every frontend call in both test suites.
- `mythlab pgn sample`: takes a number of complete games from a PGN stream and stops at a game boundary, with validation and a sample report.
- `docs/setup/DEPLOYMENT.md` rewritten for Ubuntu 24.04: SSH hardening, firewall, automatic security updates, Docker from the official repository, disk monitoring, backups, restore, upgrades and deletion verification; its commands are checked against the CLI in the test suite.

### Added (Stages A and B)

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

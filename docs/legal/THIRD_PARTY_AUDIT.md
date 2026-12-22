# Third-Party Licence Audit

Copyright © 2026 Sumit Suman. All rights reserved.

Audit of every third-party component used by Chess MythLab, made for the public deployment (release 0.3.1 candidate, 12 December 2026). It records versions, licences and the obligations that follow from how each component is used. It does not change the licensing of Chess MythLab's own work, which remains "All rights reserved" ([LICENSE.md](../../LICENSE.md)). This audit is not legal advice.

## 1. Method

- Python runtime packages: the exact set and versions in `backend/requirements/server.lock.txt`, resolved from `backend/pyproject.toml` and locked with SHA-256 hashes. Licences were read from each installed package's metadata (`License-Expression`, licence classifiers and bundled licence files).
- Frontend packages: the production bundle's dependencies from `frontend/package-lock.json`, unchanged since release 0.2.0.
- Server image: the base image, Debian packages and programs installed by `deploy/docker/Dockerfile`, and the separate images in `deploy/docker-compose.yml`.
- Dependency changes: Stages A and B added none to the application. `opentelemetry-api` was already installed as a dependency of FastAPI and is now listed. Authlib, approved for sign-in, was not needed: the two GitHub calls use the Python standard library, which avoids four further packages (Authlib, cryptography, cffi, joserfc). Phase 4 adds PyYAML 6.0.4 (MIT), approved for the experiment templates and vocabulary, pinned with hashes in the lock file; its type stubs (`types-pyyaml`, Apache-2.0) are a development tool only. Playwright, approved for browser tests, is not added: end-to-end browser tests are scheduled for Phase 8, behind the storage guard for one browser.

## 2. Python runtime packages (pinned)

| Package | Version | Licence | Notes |
|---|---|---|---|
| chess (python-chess) | 2.0.0 | GPL-3.0-or-later | See section 5 |
| alembic | 1.20.1 | MIT | |
| annotated-doc | 0.0.7 | MIT | |
| annotated-types | 0.8.0 | MIT | |
| anyio | 4.16.0 | MIT | |
| click | 8.5.1 | BSD-3-Clause | |
| fastapi | 0.168.0 | MIT | |
| h11 | 0.16.0 | MIT | |
| idna | 3.22 | BSD-3-Clause | |
| mako | 1.4.3 | MIT | |
| markupsafe | 3.0.4 | BSD-3-Clause | |
| opentelemetry-api | 1.46.1 | Apache-2.0 | API only; no SDK or exporter is installed, so it records and sends nothing |
| polars, polars-runtime-32 | 2.2.0 | MIT | Includes portions copyright NVIDIA Corporation, MIT |
| psutil | 7.2.2 | BSD-3-Clause | |
| pydantic | 2.14.4 | MIT | |
| pydantic-core | 2.50.5 | MIT | |
| pydantic-settings | 2.16.4 | MIT | |
| python-dotenv | 1.2.4 | BSD-3-Clause | |
| pyyaml | 6.0.4 | MIT | Experiment templates and the compiler vocabulary; read with `yaml.safe_load` only |
| sqlalchemy | 2.1.10 | MIT | |
| starlette | 1.10.0 | BSD-3-Clause | |
| typing-extensions | 4.16.0 | PSF-2.0 | |
| typing-inspection | 0.4.5 | MIT | |
| uvicorn | 0.56.0 | BSD-3-Clause | |
| zstandard | 0.26.0 | BSD-3-Clause | Includes the Zstandard C library, BSD-3-Clause |

Every package ships its licence file inside its installed `*.dist-info` folder, which the image keeps.

## 3. Frontend bundle

Added for the public static site (Milestone 1.5): chess.js 1.4.0 (BSD-2-Clause, no dependencies). It is bundled into the frontend and does the chess on the public site: legal moves, SAN, FEN checks, checkmate, stalemate and insufficient material, and PGN reading and writing. BSD-2-Clause asks that binary distributions reproduce the copyright notice, conditions and disclaimer: the full text is in [THIRD_PARTY_NOTICES.md](../../THIRD_PARTY_NOTICES.md) and the built site serves it at `/licences/chess.js-LICENSE.txt`, linked from the About page. The licence is compatible with the project's All Rights Reserved licensing.

Added alongside Milestone 5: qrcode-generator 2.0.4 (MIT, no dependencies), in its own chunk that loads only when the About page's Support dialog opens, where it draws the QR code of the support address. Its notice is in [THIRD_PARTY_NOTICES.md](../../THIRD_PARTY_NOTICES.md), served at `/licences/qrcode-generator-LICENSE.txt` and linked from the About page. MIT is compatible with the project's All Rights Reserved licensing. The practice editor's palette reuses react-chessboard's piece artwork (MIT), already listed.

Not part of the bundle: the Stockfish WebAssembly engine used by the game review (Milestone 2) is served as separate, unmodified files under `/engine/`; see section 5.

Also unchanged: React, React DOM and scheduler (MIT), react-chessboard (MIT, including its piece artwork), @dnd-kit packages (MIT), tslib (0BSD), IBM Plex Sans and Mono and Source Serif 4 through @fontsource (SIL Open Font License 1.1). Versions are listed in [THIRD_PARTY_NOTICES.md](../../THIRD_PARTY_NOTICES.md). MIT and BSD notices are satisfied by that file; the OFL permits bundling the fonts with software, unmodified and not sold on their own.

## 4. Server image and services

| Component | Version | Licence | How it is used |
|---|---|---|---|
| Python (official `python:3.14-slim-trixie` image) | 3.14 | PSF-2.0 | Runtime |
| Debian 13 base packages | trixie | Various free licences (texts in `/usr/share/doc/*/copyright`) | Operating system of the image |
| Stockfish (Debian package) | 17-1 | GPL-3.0 | Separate program, started as a subprocess over UCI; see section 5 |
| Litestream (`litestream/litestream`) | pinned in `deploy/.env` | Apache-2.0 | Separate container from its publisher; not part of the Chess MythLab image |
| cloudflared (`cloudflare/cloudflared`) | pinned in `deploy/.env` | Apache-2.0 | Separate container from its publisher; not part of the Chess MythLab image |
| rclone (`rclone/rclone`) | 1.76.1, pinned in `deploy/.env` | MIT | Separate container for the nightly backup; not part of the Chess MythLab image. CI installs the same version, checksum-verified, for the backup drill |

## 5. GPL components and distribution

**python-chess** is imported as a library, so Chess MythLab and python-chess form a combined program. **Stockfish** is a separate program that communicates through standard input and output.

| Situation | Is it distribution ("conveying") under GPL-3.0? | Obligation |
|---|---|---|
| The public Git repository | No: it contains only Chess MythLab's own source; python-chess is installed from PyPI by whoever installs the project, Stockfish separately | None beyond attribution, which THIRD_PARTY_NOTICES.md provides |
| Running a server-backed public site | No: GPL-3.0 does not treat use over a network as conveying, and neither component is AGPL | None |
| Serving the Stockfish WebAssembly engine from the public static site (Milestone 2) | Yes: every visitor's browser receives a copy of the engine's object code | GPL-3.0 sections 4 and 6(d); see "Stockfish in the browser" below |
| Building the image and storing it in a private registry for the owner's own server | No: making copies for one's own use, or having a service provider hold them exclusively for oneself, is not conveying to others | Keep the image private |
| Publishing the image, or giving it to anyone else | Yes | The combined work with python-chess would have to be offered under GPL-3.0 terms, with corresponding source; this conflicts with "All rights reserved". Stockfish would need its licence text and a source offer |

Therefore (owner decision 12): the image is kept in a private GitHub Container Registry package and is never published. The Dockerfile states this at the top, and the image keeps the notices: package licence files in `site-packages`, Debian's `/usr/share/doc/stockfish/copyright` and `/usr/share/doc/chess-mythlab/` with LICENSE.md and THIRD_PARTY_NOTICES.md. The About page of the public site names Stockfish and its licence.

### Browser rules on the public site (Milestone 1.5)

The public static site sends JavaScript to every visitor, which is distribution. Its board rules therefore contain no python-chess code, copied or translated, and are built only on chess.js (BSD-2-Clause) and Chess MythLab's own code.

The first version of these files did not meet that standard. It reproduced python-chess's behaviour with python-chess's source as the reference: the PGN reader followed the structure of `chess.pgn.read_game` and `Board.parse_san`, three regular expressions (PGN tags, movetext tokens, SAN) and the castling-field pattern were copied, the FEN parser translated `Board.set_fen` with its error messages, and the position checks, en passant, material, insufficient-material and draw-claim logic translated python-chess functions. The owner chose not to distribute that code. It was removed before the static site was deployed:

| File | Now |
|---|---|
| `frontend/src/board/pgn.ts` | Rewritten on chess.js `loadPgn`, `getHeaders`, `history` and `pgn`. Chess MythLab's own code only picks the first game of a file, notes whether variations were left out, and replays the main line. No python-chess regular expressions, parser logic or messages. |
| `frontend/src/board/rules.ts` | FEN syntax, kings, pawns on the back ranks and the en passant rank are checked by chess.js `validateFen`. The remaining checks (castling rights need the king and rook on their starting squares, an en passant square needs the pawn that skipped it, the side not to move must not be in check, at most two pieces give check, extra pieces must be explainable by promotions) are short checks written from the rules of chess, using chess.js to find pieces, attackers and check. Endings use chess.js `isCheckmate`, `isStalemate` and `isInsufficientMaterial`, plus the 75-move and fivefold rules of the FIDE Laws of Chess (articles 9.6.1 and 9.6.2); claims follow articles 9.2 and 9.3 in their simplest form. Problem codes and messages are the backend API's own (Chess MythLab code, `backend/mythlab/chess/positions.py`). |
| `frontend/src/board/rules.test.ts`, `backend/tests/board_parity.py`, `frontend/src/board/parity.fixture.json` | The fixture now records only black-box output from the backend (legal moves, SAN, the FEN after each move, check, clocks and position IDs) and holds no python-chess messages. FEN problems, endings, claims, PGN import and export are tested against the rules of chess. |

Exact agreement with python-chess on edge cases was given up on purpose. The browser can differ in error wording, rejects Shredder-style castling letters and a full-move number of 0, offers a threefold or fifty-move claim only once the condition is reached (not on the move before), and refuses a PGN file with an illegal move instead of keeping the moves before it. Legal moves, SAN, FEN and position IDs still match the backend in the tests.

The backend, which imports python-chess, is not affected by this change and is not distributed (see the table above).

### Stockfish in the browser (Milestone 2)

The game review runs Stockfish in the visitor's browser. Unlike the server, this distributes the engine, so its GPL-3.0 obligations apply in full.

**What is distributed.** Two files from the npm package `stockfish` 19.0.2 (Stockfish.js by Nathan Rugg, (c) 2026 Chess.com, LLC, based on Stockfish by T. Romstad, M. Costalba, J. Kiiski, G. Linscott and other contributors): `stockfish-19-lite-single.js` (28,360 bytes) and `stockfish-19-lite-single.wasm` (1,845,971 bytes), which has the neural network `nn-61e7af4bb97d.nnue` by Chris Bao built in. The lite single-threaded build was chosen because it runs on any static host without cross-origin isolation headers, suits phones, and stays far below Cloudflare Pages' 25 MiB file limit; the full build is about 99 MB.

**How it is kept separate.** The engine is not part of the Chess MythLab bundle and is not modified. It is loaded from its own files into its own Web Worker, with its own memory, and the site exchanges only UCI text commands and replies with it, the browser equivalent of starting a program and talking to it through a pipe. The FSF's GPL FAQ treats pipes and similar communication as the normal mark of separate programs, unless the exchange is so intimate that the two form one program. On that basis the website and the engine are an aggregate of separate programs and the website keeps its All Rights Reserved licence. This is a judgement on how the licence is usually read, not a legal opinion, and courts decide the boundary in the end.

**How the obligations are met.**

| Obligation (GPL-3.0) | How |
|---|---|
| Section 4: keep the notices and give recipients the licence | `COPYING.txt` (the licence, copied from the package) and `NOTICE.txt` sit next to the engine under `/engine/`; the About page names the engine and links both |
| Section 6(d): equivalent access to the Corresponding Source, with clear directions next to the object code | `NOTICE.txt` names the repository `https://github.com/nmrugg/stockfish.js`, tag `v19.0.2`, commit `6ab3d63f7fe06d609b113f1caff2eac039542843`, the network file and where the build downloads it, and the build instructions |
| Section 6(d): the distributor remains responsible for keeping the source available while the engine is offered | The owner keeps a [source mirror](https://github.com/Sumit6258/chess-mythlab-stockfish-source/tree/chess-mythlab-v19.0.2-source), listed in `NOTICE.txt` next to the upstream repository (details below) |
| No added restrictions, unmodified copies | The build copies the files byte for byte and stops if any SHA-256 differs from `frontend/engine/engine.json` |
| The repository itself | It contains no engine files: the package is a pinned dependency installed by npm, and `frontend/public/engine/` is generated and ignored by Git |

**The source mirror (in place since 22 December 2026).** The repository [`Sumit6258/chess-mythlab-stockfish-source`](https://github.com/Sumit6258/chess-mythlab-stockfish-source/tree/chess-mythlab-v19.0.2-source), tag `chess-mythlab-v19.0.2-source`, holds the corresponding source for the distributed engine:

- The complete Stockfish.js source tree at tag `v19.0.2`, commit `6ab3d63f7fe06d609b113f1caff2eac039542843`, including the licence and the build script. Compared file by file with upstream, it is identical apart from the added `CORRESPONDING-SOURCE.md` and `source-assets/`.
- The neural network, `source-assets/nn-61e7af4bb97d.nnue`. Its SHA-256 is `61e7af4bb97d51eeeb25d322916f86513b5cd3a827ce189c98c6e31946f99e5b`. Stockfish names networks after the first 12 hexadecimal digits of their SHA-256, so this confirms the file.
- `CORRESPONDING-SOURCE.md`, which identifies the engine build and gives the build steps.

`frontend/engine/engine.json` records the mirror and the mirrored network file, and every build writes both into `/engine/NOTICE.txt`. The engine has not been rebuilt from the mirror as part of this check.

**What the owner keeps doing.**

1. Keep the mirror and its tag public for as long as the site serves this engine.
2. For a new engine version, add a new tagged snapshot with that version's source and network, then update `engine.json`.

Upstream links alone also satisfy the wording of section 6(d), but the obligation to keep the source available stays with the site owner, and an upstream repository can disappear. Stockfish's authors have enforced the GPL before (the settlement with ChessBase in 2022), so the mirror is worth keeping in order.

## 6. Data

| Source | Licence | Use | Obligation |
|---|---|---|---|
| Lichess open database | CC0-1.0 | The first curated dataset (Stage C) | None; the source, URL, licence, period, retrieval date and processing are recorded with the dataset as good practice |
| Lichess puzzle database | CC0-1.0 | Puzzle collections and the public puzzle packs (Milestone 6) | None. The collection records the source URL, file hash, size and download time; the packs and the Puzzles page credit the database. No Lichess code or text is used: theme names are Chess MythLab's own labels, not copied from the Lichess theme descriptions |
| Lichess game export (`lichess.org/game/export/<id>`) | Public API; no redistribution | Opening one game from its link on the analysis board, in the visitor's browser (Milestone 7) | One request per game opened, only when asked, without cookies; the game is not stored by or sent to Chess MythLab |
| Syzygy tablebases | Freely downloadable | Optional; not used on the public server | None |
| Chess.com Published-Data API | No licence for redistribution stated (see below) | Local-lab imports of one player's games; the analysis board's game loader in the browser | Imported games are studied locally and never published; requests follow the API's documented etiquette |

### Chess.com Published-Data API (Milestone 3)

The [PubAPI documentation](https://www.chess.com/announcements/view/published-data-api) describes a read-only REST API that re-packages public data from the Chess.com website. It needs no key, but Chess.com asks for the following, and Chess MythLab follows each point:

| Chess.com's guidance | What Chess MythLab does |
|---|---|
| Serial access is not rate limited; parallel requests may be refused with 429 | One request at a time, with at least one second between requests in the local import; the browser loader makes at most three requests, in sequence, per search |
| 429 means slow down; 404 and 410 mean the data is not there | 429 and server errors are retried at most three times with a growing wait (Retry-After honoured, capped at 60 seconds), then reported; 404 and 410 are reported at once |
| Responses carry ETag and Last-Modified | The local import caches each answer under `cache/chesscom/` in the data directory and revalidates it, so unchanged months cost a 304 |
| A recognisable User-Agent with contact details | `ChessMythLab/<version> (local research lab; +<contact>)`, with the contact from `CHESSMYTHLAB_CHESSCOM_CONTACT`; the lab reminds the owner when it is not set. Browsers do not let pages set a User-Agent, so the public loader sends none of its own |
| JSONP (`?callback=`) is available | Not used: it would run a third-party script on the site |

**Data rights.** The documentation grants no licence to copy or redistribute the game data, and Chess.com reserves its intellectual property (board and piece designs, sounds, and its move-classification symbols). Chess MythLab therefore treats imported games as material for local study only:

- the provenance of every dataset built from an import has a licence beginning with `not-cleared`, which the dataset service applies whatever is entered by hand;
- `mythlab publish` refuses such datasets, datasets derived from them and experiments that use them;
- the public site never stores or republishes Chess.com data: its loader fetches a player's games in the visitor's browser, on request. A game the visitor reviews is remembered in that browser's own storage (its moves, the player names and the review counts) and can be exported by the visitor; nothing reaches Chess MythLab.

Chess MythLab uses no Chess.com artwork, sounds or classification symbols; its review marks (?!, ?, ??) are the standard annotation symbols of chess notation.

**Owner check before relying on it.** These rules come from the public documentation as read in December 2026. Chess.com's terms of service govern use of its data; questions about other uses go to Chess.com (legal@chess.com).

## 7. Approved but not yet used

| Package | Licence | Planned use |
|---|---|---|
| @playwright/test | Apache-2.0 | End-to-end browser tests, Phase 8 (development only, not bundled) |
| Authlib | BSD-3-Clause | Not needed (section 1); available if the owner prefers it to the standard-library implementation |

Each will be pinned and checked the same way when it is added.

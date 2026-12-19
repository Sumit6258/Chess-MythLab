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
| Running the public site | No: GPL-3.0 does not treat use over a network as conveying, and neither component is AGPL | None |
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

## 6. Data

| Source | Licence | Use | Obligation |
|---|---|---|---|
| Lichess open database | CC0-1.0 | The first curated dataset (Stage C) | None; the source, URL, licence, period, retrieval date and processing are recorded with the dataset as good practice |
| Syzygy tablebases | Freely downloadable | Optional; not used on the public server | None |

## 7. Approved but not yet used

| Package | Licence | Planned use |
|---|---|---|
| @playwright/test | Apache-2.0 | End-to-end browser tests, Phase 8 (development only, not bundled) |
| Authlib | BSD-3-Clause | Not needed (section 1); available if the owner prefers it to the standard-library implementation |

Each will be pinned and checked the same way when it is added.

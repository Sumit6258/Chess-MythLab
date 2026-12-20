# Third-Party Notices

Chess MythLab is copyright © 2026 Sumit Suman. It uses the third-party components listed below. None of them is stored in this repository; they are installed from PyPI and npm, and the frontend build bundles the runtime frontend packages and fonts into `frontend/dist`. Versions are those pinned for the public deployment (release 0.3.1 candidate) in `backend/requirements/server.lock.txt`; licence identifiers were taken from each package's published metadata. The audit behind this list, including GPL distribution obligations, is in [docs/legal/THIRD_PARTY_AUDIT.md](docs/legal/THIRD_PARTY_AUDIT.md).

## Backend runtime (Python)

| Package | Version | Licence |
|---|---|---|
| chess (python-chess) | 2.0.0 | GPL-3.0-or-later |
| FastAPI | 0.168.0 | MIT |
| Starlette | 1.10.0 | BSD-3-Clause |
| Uvicorn | 0.56.0 | BSD-3-Clause |
| Pydantic | 2.14.4 | MIT |
| pydantic-core | 2.50.5 | MIT |
| pydantic-settings | 2.16.4 | MIT |
| SQLAlchemy | 2.1.10 | MIT |
| Alembic | 1.20.1 | MIT |
| Mako | 1.4.3 | MIT |
| Polars, polars-runtime-32 | 2.2.0 | MIT, copyright (c) 2025 Ritchie Vink; some portions copyright (c) 2024 NVIDIA Corporation and affiliates |
| zstandard (python-zstandard) | 0.26.0 | BSD-3-Clause; includes the Zstandard C library, BSD-3-Clause |
| psutil | 7.2.2 | BSD-3-Clause |
| python-dotenv | 1.2.4 | BSD-3-Clause |
| PyYAML | 6.0.4 | MIT |
| click | 8.5.1 | BSD-3-Clause |
| AnyIO | 4.16.0 | MIT |
| h11 | 0.16.0 | MIT |
| idna | 3.22 | BSD-3-Clause |
| opentelemetry-api | 1.46.1 | Apache-2.0 (dependency of FastAPI; no exporter installed) |
| MarkupSafe | 3.0.4 | BSD-3-Clause |
| annotated-types | 0.8.0 | MIT |
| annotated-doc | 0.0.7 | MIT |
| typing-extensions | 4.16.0 | PSF-2.0 |
| typing-inspection | 0.4.5 | MIT |

Development tools (pytest, Hypothesis, httpx2, Ruff, mypy, types-psutil, types-pyyaml) are used only for testing and are not part of the application.

## Frontend (bundled into the production build)

| Package | Version | Licence |
|---|---|---|
| React | 19.3.1 | MIT |
| React DOM | 19.3.1 | MIT |
| scheduler | 0.28.0 | MIT |
| react-chessboard | 5.12.4 | MIT, copyright (c) 2022 Ryan Gregory |
| chess.js | 1.4.0 | BSD-2-Clause, copyright (c) 2025 Jeff Hlywa |
| qrcode-generator | 2.0.4 | MIT, copyright (c) 2009 Kazuhiko Arase |
| @dnd-kit/core, accessibility, utilities, modifiers | 6.3.1, 3.1.1, 3.2.2, 9.0.0 | MIT |
| tslib | 2.9.1 | 0BSD |
| @fontsource/ibm-plex-sans, @fontsource/ibm-plex-mono (IBM Plex, copyright IBM Corp.) | 5.3.1, 5.3.2 | SIL Open Font License 1.1 |
| @fontsource/source-serif-4 (Source Serif 4, copyright Adobe) | 5.3.2 | SIL Open Font License 1.1 |

qrcode-generator draws the QR code in the About page's Support dialog and is loaded only when the dialog opens. Its MIT notice is served at `/licences/qrcode-generator-LICENSE.txt`. The word "QR Code" is a registered trademark of DENSO WAVE INCORPORATED.

The chess piece artwork shown on the board, in the promotion picker and in the practice editor's palette is the default piece set distributed inside the react-chessboard package under its MIT licence.

chess.js generates legal moves and move notation, checks FEN, and reads and writes PGN for the analysis board on the public static site (the local research lab uses python-chess on the server). Its licence requires this notice in binary distributions; the built site also serves it at `/licences/chess.js-LICENSE.txt`:

```text
Copyright (c) 2025, Jeff Hlywa (jhlywa@gmail.com)
All rights reserved.

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are met:

1. Redistributions of source code must retain the above copyright notice,
   this list of conditions and the following disclaimer.
2. Redistributions in binary form must reproduce the above copyright notice,
   this list of conditions and the following disclaimer in the documentation
   and/or other materials provided with the distribution.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE
ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT OWNER OR CONTRIBUTORS BE
LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR
CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF
SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS
INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN
CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE)
ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE
POSSIBILITY OF SUCH DAMAGE.
```

Build and test tools (Vite, @vitejs/plugin-react, TypeScript, Vitest, jsdom, Testing Library) are not bundled.

## Optional external programs and data

| Component | Licence | Relationship |
|---|---|---|
| Stockfish.js 19.0.2 (npm `stockfish`), lite single-threaded WebAssembly build, network nn-61e7af4bb97d by Chris Bao | GPL-3.0 | Separate program for the game review, served unmodified from `/engine/` on the public site and run in its own Web Worker over UCI. (c) 2026 Chess.com, LLC, by Nathan Rugg, based on Stockfish by T. Romstad, M. Costalba, J. Kiiski, G. Linscott and other contributors. Licence and source location: `/engine/COPYING.txt` and `/engine/NOTICE.txt`; source at https://github.com/nmrugg/stockfish.js, tag v19.0.2 |
| Stockfish | GPL-3.0 | Optional separate program run over UCI. Locally it is installed by the user. On the public server it is installed in the server's private container image (Debian package 17-1) by the administrator; the image is not distributed |
| Lichess open database | CC0 | Source of the curated public dataset; not included in the repository |
| Lichess puzzle database (`lichess_db_puzzle.csv.zst`, database.lichess.org) | CC0 | A selected subset of puzzles (IDs, positions, solutions, ratings, themes and game links) is published as the public site's puzzle packs, credited on the Puzzles page. The theme names shown are Chess MythLab's own wording |
| Syzygy tablebases | Freely downloadable | Optional, user-installed; not included |

## Public server components

The public server image (`deploy/docker/Dockerfile`) is built on the official `python:3.14-slim-trixie` image (Python under PSF-2.0, Debian packages under their own free licences, recorded in `/usr/share/doc/*/copyright` inside the image). Database replication (Litestream, Apache-2.0), the Cloudflare Tunnel client (cloudflared, Apache-2.0) and the backup transfer tool (rclone, MIT) run as separate containers published by their authors and are not part of the Chess MythLab image.

The full licence texts are distributed with each package in its installed location (`site-packages` for Python, `node_modules` for npm).

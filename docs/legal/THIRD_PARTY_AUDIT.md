# Third-Party Licence Audit

Copyright © 2026 Sumit Suman. All rights reserved.

Audit of every third-party component used by Chess MythLab, made for the public deployment (release 0.3.1 candidate, 12 December 2026). It records versions, licences and the obligations that follow from how each component is used. It does not change the licensing of Chess MythLab's own work, which remains "All rights reserved" ([LICENSE.md](../../LICENSE.md)). This audit is not legal advice.

## 1. Method

- Python runtime packages: the exact set and versions in `backend/requirements/server.lock.txt`, resolved from `backend/pyproject.toml` and locked with SHA-256 hashes. Licences were read from each installed package's metadata (`License-Expression`, licence classifiers and bundled licence files).
- Frontend packages: the production bundle's dependencies from `frontend/package-lock.json`, unchanged since release 0.2.0.
- Server image: the base image, Debian packages and programs installed by `deploy/docker/Dockerfile`, and the separate images in `deploy/docker-compose.yml`.
- Dependency changes in this release: none added to the application. `opentelemetry-api` was already installed as a dependency of FastAPI and is now listed. Authlib, approved for sign-in, was not needed: the two GitHub calls use the Python standard library, which avoids four further packages (Authlib, cryptography, cffi, joserfc). PyYAML and Playwright, approved for Phase 4, are not added yet.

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
| sqlalchemy | 2.1.10 | MIT | |
| starlette | 1.10.0 | BSD-3-Clause | |
| typing-extensions | 4.16.0 | PSF-2.0 | |
| typing-inspection | 0.4.5 | MIT | |
| uvicorn | 0.56.0 | BSD-3-Clause | |
| zstandard | 0.26.0 | BSD-3-Clause | Includes the Zstandard C library, BSD-3-Clause |

Every package ships its licence file inside its installed `*.dist-info` folder, which the image keeps.

## 3. Frontend bundle

Unchanged: React, React DOM and scheduler (MIT), react-chessboard (MIT, including its piece artwork), @dnd-kit packages (MIT), tslib (0BSD), IBM Plex Sans and Mono and Source Serif 4 through @fontsource (SIL Open Font License 1.1). Versions are listed in [THIRD_PARTY_NOTICES.md](../../THIRD_PARTY_NOTICES.md). MIT and BSD notices are satisfied by that file; the OFL permits bundling the fonts with software, unmodified and not sold on their own.

## 4. Server image and services

| Component | Version | Licence | How it is used |
|---|---|---|---|
| Python (official `python:3.14-slim-trixie` image) | 3.14 | PSF-2.0 | Runtime |
| Debian 13 base packages | trixie | Various free licences (texts in `/usr/share/doc/*/copyright`) | Operating system of the image |
| Stockfish (Debian package) | 17-1 | GPL-3.0 | Separate program, started as a subprocess over UCI; see section 5 |
| Litestream (`litestream/litestream`) | pinned in `deploy/.env` | Apache-2.0 | Separate container from its publisher; not part of the Chess MythLab image |
| cloudflared (`cloudflare/cloudflared`) | pinned in `deploy/.env` | Apache-2.0 | Separate container from its publisher; not part of the Chess MythLab image |

## 5. GPL components and distribution

**python-chess** is imported as a library, so Chess MythLab and python-chess form a combined program. **Stockfish** is a separate program that communicates through standard input and output.

| Situation | Is it distribution ("conveying") under GPL-3.0? | Obligation |
|---|---|---|
| The public Git repository | No: it contains only Chess MythLab's own source; python-chess is installed from PyPI by whoever installs the project, Stockfish separately | None beyond attribution, which THIRD_PARTY_NOTICES.md provides |
| Running the public site | No: GPL-3.0 does not treat use over a network as conveying, and neither component is AGPL | None |
| Building the image and storing it in a private registry for the owner's own server | No: making copies for one's own use, or having a service provider hold them exclusively for oneself, is not conveying to others | Keep the image private |
| Publishing the image, or giving it to anyone else | Yes | The combined work with python-chess would have to be offered under GPL-3.0 terms, with corresponding source; this conflicts with "All rights reserved". Stockfish would need its licence text and a source offer |

Therefore (owner decision 12): the image is kept in a private GitHub Container Registry package and is never published. The Dockerfile states this at the top, and the image keeps the notices: package licence files in `site-packages`, Debian's `/usr/share/doc/stockfish/copyright` and `/usr/share/doc/chess-mythlab/` with LICENSE.md and THIRD_PARTY_NOTICES.md. The About page of the public site names Stockfish and its licence.

## 6. Data

| Source | Licence | Use | Obligation |
|---|---|---|---|
| Lichess open database | CC0-1.0 | The first curated dataset (Stage C) | None; the source, URL, licence, period, retrieval date and processing are recorded with the dataset as good practice |
| Syzygy tablebases | Freely downloadable | Optional; not used on the public server | None |

## 7. Approved but not yet used

| Package | Licence | Planned use |
|---|---|---|
| PyYAML | MIT | Phase 4 experiment templates |
| @playwright/test | Apache-2.0 | Phase 4 browser tests (development only, not bundled) |
| Authlib | BSD-3-Clause | Not needed (section 1); available if the owner prefers it to the standard-library implementation |

Each will be pinned and checked the same way when it is added.

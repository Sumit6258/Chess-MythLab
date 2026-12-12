# Third-Party Notices

Chess MythLab is copyright © 2026 Sumit Suman. It uses the third-party components listed below. None of them is stored in this repository; they are installed from PyPI and npm, and the frontend build bundles the runtime frontend packages and fonts into `frontend/dist`. Versions are those verified for release 0.2.0; licence identifiers were taken from each package's published metadata.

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
| click | 8.5.1 | BSD-3-Clause |
| AnyIO | 4.16.0 | MIT |
| h11 | 0.16.0 | MIT |
| idna | 3.22 | BSD-3-Clause |
| MarkupSafe | 3.0.4 | BSD-3-Clause |
| annotated-types | 0.8.0 | MIT |
| annotated-doc | 0.0.7 | MIT |
| typing-extensions | 4.16.0 | PSF-2.0 |
| typing-inspection | 0.4.5 | MIT |

Development tools (pytest, Hypothesis, httpx2, Ruff, mypy, types-psutil) are used only for testing and are not part of the application.

## Frontend (bundled into the production build)

| Package | Version | Licence |
|---|---|---|
| React | 19.3.1 | MIT |
| React DOM | 19.3.1 | MIT |
| scheduler | 0.28.0 | MIT |
| react-chessboard | 5.12.4 | MIT, copyright (c) 2022 Ryan Gregory |
| @dnd-kit/core, accessibility, utilities, modifiers | 6.3.1, 3.1.1, 3.2.2, 9.0.0 | MIT |
| tslib | 2.9.1 | 0BSD |
| @fontsource/ibm-plex-sans, @fontsource/ibm-plex-mono (IBM Plex, copyright IBM Corp.) | 5.3.1, 5.3.2 | SIL Open Font License 1.1 |
| @fontsource/source-serif-4 (Source Serif 4, copyright Adobe) | 5.3.2 | SIL Open Font License 1.1 |

The chess piece artwork shown on the board and in the promotion picker is the default piece set distributed inside the react-chessboard package under its MIT licence.

Build and test tools (Vite, @vitejs/plugin-react, TypeScript, Vitest, jsdom, Testing Library) are not bundled.

## Optional external programs and data

| Component | Licence | Relationship |
|---|---|---|
| Stockfish | GPL-3.0 | Optional separate program installed by the user and run over UCI; not bundled |
| Lichess open database | CC0 | Optional data source in later releases; not included |
| Syzygy tablebases | Freely downloadable | Optional, user-installed; not included |

The full licence texts are distributed with each package in its installed location (`site-packages` for Python, `node_modules` for npm).

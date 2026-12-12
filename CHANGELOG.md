# Changelog

All notable changes to Chess MythLab are documented in this file. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses [semantic versioning](https://semver.org/).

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

[0.1.0]: https://github.com/Sumit6258/chess-mythlab/releases/tag/v0.1.0

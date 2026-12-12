# Contributing to Chess MythLab

Chess MythLab is an independent project designed, written and maintained by Sumit Suman. Feedback that improves its correctness and research quality is welcome.

## What is welcome

- **Bug reports**: incorrect chess rules, wrong features, crashes, storage problems, documentation errors. Use the bug report template.
- **Methodology feedback**: flaws in the experiment design, statistics or definitions in [docs/research](docs/research). Use the feature request template and cite sources where possible.
- **Suggestions**: well-scoped ideas that fit the [roadmap](docs/ROADMAP.md).

## Pull requests

The project is not accepting external code contributions at this time. The repository has no open-source licence (see [docs/legal/LICENSING.md](docs/legal/LICENSING.md)), which leaves no clear terms under which contributed code could be accepted. Pull requests from outside the project will be closed with thanks; the underlying idea can be filed as an issue instead.

This policy will be revisited if the licensing changes, and any change will be recorded here and in [GOVERNANCE.md](GOVERNANCE.md).

## Writing a useful bug report

Include:

1. Chess MythLab version (`mythlab version`) and how it was installed
2. Operating system, Python version and Node.js version (`mythlab diagnose --no-sizes` output covers most of this; remove any paths considered private)
3. Exact steps, the FEN or PGN involved, and what happened versus what was expected
4. Error output or the API's JSON error body

For chess-rule bugs, a FEN plus the move in UCI notation (for example `e1g1`) is the fastest route to a fix.

## Standards the project holds itself to

These apply to every change made in the repository and are listed so that reports can be judged against them:

- Every feature is tested; rules and storage behaviour have dedicated tests.
- Ruff, mypy (strict), TypeScript (strict), pytest and Vitest pass before a change is merged.
- Documentation describes only implemented behaviour; planned work is marked as planned.
- No fabricated results, metrics or benchmarks.
- Generated data, databases, model checkpoints and engine binaries are never committed.

See [docs/setup/DEVELOPMENT.md](docs/setup/DEVELOPMENT.md) for the commands.

## Conduct

All participation is covered by the [Code of Conduct](CODE_OF_CONDUCT.md).

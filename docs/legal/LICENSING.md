# Licensing

## Chess MythLab

Copyright © 2026 Sumit Suman. All rights reserved.

The source code and documentation in this repository are published for reading and evaluation. No licence is granted to copy, modify, distribute or use them beyond what the law and the GitHub Terms of Service permit for publicly visible repositories (viewing and forking on GitHub). Requests for other uses can be sent to the maintainer through the contact details on the maintainer's GitHub profile: <https://github.com/Sumit6258>.

This notice is not legal advice.

## Third-party components

Chess MythLab depends on third-party software that is installed separately through the Python and npm package managers and is governed by its own licences. Full notices are in [THIRD_PARTY_NOTICES.md](../../THIRD_PARTY_NOTICES.md).

### GNU GPL components

| Component | Licence | How Chess MythLab uses it |
|---|---|---|
| python-chess (`chess` on PyPI) | GPL-3.0-or-later | Imported as a library by the backend; installed by the user from PyPI, not distributed in this repository |
| Stockfish (optional) | GPL-3.0 | A separate program, installed by the user and run as a subprocess over the UCI protocol; never bundled |

Consequences for this project:

- The repository contains only Chess MythLab's own source code. It does not include or redistribute python-chess or Stockfish.
- Any future binary or container distribution that bundles python-chess would have to comply with the GPL for the combined work. No such distribution exists.
- Communication with Stockfish happens through standard input and output with a separate process.
- Running the application as a network service is not distribution under GPL-3.0; neither component uses the AGPL.

### Data

| Source | Licence | State |
|---|---|---|
| Lichess open database (games, evaluations, puzzles) | CC0 | Not included; optional downloads in later phases |
| Syzygy endgame tablebases | Freely downloadable | Not included; optional, user-installed |

No datasets or model checkpoints are distributed with this repository. See [DATA_AND_MODELS.md](../research/DATA_AND_MODELS.md).

---

Copyright © 2026 Sumit Suman. All rights reserved.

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
| python-chess (`chess` on PyPI) | GPL-3.0-or-later | Imported as a library by the backend; installed from PyPI, not distributed in this repository |
| Stockfish (optional) | GPL-3.0 | A separate program run as a subprocess over the UCI protocol; installed by the user locally, and by the administrator in the public server's private image |

Consequences for this project:

- The repository contains only Chess MythLab's own source code. It does not include or redistribute python-chess or Stockfish.
- The public server runs from a container image that contains python-chess and Stockfish. It is built for the owner's own server and kept in a private registry; it is not distributed to anyone. Publishing it would require compliance with the GPL for the combined work, so it stays private.
- Communication with Stockfish happens through standard input and output with a separate process.
- Running the application as a network service is not distribution under GPL-3.0; neither component uses the AGPL.

The full audit of third-party components, with versions and obligations, is in [THIRD_PARTY_AUDIT.md](THIRD_PARTY_AUDIT.md).

### Data

| Source | Licence | State |
|---|---|---|
| Lichess open database (games, evaluations, puzzles) | CC0 | The source files are not included in the repository. A selected subset of the puzzle database (about 3,000 puzzles with their Lichess IDs, ratings, themes and game links) is published on the public site, credited on the Puzzles page; CC0 asks for nothing, the credit is good practice |
| Syzygy endgame tablebases | Freely downloadable | Not included; optional, user-installed |

No datasets or model checkpoints are distributed with this repository. See [DATA_AND_MODELS.md](../research/DATA_AND_MODELS.md).

---

Copyright © 2026 Sumit Suman. All rights reserved.

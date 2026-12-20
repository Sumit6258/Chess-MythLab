# Datasets and Models

Status: Version 0.3.0 ships no datasets, no engine evaluations and no trained models. Datasets are generated locally by the Position Foundry and stay on the external drive. This document records what exists, what is planned, and the rules every future dataset and model must follow.

## 1. Current state

| Artefact | In the repository | Notes |
|---|---|---|
| Position datasets | None | Generated locally by the Position Foundry (implemented in 0.2.0) from PGN files the user provides, random play, FEN lists or transforms |
| Engine evaluations | None | Produced locally by a user-installed engine. Experiment runs store one trial per unit and arm in the local SQLite database (Milestone 4); none are committed |
| MythNet checkpoints | None | Trained locally (planned, Phase 7) |
| Test fixtures | `backend/tests/fixtures/pgn/sample_games.pgn` | Four short games written for the test suite, with fictional player names |

No experiment results exist yet, and none are claimed anywhere in this repository.

## 2. Where data lives

Bulk data is stored under `CHESSMYTHLAB_DATA_DIR` on an external drive, never in the Git repository. The folder layout, marker file and write-safety rules are described in [ARCHITECTURE.md](../architecture/ARCHITECTURE.md#41-mythlabstorage-the-data-dir-contract). `.gitignore` excludes datasets, Parquet files, compressed imports, PGN files outside the test fixtures, databases, checkpoints, engine binaries and tablebases.

## 3. Planned data sources

| Source | Licence | Intended use | Provenance recorded |
|---|---|---|---|
| Local PGN collections | Owned by their authors | Game-derived positions for local experiments | File SHA-256, game ID, ply |
| Chess.com Published-Data API, one player's monthly archives (implemented in Milestone 3) | No redistribution licence stated | Game-derived positions for local experiments only; never published | Player, months, filters, retrieval date and file SHA-256; licence recorded as `not-cleared` |
| Lichess open database, standard games | CC0 | Game-derived positions, human-outcome studies | Source file name, game ID, ply |
| Lichess evaluation file | CC0 | Training labels for MythNet only | Label source flagged as `lichess_eval_db` (mixed engine versions and depths) |
| Syzygy tablebases (3 to 5 pieces) | Freely downloadable | Exact results for small endgames | Table set and probe result |
| Positions constructed by controlled transforms | Generated | Counterfactual experiment arms | Parent position, transform, `origin = constructed` |
| Random-play positions | Generated | Baselines and tests only | Generator and seed, `origin = random_legal` |

Downloads will only ever run on an explicit command that shows the URL first. Nothing is downloaded automatically. Chess.com imports likewise run only when the owner starts one, for a named player and a chosen range of months.

## 4. Dataset requirements

Every dataset has a manifest (`manifest.json`, implemented in 0.2.0) containing:

- dataset ID, name, creation time and code version;
- generator name and version, all parameters and the random seed;
- input files with SHA-256 hashes;
- row counts and SHA-256 for every Parquet part;
- feature definition, quality rule, quiet test and schema versions;
- counts of units processed, rows written and duplicates skipped;
- the ownership block from `mythlab.provenance`.

Position identity is deterministic (`pos_` plus 16 hex characters of SHA-256 of the normalised position key), so identical positions match across datasets. Leakage control for training splits is specified in [DATA_MODEL.md](../architecture/DATA_MODEL.md#6-leakage-control-for-mythnet).

Positions made by a transform are labelled `constructed` and keep their parent's game group, so a position and its colour-swapped twin always fall in the same split. Positions from random play are labelled `random_legal` and carry a quality penalty; they are meant for tests and baselines, not for experiments.

## 5. Model requirements

Every MythNet checkpoint will be published, if at all, together with a model card that states:

- version identifier, architecture and parameter count;
- training, validation and test dataset IDs and the split procedure;
- label source and its known biases (a model trained on engine evaluations inherits that engine's judgement and cannot independently confirm it);
- metrics on the held-out test set alongside the baselines, including cases where the model does not beat them;
- training time, peak memory, batch size and seed;
- intended use and known limitations.

No claim about MythNet's strength relative to any engine will be made without a documented comparison.

---

Copyright © 2026 Sumit Suman. All rights reserved.

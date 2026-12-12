# Prior Work and Comparable Tools

Status: Literature and tool review, compiled December 2026. A survey of public sources cannot establish that no similar work exists; this document maps related work and makes no novelty claim.

## 1. Research that Chess MythLab builds on

### Larry Kaufman, "The Evaluation of Material Imbalances" (Chess Life, 1999)
Kaufman filtered large game databases by exact material imbalances and compared results, converting score differences into fractions of a pawn. His best-known conclusions: an unpaired bishop and knight are worth about the same, and the bishop pair is worth roughly half a pawn on average. This is the most direct precedent for MythLab's bishop-pair template.
Relevance: it is an E4 (human outcome, observational) study. MythLab's paired counterfactual design attacks the same question from a different angle (E1 and E2, controlled), and the two can be compared directly.
Source: https://www.chess.com/article/view/the-evaluation-of-material-imbalances-by-im-larry-kaufman

### McGrath et al., "Acquisition of chess knowledge in AlphaZero" (PNAS, 2022)
The authors trained linear probes on AlphaZero's internal activations to see whether human chess concepts (including concepts taken from Stockfish's classical evaluation terms) can be decoded, and tracked when those concepts appear during training.
Relevance: this is the template for MythNet interpretability work in Phase 7: probe MythNet's hidden layers for concepts such as "bishop pair", "passed pawn" or "king safety", and report how well each is decodable.
Source: https://arxiv.org/abs/2111.09259

### McIlroy-Young, Sen, Kleinberg, Anderson, "Aligning Superhuman AI with Human Behavior: Chess as a Model System" (KDD 2020), and Maia-2 (2024)
Maia models are trained on human games to predict the moves humans actually play at given rating levels, rather than the best moves.
Relevance: a reminder that "good for engines" and "good for humans" are different questions. It supports keeping E2 (engine play) and E4 (human outcomes) separate, and suggests a later MythNet variant trained on human game results instead of engine labels.
Source: https://arxiv.org/abs/2006.01855

### Tomašev, Paquet, Hassabis, Kramnik, "Assessing Game Balance with AlphaZero: Exploring Alternative Rule Sets in Chess" (2020)
Used self-play engines to measure how rule changes affect draw rates and decisiveness.
Relevance: an example of using engine self-play as an experimental instrument, with the same caveat MythLab adopts: the findings are about strong engine play.
Source: arXiv 2009.04374 (verify the exact citation when writing the final research docs)

### Stockfish testing methodology (fishtest)
Stockfish changes are accepted using paired games from balanced openings with colours swapped, analysed with pentanomial statistics and sequential probability ratio tests.
Relevance: MythLab's E2 design borrows the game-pair unit and pentanomial analysis.

### Chess programming community material
The Chess Programming Wiki pages on material, bishop pair and evaluation collect decades of engine-author experience, including Sturman's and Kaufman's imbalance work.
Source: https://www.chessprogramming.org/Bishop_Pair

## 2. Data sources (all checked for licence)

| Source | What it is | Licence | Size notes | Use in MythLab |
|---|---|---|---|---|
| Lichess open database, standard games | Monthly PGN dumps of rated games | CC0 | Tens of GB compressed per recent month | Stream a slice, sample positions, never decompress to disk |
| Lichess evaluations file | Positions evaluated by Stockfish in users' browsers, JSON lines | CC0 | Hundreds of millions of positions; large file | Training labels for MythNet (not for controlled experiments) |
| Lichess puzzles | Tactical positions, tagged | CC0 | Millions of rows | Tactical filters, "non-quiet" negative examples |
| Syzygy tablebases 3-4-5 piece | Exact results for small endgames | Free to download and use | About 938 MB | E3 ground truth for endgame templates |
| Local PGN collections | Games supplied by the user of a local installation | Owned by their authors | Usually small | Local experiments; never committed to the repository |

## 3. Comparable tools

| Tool | What it does well | What it does not attempt |
|---|---|---|
| Lichess analysis board and opening explorer | Engine analysis, cloud evaluations, opening statistics from human games | Hypothesis-driven experiments, controlled comparisons, statistical classification |
| ChessBase and similar databases | Searching large game collections by material, structure and players | Counterfactual designs, uncertainty reporting, reproducible experiment records |
| Open-source GUIs (for example En Croissant, Nibbler) | Engine interfaces, game review | Research workflow |
| Academic notebooks and blog studies | One-off answers to specific questions | Reusable, reproducible platform with a UI |

## 4. What appears distinctive about Chess MythLab

Each of these exists somewhere in isolation. The combination is the contribution:

1. A **locked, versioned experiment specification** for chess hypotheses (pre-registration).
2. **Paired counterfactual position construction** with validation and explicit "constructed" labelling.
3. **Separate evidence levels** (engine belief, engine play, tablebase truth, human outcomes) that are never pooled.
4. A **ROPE-based classification** that distinguishes "no meaningful difference" from "inconclusive" and from "insufficient samples".
5. A **locally trained model (MythNet)** whose training data, splits and limitations are documented in model cards, used as a second instrument and for interpretability probing.
6. **Reports anchored on the board**: every number can be traced to positions that open on the board.

---

Copyright © 2026 Sumit Suman. All rights reserved.

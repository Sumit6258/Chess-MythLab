# Experiment Methodology

Status: Methodology specification. This document defines what Chess MythLab means by "testing a chess principle". The feature definitions in section 4 are implemented in `backend/mythlab/chess/features.py` (feature version 1); the quiet-position test is implemented in `backend/mythlab/position_foundry/quality.py` (quiet test version 2). The paired counterfactual design at evidence level E1, the statistics of section 6 for paired differences and the decision rule of section 7 are implemented in `backend/mythlab/simulation/` and `backend/mythlab/evidence/` (Milestone 4); section 12 records the choices the code makes where this document leaves room. Engine games (E2) are not implemented yet. Any disagreement between the code and this document is treated as a bug.

---

## 1. From a principle to a testable claim

A chess principle such as "the bishop pair is better than two knights" is not testable as stated. It becomes testable only after four choices are made explicit:

1. **Population:** which positions the claim is about (phase, material, structure, quietness).
2. **Intervention or comparison:** what differs between the things being compared, with everything else held as fixed as possible.
3. **Evaluator:** who or what judges the outcome (an engine at a fixed budget, engine play, tablebases, human game results).
4. **Metric and decision rule:** what number is computed and what size of difference counts as meaningful in chess terms.

The Myth Compiler's job is to force these four choices into a structured specification ([DATA_MODEL.md section 5](../architecture/DATA_MODEL.md#5-experiment-specification-pydantic-version-1)) and to show them to the user before anything runs.

## 2. Evidence levels are never pooled

Different evaluators answer different questions. Reports keep them in separate sections and never average them together.

| Level | Evaluator | Question it answers | Main weakness |
|---|---|---|---|
| E1: Engine belief | Static evaluation by a named engine at a fixed node budget | "What does Stockfish 19 at 200k nodes believe about these positions?" | It is an opinion of one engine. It is not ground truth and it can change between versions. |
| E2: Engine play | Games between engines from the experimental positions, colours swapped | "When engines play these positions out, what happens?" | Engine-versus-engine outcomes are draw-heavy and depend on budgets; conclusions are about engines, not humans |
| E3: Tablebase truth | Syzygy tablebases (positions with at most 5 pieces when the 3-4-5 set is installed) | "What is the exact game-theoretic result?" | Only applies to very small endgames |
| E4: Human outcomes | Results of real human games (local PGN collections or Lichess CC0 data) | "In human play at rating R, do positions with this feature score better?" | Observational: confounded by rating, selection and style; needs careful adjustment |

A finding is always reported with its level, for example: "Supported in tested conditions (E1: Stockfish 19, 200k nodes)". Claims about human performance are only made from E4 data, and claims of exact truth only from E3.

## 3. Experimental designs

### 3.1 Paired counterfactual design (primary, MVP)

Take real, game-derived positions that satisfy the population filters. For each one, construct variants that differ only in the factor under study, for example replacing bishops with knights on the same squares. Evaluate every variant with the same evaluator. Each original position plus its variants form one **unit**; analysis is done on within-unit differences.

Why this design first:

- Each position acts as its own control, which removes most confounding from structure, king safety and material elsewhere on the board.
- It avoids the selection problem of observational data: in human games, players often keep the bishop pair precisely when it is good, so "positions where someone has the bishop pair" are not a random sample.

Its weaknesses, which every report must state:

- Constructed positions are legal but not verified as reachable. They are labelled `constructed`.
- Substitution can create tactical accidents (a knight that now hangs, a check that becomes impossible). Validation rejects illegal positions, positions where the side not to move is in check, and positions where the substituted piece can be won by a simple exchange. Rejection counts are reported, because a high rejection rate is itself information.
- A square that suits a bishop may not suit a knight. This "square suitability" effect is part of what is measured, and the report says so. A later variant relocates the knight to its best nearby square as a sensitivity analysis.

### 3.2 Colour-swapped engine matches (E2, Phase 5)

From each unit's variants, play game pairs: engine A takes the side of interest in game 1, the colours are reversed in game 2 from the same start position. With two identical engine profiles the only difference between the two sides is the position itself.

Game pairs are the unit of analysis, not individual games, because the two games of a pair are correlated. A pair's score for the side of interest is one of {0, 0.5, 1, 1.5, 2}; this five-outcome model is called **pentanomial** and is the approach used by Stockfish's own testing framework (fishtest).

### 3.3 Matched observational design (E4, later)

For principles where a clean counterfactual is not possible (isolated queen's pawn, opposite-side castling, space advantage), compare positions that have the feature with positions that do not, matched on rating, phase, material and other features. This design can only support associations, and reports say "associated with" rather than "causes".

## 4. Operational definitions

Every feature used in a filter has one versioned definition in code and in this table. Changing a definition increments its version, and experiments record the versions they used.

| Term | Definition (version 1, provisional) |
|---|---|
| Quiet position | Version 2: side to move not in check, no capture with a positive static exchange evaluation available to the side to move, and no pawn promotion available. Static exchange evaluation uses the values P 100, N 320, B 330, R 500, Q 900, includes x-ray attackers revealed behind earlier captures, and counts a promotion during the exchange as a gain |
| Phase | `(non-pawn material of both sides) / (non-pawn material at the start)`, with N = B = 3, R = 5, Q = 9; 1 is the opening, 0 is a pawn endgame |
| Locked pawn pair | A White pawn and a Black pawn on the same file, directly blocking each other |
| Open file | A file with no pawns; half-open for a side if only the opponent has a pawn on it |
| Openness index | `O = 0.5 * (1 - P/16) + 0.3 * (F_open + 0.5 * F_half) / 8 + 0.2 * (1 - L/8)`, where P is the total number of pawns, F_open the number of open files, F_half the number of files half-open for exactly one side, L the number of locked pawn pairs. Range 0 to 1. |
| Open / semi-open / closed | O at least 0.60 / 0.35 to 0.60 / below 0.35 |
| Bishop pair | A side has bishops on both a light and a dark square |
| Phase band | Version 1, for subgroups: endgame below 0.35, reduced material 0.35 to 0.70, full material 0.70 and above (phase as defined above) |

The openness formula and its thresholds are a starting point, not a truth. Since version 0.2.0 their distribution can be inspected on any dataset through the Position Foundry statistics. Calibration against positions that a strong player would call open or closed has not been done yet and must be completed on game-derived positions before an experiment filters on openness. Every experiment that filters on openness runs a **sensitivity analysis** with thresholds shifted by plus and minus 0.1 and reports whether the classification changes.

## 5. Metric

### 5.1 Expected score instead of raw centipawns

Centipawns are not linear in winning chances: +300 versus +400 matters far less than 0 versus +100. Raw centipawn differences also change meaning between engine versions. The primary metric is therefore **expected score** from the engine's win/draw/loss model, which python-chess exposes for Stockfish evaluations:

$$E = \frac{W + 0.5\,D}{1000}$$

where W, D and L are win, draw and loss probabilities in per mille from the perspective of the side that owns the pieces under study. E lies in [0, 1] and reads as "expected points per game". Mate scores map to E = 1 or E = 0. Centipawn differences are reported as a secondary metric because players think in them.

Implemented in 0.3.0: Chess MythLab turns on the engine's `UCI_ShowWDL` option when it exists and uses the engine's own win/draw/loss figures. For an engine without that option, the figures come from python-chess's model of Stockfish's win rate (at ply 30) and every result is labelled `wdl_source: model_sf`, so the two sources are never mixed silently.

### 5.2 Unit-level difference

For a claim "arm A is better than arm B", unit i contributes

$$d_i = E_{A,i} - E_{B,i}$$

For the bishop-pair template two contrasts are pre-registered:

- **C1, the stated principle:** $d_i = E_{BB,i} - E_{NN,i}$
- **C2, pair synergy:** $s_i = (E_{BB,i} - E_{BN,i}) - (E_{BN,i} - E_{NN,i}) = E_{BB,i} - 2E_{BN,i} + E_{NN,i}$

If a bishop were simply worth a fixed amount more than a knight, each swap would cost the same and C2 would be zero. A positive C2 means the two bishops together are worth more than the sum of their parts. Separating C1 from C2 is what turns "bishops are good" into a sharper question about the pair.

## 6. Statistical methods

All methods take an explicit random generator seed and are unit-tested against known distributions and published examples.

### 6.1 Descriptive statistics
Sample size, mean, median, standard deviation and the full distribution of $d_i$ (histogram data stored for the report).

### 6.2 Effect size
- Raw effect: mean of $d_i$ in expected-score points (0.02 = two percentage points of score). This is the number that carries chess meaning.
- Standardised effect for paired data: $d_z = \bar{d} / s_d$. Useful for comparing experiments, never used alone.

### 6.3 Bootstrap confidence interval
Resample units with replacement B times (default B = 10,000) and compute the mean each time. The 2.5th and 97.5th percentiles of those means form a 95% percentile interval. When a unit can come from the same game as another unit (at most 2 per game by default), resampling is done by **game groups** (cluster bootstrap) so correlated units are not treated as independent.

### 6.4 Sign-flip permutation test
Under the null hypothesis of no effect, each $d_i$ is equally likely to be positive or negative. Draw M random sign vectors $\epsilon \in \{-1, +1\}^n$ and compute

$$p = \frac{1 + \#\{\,|\overline{\epsilon d}| \ge |\bar{d}|\,\}}{1 + M}$$

The Wilcoxon signed-rank test is reported alongside as a rank-based check.

### 6.5 Bayesian estimate
- For the mean of paired differences: the **Bayesian bootstrap**. Draw weights $w \sim \text{Dirichlet}(1, \dots, 1)$ and compute $\sum_i w_i d_i$; repeating this gives a posterior distribution of the mean without assuming normality. Reported as a 95% credible interval plus the posterior probabilities of being above, inside and below the ROPE.
- For win/draw/loss counts: with a Dirichlet(1, 1, 1) prior and observed counts (w, d, l), the posterior is Dirichlet(1 + w, 1 + d, 1 + l). Sampling $(p_W, p_D, p_L)$ gives the posterior of the score $S = p_W + 0.5\,p_D$.

### 6.6 Game pairs (pentanomial)
Pair scores $x_j \in \{0, 0.5, 1, 1.5, 2\}$; the per-game score is $\bar{x}/2$ with standard error $s_x / (2\sqrt{m})$ for m pairs. Draw rate and decisive rate are reported separately. A score can be translated into an Elo difference with $\Delta = -400 \log_{10}(1/s - 1)$, clearly labelled as engine Elo at the stated budget.

### 6.7 Multiple comparisons
- Pre-registered contrasts and subgroups: Holm correction (controls the chance of any false positive).
- Exploratory scans (for example "in which openness bands does the effect flip?"): Benjamini-Hochberg false discovery rate, and every such result is labelled **exploratory**. Exploratory findings can motivate a new locked experiment; they never change the classification of the current one.

### 6.8 Sample size planning
To estimate an effect with a 95% interval half-width h when the standard deviation of $d_i$ is $\sigma$:

$$n \approx \left(\frac{1.96\,\sigma}{h}\right)^2$$

Example: with $\sigma = 0.08$ and a target half-width of 0.01 expected-score points, $n \approx (1.96 \times 8)^2 \approx 246$ units. $\sigma$ is unknown at the start, so every experiment can run a small pilot (for example 100 units, clearly marked as a pilot and excluded from the final analysis) to estimate it.

## 7. Decision rule and classifications

Each experiment pre-registers a **region of practical equivalence (ROPE)**: the range of differences too small to matter in chess terms. Default for expected score: [-0.02, +0.02], meaning differences under two percentage points of score are treated as practically zero. The user may change it before locking; it cannot change afterwards.

Using the 95% interval (confidence or credible, both are reported and must agree for a firm classification):

| Condition | Classification |
|---|---|
| n is below the pre-registered minimum, or more than 30% of candidate units were rejected by validation | **Insufficient samples** |
| Whole interval above the ROPE (in the claimed direction) | **Supported in tested conditions** |
| Whole interval below the ROPE (opposite to the claimed direction) | **Contradicted in tested conditions** |
| Whole interval inside the ROPE | **No meaningful difference observed** |
| Interval overlaps the ROPE boundary | **Inconclusive** |

A separate flag, **Requires further investigation**, is added on top of any classification when:

- pre-registered subgroups reach opposite classifications after correction, or
- the sensitivity analysis (definition thresholds, node budget multiplied by 4) changes the classification, or
- two evaluators that should agree (two engine profiles, or engine and tablebase where both apply) disagree.

The words "true", "false", "proven" and "debunked" never appear in classifications. Every classification is followed by its conditions: population, evaluator, budget and sample size.

Statistical versus practical significance: a p-value below 0.05 with an interval entirely inside the ROPE is reported as "statistically detectable but practically negligible", which is the honest reading.

## 8. Counterexamples

For every experiment, the report lists units where the difference goes against the overall direction by more than the ROPE, sorted by size, with at most one unit per game and clustered by material signature so the list is diverse. Each counterexample opens on the board with both variants side by side. Counterexamples are often the most interesting part of a report: they show the conditions under which a principle fails.

## 9. Reproducibility

A run is reproducible when the following are stored, and every report shows them:

- Locked spec and its SHA-256
- Dataset IDs, manifests and file hashes
- Code version (Git commit or package version plus a "dirty" flag)
- Engine identity (`id name`, binary SHA-256) and full profile, including MultiPV and every UCI option sent
- Seeds for sampling, bootstrap and permutation
- Library versions and OS

`mythlab reproduce <run_id>` re-runs the analysis from stored trials (always possible) and, if the engine and datasets are available, re-runs a sample of evaluations and reports any differences.

### 9.1 Engine determinism is measured, not assumed

The paired design compares evaluations of two variants of a position; if the same position could score differently on two runs, that noise would enter every difference. Three choices remove the known sources of variation: a node limit instead of a time limit, one search thread, and a cleared engine state (`ucinewgame`) before every evaluation. Whether this is enough on a given machine is checked by `mythlab engine check` (implemented in 0.3.0): each of eight reference positions is searched three times in one engine process and once in a freshly started process, and the check passes only if best move and score never change. Experiments in later phases will require a passed check for their engine profile on the machine that runs them.

On the development machine (Stockfish 16, 200,000 nodes, one thread) all runs were identical, including node counts and principal variations. With two threads the results differed in 7 of 8 positions. A 200 ms time limit happened to agree on an idle machine, which is why a time-limited profile never passes the check: agreement under one load says nothing about another.

MultiPV is part of the profile, because several lines share one node budget and can change the main line. When MultiPV is used, lines may come from different search depths if the node limit stops an iteration part-way, so the lines are reported with their own depths and in the engine's ranking.

## 10. Template catalogue: how each starter myth would be tested

| # | Principle | Primary design | Evidence level | Notes |
|---|---|---|---|---|
| 1 | Bishop pair versus two knights | Paired counterfactual (BB, BN, NN) | E1, then E2 | MVP template; contrasts C1 and C2 |
| 2 | Doubled pawns and open-file compensation | Matched observational, plus counterfactual where a pawn can be shifted legally | E1, E4 | Counterfactual pawn moves change a lot at once; label carefully |
| 3 | Rook behind a passed pawn | Counterfactual rook relocation (behind, in front, side) | E3 for KRP v KR, E1 beyond | The 5-piece tablebase gives exact answers for the simplest cases |
| 4 | Knight outposts | Counterfactual knight relocation to an outpost versus a non-outpost square | E1 | Relocation must keep the position legal and quiet |
| 5 | Isolated queen's pawn | Matched observational | E1, E4 | Associations only |
| 6 | Opposite-side castling | Observational: decisive-game rate and attack indicators | E4 | A good human-data experiment: "more decisive" is measurable |
| 7 | Space advantage | Observational with a defined space metric | E1, E4 | Definition is the hard part; version it |
| 8 | Central pawn control | Observational, some counterfactual pawn swaps | E1 | |
| 9 | King activity in endgames | Counterfactual king relocation | E3 for small endgames, E1 beyond | Strong candidate for exact results |
| 10 | Piece activity versus material | Observational regression on mobility and material | E1, E4 | Interactions matter; avoid one-number answers |
| bonus | Knight on the rim | Counterfactual knight relocation rim versus centre | E1 | Simple and visual; good second template |

## 11. Known limitations (stated up front)

- Engine evaluations reflect one engine's learned judgement. Stockfish's network was trained on vast amounts of engine data and may already encode the principles being tested, so E1 results describe the engine, not chess itself.
- Constructed positions are not guaranteed to be reachable in a real game.
- Operational definitions (openness, quietness, space) are choices. Different reasonable choices can change results, which is why sensitivity analysis is mandatory.
- Human game data is observational and confounded.
- Small samples, a single engine and a single budget limit generality; reports say "in tested conditions" for this reason.

## 12. Implementation notes (Evidence Engine version 1)

These are the choices the code makes where the sections above leave room. Each analysis stores them in its method record.

- **Perspective.** Every trial stores the expected score of the side that owns the pieces under study, so a unit's arms compare directly.
- **Evaluation filter.** `abs_eval_cp_max` ("balanced positions only") needs the engine, so it is applied at analysis time: a unit is kept only when its original position scored within the window and not as a forced mate. The minimum sample size counts kept units, and the number left out is reported.
- **Clustering.** The bootstrap resamples games, the sign-flip test flips the sign of a whole game's differences, and the Bayesian bootstrap puts its Dirichlet weights on games. With 16 games or fewer the sign-flip test enumerates every sign vector and is exact.
- **Wilcoxon.** Zero differences are dropped. With up to 50 differences and no ties or zeros the exact distribution is used; otherwise the normal approximation with the tie correction and no continuity correction.
- **Intervals.** Both interval types are percentile intervals at the pre-registered level. A boundary point of the ROPE belongs to the ROPE. For a two-sided claim, a whole interval outside the ROPE on either side reads as Supported, inside as No meaningful difference, and anything else as Inconclusive.
- **Rejected by validation.** The 30% rule counts failed constructed-position checks only, against failed checks plus units drawn; the per-game limit and positions the transform does not apply to are not validation failures.
- **Multiple comparisons.** C1 is the primary contrast and is read at the pre-registered level. Secondary readings (C2 and every subgroup cell) use intervals widened for their number (Bonferroni intervals, the interval counterpart of Holm's procedure) when the spec asks for a correction, and the p-values of all tests are adjusted together as the spec asks.
- **Subgroups.** Each band of a pre-registered subgroup is read with the primary contrast and needs at least 30 units; with fewer it reads Insufficient samples. Opposite readings (Supported in one band, Contradicted in another) raise the further investigation flag.
- **Sensitivity.** The node budget check is a second run of the same positions with a profile identical to the locked one except for four times the node limit; a different classification raises the flag. The openness threshold check (section 4) is not implemented yet, because shifting the thresholds outwards needs units outside the locked draw; reports say so whenever the population filters on openness.
- **Counterexamples.** At most 12, at most one per game, taken in turn from each material signature and shown largest first.
- **Seeds.** Each test draws from its own generator seeded with the spec's seed and the test's name, so `mythlab experiment reproduce` repeats every number exactly from the stored trials.

---

Copyright © 2026 Sumit Suman. All rights reserved.

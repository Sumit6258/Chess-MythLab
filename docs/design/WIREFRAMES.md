# Initial UI Wireframes

Status: Low-fidelity layouts. The application shell and the Explorer are implemented since version 0.1.0 (see the README screenshot) and the Position Foundry since version 0.2.0; the Dashboard, Myth Compiler and Evidence Explorer layouts describe planned sections. Values shown as `<...>` are placeholders; the application displays only stored data.

## 1. App shell (desktop, 1280 px and wider)

```
┌────┬──────────────────────────────────────────────────────────────────────────────┐
│ ML │  Position Foundry ▸ ds_01J... ▸ pos_3fa9...                  [job: idle]     │
│    ├───────────────────────────────┬──────────────────────────────────────────────┤
│ ⌂  │  SPECIMEN BOARD               │  RESEARCH PANEL (changes per section)        │
│ ▤  │  ┌─────────────────────────┐  │                                              │
│ ✎  │  │ 8 ♜ . ♝ ♛ ♚ . . ♜      │  │                                              │
│ ◫  │  │ 7 ♟ ♟ . . ♝ ♟ ♟ ♟      │  │                                              │
│ ⚔  │  │ 6 . . ♞ ♟ . ♞ . .      │  │                                              │
│ ◉  │  │ 5 . . . . ♟ . . .      │  │                                              │
│ ∑  │  │ 4 . . ♗ . ♙ . . .      │  │                                              │
│ ⟲  │  │ 3 . . ♘ . . ♘ . .      │  │                                              │
│ ⓘ  │  │ 2 ♙ ♙ ♙ ♙ . ♙ ♙ ♙      │  │                                              │
│    │  │ 1 ♖ . ♗ ♕ ♔ . . ♖      │  │                                              │
│    │  │   a b c d e f g h      │  │                                              │
│    │  └─────────────────────────┘  │                                              │
│    │  [flip] [reset] [overlay ▾]   │                                              │
│    │  FEN  r1bqk2r/pp2bppp/...  ⧉  │                                              │
│    │  1. e4 e5 2. Nf3 Nc6 3. Bc4 … │                                              │
├────┴───────────────────────────────┴──────────────────────────────────────────────┤
│ Chess MythLab | Created and maintained by Sumit Suman      © 2026 Sumit Suman       │
└───────────────────────────────────────────────────────────────────────────────────┘
```

Navigation rail icons, top to bottom: Dashboard, Library, Compiler, Foundry, Arena, MythNet, Evidence, History, About.

## 2. Research Dashboard

```
SPECIMEN: latest experiment's most informative counterexample   │ RESEARCH PANEL
                                                                │ Experiments   <n> total · <n> completed · <n> draft
                                                                │ Positions     <n> across <n> datasets
                                                                │ Simulated     <n> evaluations · <n> games
                                                                │ MythNet       <version or "not trained yet">
                                                                │ ───────────────────────────────────────────
                                                                │ LATEST FINDING (serif)
                                                                │ "<classification sentence with conditions>"
                                                                │  ▲ Supported in tested conditions
                                                                │  E1 · <engine> · <nodes> · n = <n>   [open report]
                                                                │ ───────────────────────────────────────────
                                                                │ RECENT ACTIVITY
                                                                │  <time>  run_01J... completed   MYTH-0001
                                                                │  <time>  ds_01J... built        <n> positions
```

Every count links to the list it summarises. On a fresh install the panel shows "No experiments yet" with a "Build a dataset" action instead of zeros dressed up as a dashboard.

## 3. Myth Compiler and experiment builder

```
SPECIMEN: shows arm preview for the selected sample unit        │ 1  QUESTION
┌───────────┐ ┌───────────┐ ┌───────────┐                       │ [Does the bishop pair outperform two knights in open ]
│  BB  orig │ │  BN       │ │  NN       │  ◂ unit 3 of 1,000 ▸  │ [positions?                                         ]
│  board    │ │  board    │ │  board    │                       │ [Interpret]
└───────────┘ └───────────┘ └───────────┘                       │
changed squares outlined in teal                                │ 2  PROPOSED INTERPRETATION  (confirm or edit)
                                                                │  template     minor_piece_pair_substitution v1
                                                                │  population   bishop pair vs B+N, phase 0.3-0.8,
                                                                │               openness ≥ 0.60, quiet, |eval| ≤ 150
                                                                │  arms         BB · BN · NN (same squares)
                                                                │  evaluator    Stockfish profile "sf19-200k-1t"
                                                                │  metric       expected score (owner's view)
                                                                │  unrecognised phrases: none
                                                                │
                                                                │ 3  POPULATION    matching positions: <live count>
                                                                │ 4  DECISION      ROPE ±0.02 · 95% · min n 200
                                                                │                  subgroups: openness, phase (Holm)
                                                                │ 5  [Save draft]   [Lock experiment]
```

Locking shows a final summary and the spec hash. After locking, fields become read-only and an "Edit as new version" action appears.

## 4. Position Foundry: dataset browser

Implemented in 0.2.0 with the same parts (filters, a position table and the selected position on a board with its features), plus a job strip, dataset list, creation form and diversity statistics. Differences from this sketch: the board sits to the right of the table, the table uses "Load more" instead of page links, and the overlay toggles are not implemented yet.

```
SPECIMEN: selected row                       │ DATASET ds_01J...   origin: game_derived   <n> positions
                                             │ source: <file>  seed: <seed>  method: pgn_sampler v1
overlay toggles:                             │ ┌ filters ───────────────────────────────────────────┐
[control] [pawn structure] [king zone]       │ │ phase [0.3 ━━●━━━━● 0.8]  openness [≥ 0.60]        │
                                             │ │ bishop pair [W ✓] [B ·]   quiet [✓]  origin [game] │
feature card for the specimen:               │ └────────────────────────────────────────────────────┘
 material   KRBBNPPPPPP v KRBNNPPPPPP        │  id           openness phase quality  material
 openness   0.68   phase 0.55                │  pos_3fa9…    0.68     0.55  0.91     BB v BN   ◂ selected
 isolated   W 1 · B 0   passed W 0 · B 1     │  pos_81c2…    0.71     0.49  0.88     BB v BN
 quality    0.91  flags: none                │  pos_0d7e…    0.63     0.61  0.74     BB v NN
                                             │  ‹ prev   page 3   next ›   (keyset pagination)
```

## 5. Evidence Explorer: experiment report

```
MYTH-0001 v1 · Bishop pair versus two knights in open middlegames          [provenance ▸]

  "In <n> open, quiet middlegame positions, replacing the bishop pair with two knights on
   the same squares lowered the owner's expected score by <x> (95% CI <a> to <b>)."   (serif)

  ▲ Supported in tested conditions      E1 · Stockfish <version> · <nodes> nodes · 1 thread · n = <n>

  C1  BB − NN    ──────────[▓▓▓ ROPE ▓▓▓]────────●━━━━━━━━━━┥        expected score difference
  C2  synergy    ──────────[▓▓▓ ROPE ▓▓▓●━━━━━┥────────────         (pair worth more than its parts?)
                         -0.02   0   +0.02

  distribution of d_i: ▁▂▃▅▇█▇▅▃▂▁        subgroups (Holm): openness bands · phase bands
  sensitivity: openness ±0.1 → unchanged · nodes ×4 → unchanged
  limitations: constructed positions · single engine · square suitability (see methodology §3.1)

  COUNTEREXAMPLES  (difference opposite to the claim, beyond ROPE)
  ┌─────────┬─────────┐ ┌─────────┬─────────┐ ┌─────────┬─────────┐
  │ BB      │ NN      │ │ BB      │ NN      │ │ BB      │ NN      │   click → loads into
  │ board   │ board   │ │ board   │ board   │ │ board   │ board   │   CompareBoards
  └─────────┴─────────┘ └─────────┴─────────┘ └─────────┴─────────┘
   d = <value>            d = <value>            d = <value>
```

## 6. Mobile (below 768 px)

```
┌──────────────────────────┐
│ MythLab   MYTH-0001   ⋯  │
├──────────────────────────┤
│                          │
│     SPECIMEN BOARD       │
│     full width           │
│     tap-to-move          │
│                          │
├──────────────────────────┤
│ [Result][Units][Method]  │  ◂ tabs
│ ▲ Supported in tested    │
│   conditions             │
│ ━━━━[ROPE]━━━●━━━┥       │
│ n = <n> · E1 · <engine>  │
├──────────────────────────┤
│ ⌂   ▤   ✎   ∑   ⋯        │  ◂ bottom navigation
└──────────────────────────┘
```

---

Copyright © 2026 Sumit Suman. All rights reserved.

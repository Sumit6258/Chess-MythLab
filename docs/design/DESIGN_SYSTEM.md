# Design System: "The Specimen"

Status: Partly implemented. The tokens, typography, application shell, Specimen Board, the Position Foundry components (status badges, progress bars, histograms) and the engine components (evaluation bar, analysis lines) are in `frontend/src` (version 0.3.0). The evaluation bar uses the board's ivory and ink colours rather than a data palette, because it depicts White and Black. Evidence components are specified here for later phases. Colour contrast is to be verified against WCAG AA during the Phase 10 accessibility review.

## 1. Idea

A research lab puts the thing being studied in the middle of the bench. In Chess MythLab, that thing is a position. The **Specimen Board** is a board that stays docked on every screen and always shows the position currently under study: the position being explored, the selected unit of an experiment, a counterexample, a training sample MythNet got wrong. Panels around it change with the section; the specimen stays.

This single rule is what stops the product from becoming a generic dashboard: no screen exists without a board, and every number on a screen can put a position on that board.

Tone: a quiet instrument, not a game. Closer to an oscilloscope or a journal page than to a chess website.

## 2. Colour tokens

### Surfaces and text

| Token | Hex | Use |
|---|---|---|
| `--ink-950` | `#0B0D10` | App background |
| `--ink-900` | `#111418` | Sunken areas, code blocks |
| `--graphite-800` | `#1A1E23` | Panels |
| `--graphite-700` | `#242A31` | Raised panels, hover |
| `--graphite-600` | `#333B44` | Hairline borders, dividers |
| `--ivory-100` | `#EFE8D8` | Primary text, key figures |
| `--ivory-300` | `#CFC6B2` | Secondary text |
| `--slate-400` | `#8A9099` | Tertiary text, axis labels |

### Accent and evidence

| Token | Hex | Meaning | Glyph (never colour alone) |
|---|---|---|---|
| `--teal-400` | `#4FB3A9` | The single interactive accent: focus, selection, primary action | |
| `--evidence-supported` | `#6DBE7B` | Supported in tested conditions | ▲ |
| `--evidence-contradicted` | `#E0645C` | Contradicted in tested conditions | ▼ |
| `--evidence-equivalent` | `#8FA6BD` | No meaningful difference | ═ |
| `--evidence-inconclusive` | `#E3A64A` | Inconclusive; also used for uncertainty bands | ◇ |
| `--evidence-insufficient` | `#6E747C` | Insufficient samples (dashed outline) | ○ |
| `--error` | `#E0645C` | System errors (with an icon and text) | |

Green and red alone are hard to tell apart for many people with colour-vision deficiency, so every evidence state also has a glyph and a text label.

### Board

| Token | Hex | Note |
|---|---|---|
| `--board-light` | `#D9CEB2` | Warm ivory |
| `--board-dark` | `#6E7A6C` | Muted sage graphite; keeps pieces legible on a dark UI |
| `--board-last-move` | `rgba(79,179,169,0.35)` | Teal tint |
| `--board-legal-dot` | `rgba(11,13,16,0.35)` | |
| `--board-check` | radial `#E0645C` at 60% | |
| Coordinates | `--ink-900` on light squares, `--ivory-100` on dark | Inside the board edge, 10 px |

### Data visualisation

- Sequential (control, density): single-hue ramp from `--graphite-700` to `--teal-400` to `#BFEAE4`.
- Diverging (White influence versus Black influence): teal for White, copper `#C98A4B` for Black, neutral `--graphite-700` in the middle.
- Intervals: interval bar in `--ivory-100`, ROPE band as a translucent `--evidence-equivalent` rectangle behind it, zero line in `--slate-400`.
- Real data only. Empty states say "No data yet" with the action that would create it.

## 3. Typography

All three families are licensed under the SIL Open Font License and are **self-hosted** (no requests to font CDNs).

| Role | Family | Use |
|---|---|---|
| Interface | IBM Plex Sans | Navigation, labels, body text |
| Data | IBM Plex Mono | FEN, PGN, IDs, numbers in tables, seeds, hashes |
| Research voice | Source Serif 4 | Hypothesis statements, report titles, classification sentences |

Scale (rem): 0.75, 0.875, 1, 1.125, 1.375, 1.75, 2.25. Numbers use tabular figures (`font-variant-numeric: tabular-nums`) so columns align.

The serif is used sparingly and on purpose: whenever the interface states a claim ("The bishop pair scored higher than two knights in 1,000 open middlegame positions"), it switches to the serif. Readers learn that serif text is a finding, sans text is interface.

## 4. Shape, spacing and motion

- Spacing grid: 4 px base, 8 px rhythm.
- Corner radius: 2 px for controls, 4 px for panels. No pill shapes except tags.
- Borders: 1 px `--graphite-600`. No glows, no gradients, no drop shadows larger than 1 px.
- Density: research tools are read closely; default to compact rows (32 px) with a comfortable mode toggle.
- Motion: piece movement 120 ms ease-out; panel transitions 150 ms; nothing loops; everything respects `prefers-reduced-motion`.

## 5. Layout and responsiveness

| Width | Layout |
|---|---|
| 1280 px and above | Three zones: navigation rail (64 px), Specimen Board column (board 480 to 640 px), research panel (rest) |
| 768 to 1279 px | Navigation collapses to icons; board and panel side by side, panel can slide over |
| Below 768 px | Single column: board full width at the top (squares at least 40 px), section content in tabs below, navigation in a bottom bar |

Mobile input: tap a piece, tap a destination (drag also works but is not required). Promotion uses a large picker. Charts switch to simplified forms on narrow screens (for example an interval bar instead of a full distribution).

## 6. Core components

- **SpecimenBoard**: board plus overlay layer (arrows, square tints, heatmap, structure marks), move list, FEN field, flip, reset. Accepts `annotations` from any section.
- **CompareBoards**: two to four synchronised boards with a diff mode that outlines changed squares (used for experiment arms and counterexamples).
- **EvidenceBadge**: glyph, label, conditions line ("E1 · Stockfish 19 · 200k nodes · n = 1,000").
- **IntervalPlot**: point estimate, interval, ROPE band, zero line.
- **ProvenanceDrawer**: slides out from any figure; shows spec hash, dataset IDs, engine identity, seeds, code version.
- **JobStrip**: one-line status for the running job (progress, current position thumbnail, cancel).
- **PositionTable**: virtualised, paginated; clicking a row loads the specimen.

## 7. Navigation

1. Research Dashboard
2. Experiment Library
3. Myth Compiler
4. Position Foundry
5. Simulation Arena
6. MythNet
7. Evidence Explorer
8. Research Memory (hidden until Phase 9; no empty pages)
9. Experiment History
10. About Chess MythLab

Sections that are not built yet are not shown, in line with the rule "no buttons that do nothing".

## 8. Branding

- Wordmark: "Chess MythLab" set in Source Serif 4, with "Myth" in italic. No mascot, no generated logo art.
- Footer on every page: "Chess MythLab | Created and maintained by Sumit Suman" and the copyright line.
- About page: purpose, creator and owner (Sumit Suman), statement that the research engine and ML components are developed as part of the project, data sources and their licences, third-party software notices (python-chess, Stockfish, react-chessboard and others, with their licences).
- HTML `<meta name="author" content="Sumit Suman">` and application metadata from `mythlab.provenance`.

---

Copyright © 2026 Sumit Suman. All rights reserved.

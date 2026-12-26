# Design System: "The Specimen"

Status: Partly implemented. The tokens, typography, application shell, Specimen Board, the Position Foundry components (status badges, progress bars, histograms) and the engine components (evaluation bar, analysis lines) are in `frontend/src` (version 0.3.0). The evaluation bar uses the board's ivory and ink colours rather than a data palette, because it depicts White and Black. Evidence components are specified here for later phases. A light theme redefines the surface, text, accent, evidence and chart tokens (section 2.1). Colour contrast is to be verified against WCAG AA during the Phase 10 accessibility review.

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

### 2.1 Light theme

The dark theme is the default. The light theme (`:root[data-theme="light"]`, chosen with the pawn button in the header) keeps every token name and changes its value, so components need no theme-specific rules.

| Token | Light value | Note |
|---|---|---|
| `--ink-950`, `--ink-900` | `#F2F1ED`, `#E8E7E2` | Paper background and sunken areas |
| `--graphite-800`, `--graphite-700`, `--graphite-600` | `#FFFFFF`, `#E3E1DB`, `#C7C4BC` | Panels, raised areas, borders |
| `--ivory-100`, `--ivory-300`, `--slate-400` | `#1A1C20`, `#3B4047`, `#5D636C` | Primary, secondary and tertiary text |
| `--teal-400` | `#17736A` | Accent, dark enough for text and white labels |
| Evidence | `#2E8540`, `#C23A31`, `#50708F`, `#A8701A`, `#737981` | Supported, contradicted, equivalent, inconclusive, insufficient |
| `--viz-confidence`, `--viz-credible` | `#2A78D6`, `#D45A1B` | Interval series, validated for colour-vision separation and contrast on white |

Unchanged in both themes: the board squares and highlights, `--side-white` and `--side-black` (anything that depicts White or Black, such as the evaluation bar), and the QR code, which is always black on white so it scans.

## 3. Typography

All three families are licensed under the SIL Open Font License and are **self-hosted** (no requests to font CDNs).

| Role | Family | Use |
|---|---|---|
| Interface | IBM Plex Sans | Navigation, labels, body text |
| Data | IBM Plex Mono | FEN, PGN, IDs, numbers in tables, seeds, hashes |
| Research voice | Source Serif 4 | Hypothesis statements, report titles, classification sentences |

Scale (rem): 0.75, 0.875, 1, 1.125, 1.375, 1.75, 2.25. Body text is 15 px with a line height of 1.55. Weights: sans 400 for text and 500 for buttons, labels and table headings; serif 600 for page and panel titles. Numbers use tabular figures (`font-variant-numeric: tabular-nums`) so columns align.

The serif is used sparingly and on purpose: whenever the interface states a claim ("The bishop pair scored higher than two knights in 1,000 open middlegame positions") or a question, it switches to the serif. Page titles, panel titles and section headings are also set in the serif, in sentence case. Readers learn that serif text is a question, a finding or a heading, sans text is interface.

No tracked all-capital labels: panel titles, badges and status tags are sentence case. Monospace is reserved for data (FEN, IDs, hashes, numbers in tables), never for labels.

## 4. Shape, spacing and motion

- Spacing grid: 4 px base, 8 px rhythm.
- Corner radius: 3 px for controls, 4 px for panels, 8 px for modal panels. No pill shapes except tags; the header's theme button is round.
- Borders: 1 px `--graphite-600`. No glows and no gradients. The only drop shadows larger than 1 px are on overlays that float above the page (modals, the promotion picker), from `--shadow-overlay`.
- Controls are at least 36 px high, and 44 px on touch layouts.
- Density: research tools are read closely; default to compact rows (32 px) with a comfortable mode toggle.
- Motion: piece movement 120 ms ease-out; panel transitions 150 ms; nothing loops; everything respects `prefers-reduced-motion`.

## 5. Layout and responsiveness

| Width | Layout |
|---|---|
| 761 px and above | Navigation rail (200 px) with grouped, labelled links; page content beside it. On the analysis board the board and its panel sit side by side above 1100 px and stack below. |
| 760 px and below | Single column. A top bar holds the wordmark and a Menu button that opens the full, labelled navigation (Escape or choosing a page closes it). Touch targets are at least 44 px. |

Mobile input: tap a piece, tap a destination (drag also works but is not required). Promotion uses a large picker. Charts switch to simplified forms on narrow screens (for example an interval bar instead of a full distribution).

## 6. Core components

- **SpecimenBoard**: board plus overlay layer (arrows, square tints, heatmap, structure marks), move list, FEN field, flip, reset. Accepts `annotations` from any section.
- **CompareBoards**: two to four synchronised boards with a diff mode that outlines changed squares (used for experiment arms and counterexamples).
- **EvidenceBadge**: glyph, label, conditions line ("E1 · Stockfish 19 · 200k nodes · n = 1,000").
- **IntervalPlot**: point estimate, interval, ROPE band, zero line.
- **ProvenanceDrawer**: slides out from any figure; shows spec hash, dataset IDs, engine identity, seeds, code version.
- **JobStrip**: one-line status for the running job (progress, current position thumbnail, cancel).
- **PositionTable**: virtualised, paginated; clicking a row loads the specimen.

- **Modal**: overlay dialog with a title, body and footer actions; focus moves in and stays inside, Escape or the backdrop closes it, focus returns to the opener. Used by the Support dialog.
- **ThemeToggle**: round header button with a drawn pawn, white in the dark theme and black in the light theme, labelled with the theme it switches to.

## 7. Navigation

Labels describe what a visitor does, not how the lab is built. Internal names (Position Foundry, Myth Compiler, Simulation Arena) stay in the code and documentation; route names stay stable so old links keep working.

| Group | Link | Route | Status |
|---|---|---|---|
| (top) | Home | `#/home` | Implemented: purpose, how a test works, questions to test |
| (top) | Analysis board | `#/explorer` | Implemented |
| (top) | Practice | `#/practice` | Implemented: position editor and games against the browser engine |
| (top) | Puzzles | `#/puzzles` | Implemented: six levels, motif filter, hints and solutions |
| (top) | Progress | `#/progress` | Implemented: rating, accuracy, activity, practice and review history, export and import |
| (top) | Learn | `#/learn` | Implemented: interactive course, lesson map and lesson player |
| Research lab | Explore data | `#/foundry` | Implemented (Position Foundry) |
| Research lab | Experiments | `#/experiments` | Implemented (builder and Myth Compiler) |
| Research lab | Evidence | | Planned (Phases 5 and 6) |
| Lab settings | Engines, System status, About | `#/engines`, `#/system`, `#/about` | Implemented; System status is local only |

Practice and Puzzles sit next to the analysis board in the top group; if more training sections arrive they may move into a "Play and practise" group. The puzzle level picker is a row of six toggle buttons (three per row on phones), each with its name and rating range. Sections that are not built yet are not shown, in line with the rule "no buttons that do nothing"; the home page may name them as in development, never as available.

## 8. Branding

- Wordmark: "Chess MythLab" set in Source Serif 4, with "Myth" in italic. No mascot, no generated logo art.
- Footer on every page: "Chess MythLab | Created and maintained by Sumit Suman" and the copyright line.
- About page: purpose, creator and owner (Sumit Suman), statement that the research engine and ML components are developed as part of the project, data sources and their licences, third-party software notices (python-chess, Stockfish, react-chessboard and others, with their licences).
- HTML `<meta name="author" content="Sumit Suman">` and application metadata from `mythlab.provenance`.

---

Copyright © 2026 Sumit Suman. All rights reserved.

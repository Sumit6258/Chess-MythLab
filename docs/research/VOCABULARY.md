# Myth Compiler vocabulary

Copyright © 2026 Sumit Suman. All rights reserved.

The Myth Compiler turns a question written in plain words into a template and its parameters. It does this with a fixed vocabulary, not with a language model: every phrase it understands is listed below, together with the concept it stands for and what that concept sets. The source of truth is `backend/mythlab/compiler/vocabulary.yaml`; this page is generated from it (version 1).

## How a question is read

1. The text is lower-cased and split into words made of letters; hyphenated words such as `semi-open` stay together, and digits and punctuation separate words.
2. Phrases are matched on whole words, longest phrase first, so `two knights` wins over `knights`.
3. Each matched phrase sets a template, an arm, a parameter value or a direction.
4. Words in the ignore list (below) are skipped. Every other run of unmatched words is reported as unsupported, with up to three similar phrases from the vocabulary. Unsupported words are never used and never guessed.
5. If the matched concepts belong to one template, that template is chosen. If they belong to several, the question is refused and each principle has to be tested separately. If none matches, no template is chosen.
6. The claimed direction follows word order. "Is the bishop pair better than two knights?" claims BB greater than NN; "Are two knights better than the bishop pair?" names the second arm first, so the same comparison is stored with the direction reversed (BB less than NN).
7. When the same parameter is set twice with different values, the first value is used and a message says so.

The parse result is only a proposal. The builder shows it in full, and nothing is stored until a draft is created from the template, where every parameter can be changed and is validated again.

## Concepts

| Concept | Phrases | Sets | Definition |
|---|---|---|---|
| `bishop_pair` | `bishop pair`, `pair of bishops`, `two bishops`, `both bishops`, `the bishops` | `template=minor_piece_pair_substitution, arm=BB` | One side has bishops on both square colours (methodology section 4). |
| `two_knights` | `two knights`, `pair of knights`, `knight pair`, `both knights` | `template=minor_piece_pair_substitution, arm=NN` | Both bishops of the pair replaced by knights on the same squares. |
| `bishop_and_knight` | `bishop and knight`, `knight and bishop`, `bishop plus knight` | `template=minor_piece_pair_substitution, arm=BN` | One bishop of the pair, chosen at random from the seed, replaced by a knight. |
| `knight_on_rim` | `knight on the rim`, `knights on the rim`, `knight on the edge`, `knights on the edge`, `rim knight`, `rim knights`, `on the rim`, `on the edge`, `edge of the board` | `template=knight_rim_relocation, arm=RIM` | A knight on the a- or h-file or on the first or eighth rank. |
| `knight_in_centre` | `in the centre`, `in the center`, `central knight`, `central knights`, `centralised knight`, `centralized knight`, `centralised`, `centralized` | `template=knight_rim_relocation, arm=CENTRE` | The same knight on the nearest valid square of c3 to f6. |
| `open` | `open positions`, `open position`, `open games`, `open game`, `open` | `parameter=openness, value=open` | Openness index of at least 0.60 (methodology section 4). |
| `semi_open` | `semi-open positions`, `semi-open`, `semi open`, `half-open` | `parameter=openness, value=semi_open` | Openness index from 0.35 to 0.60. |
| `closed` | `closed positions`, `closed position`, `closed`, `blocked positions`, `blocked` | `parameter=openness, value=closed` | Openness index below 0.35. |
| `opening` | `openings`, `opening` | `parameter=phase, value=opening` | Phase of at least 0.8 (most non-pawn material still on the board). |
| `middlegame` | `middlegames`, `middlegame`, `middle game`, `middle games` | `parameter=phase, value=middlegame` | Phase from 0.3 to 0.8. |
| `endgame` | `endgames`, `endgame`, `endings`, `ending`, `end game` | `parameter=phase, value=endgame` | Phase below 0.3. |
| `quiet` | `quiet positions`, `quiet position`, `quiet`, `calm positions` | `parameter=quiet, value=True` | Quiet test version 2 (no check, no winning capture, no promotion). |
| `with_queens` | `with queens`, `queens on the board`, `queens on` | `parameter=queens, value=present` | At least one queen on the board. |
| `without_queens` | `without queens`, `no queens`, `queenless`, `queens off`, `queens traded`, `queens exchanged` | `parameter=queens, value=absent` | No queens on the board. |
| `better` | `outperform`, `outperforms`, `better than`, `stronger than`, `worth more than`, `superior to`, `beat`, `beats`, `better`, `stronger` | `direction=greater` | The first arm is claimed to score higher than the second. |
| `worse` | `worse than`, `weaker than`, `worth less than`, `inferior to`, `worse`, `weaker`, `dim`, `bad` | `direction=less` | The first arm is claimed to score lower than the second. |
| `different` | `differ from`, `different from`, `any difference`, `differ`, `different` | `direction=two_sided` | A difference in either direction. |

## Ignored words

a, an, the, does, do, did, is, are, was, were, be, been, really, actually, always, usually, generally, often, in, on, of, at, to, for, than, and, or, with, it, its, that, this, these, those, there, when, where, whether, which, what, who, how, more, most, much, very, true, myth, principle, chess, position, positions, game, games, side, sides, player, players, piece, pieces, against, versus, vs, compared, other, one, two, if, as, by, from, has, have, having, still, then, so, test, can, could, would, should, will, hold, holds

## Changing the vocabulary

Add or change entries in `vocabulary.yaml`, then regenerate this page. The loader refuses a phrase listed under two concepts, and `backend/tests/test_compiler.py` checks that every template and parameter value an entry sets exists in a template. Quote words that YAML reads as booleans (`on`, `off`, `yes`, `no`, `true`, `false`) in the ignore list.

# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Rule-based concept extraction: question text in, recognised concepts and unsupported phrases out.

Matching works on whole words, case-insensitively, longest phrase first, so
"open positions" wins over "open" and "opening" is never read as "open".
Every word that is neither part of a recognised phrase nor in the vocabulary's
ignore list is reported as unsupported, grouped into phrases, with the nearest
vocabulary phrases as suggestions. Nothing is guessed: if the text names no
template, or names two, the result says so and leaves the choice to the user.
"""

from __future__ import annotations

import difflib
import re
from dataclasses import asdict, dataclass, field
from typing import Any

from mythlab.compiler.vocabulary import Entry, load_vocabulary

WORD = re.compile(r"[a-z]+(?:-[a-z]+)*")
MAX_QUESTION = 1000


@dataclass
class Match:
    phrase: str
    start: int
    end: int
    concept: str
    definition: str
    sets: dict[str, Any]


@dataclass
class Unsupported:
    phrase: str
    start: int
    end: int
    suggestions: list[str]


@dataclass
class ParseResult:
    text: str
    template: str | None
    parameters: dict[str, Any]
    claim: dict[str, Any] | None
    concepts: list[Match] = field(default_factory=list)
    unsupported: list[Unsupported] = field(default_factory=list)
    messages: list[str] = field(default_factory=list)

    def public(self) -> dict[str, Any]:
        return asdict(self)


def _tokens(text: str) -> list[tuple[str, int, int]]:
    lowered = text.lower()
    return [(m.group(0), m.start(), m.end()) for m in WORD.finditer(lowered)]


def _phrase_index(entries: list[Entry]) -> list[tuple[list[str], Entry]]:
    index = [(phrase.split(), entry) for entry in entries for phrase in entry.phrases]
    index.sort(key=lambda item: -len(item[0]))  # longest first
    return index


def parse_question(text: str) -> ParseResult:
    vocabulary = load_vocabulary()
    text = text[:MAX_QUESTION]
    tokens = _tokens(text)
    words = [t[0] for t in tokens]
    used = [False] * len(tokens)
    matches: list[Match] = []
    index = _phrase_index(vocabulary.entries)
    i = 0
    while i < len(tokens):
        for phrase_words, entry in index:
            n = len(phrase_words)
            if words[i : i + n] == phrase_words:
                start, end = tokens[i][1], tokens[i + n - 1][2]
                matches.append(
                    Match(
                        phrase=text[start:end],
                        start=start,
                        end=end,
                        concept=entry.concept,
                        definition=entry.definition,
                        sets=entry.sets.model_dump(exclude_none=True),
                    )
                )
                for k in range(i, i + n):
                    used[k] = True
                i += n
                break
        else:
            i += 1

    ignore = set(vocabulary.ignore)
    all_phrases = sorted({p for e in vocabulary.entries for p in e.phrases})
    unsupported: list[Unsupported] = []
    run: list[tuple[str, int, int]] = []

    def flush() -> None:
        if run:
            phrase = text[run[0][1] : run[-1][2]]
            suggestions = difflib.get_close_matches(phrase.lower(), all_phrases, n=3, cutoff=0.55)
            unsupported.append(Unsupported(phrase, run[0][1], run[-1][2], suggestions))
            run.clear()

    for (word, start, end), taken in zip(tokens, used, strict=True):
        if taken or word in ignore or len(word) < 3:
            flush()
            continue
        run.append((word, start, end))
    flush()

    return _interpret(text, matches, unsupported)


def _collect_parameters(result: ParseResult, matches: list[Match]) -> None:
    for m in matches:
        if "parameter" not in m.sets:
            continue
        name, value = m.sets["parameter"], m.sets.get("value")
        if name in result.parameters and result.parameters[name] != value:
            earlier = result.parameters[name]
            result.messages.append(
                f"'{name}' is set twice ({earlier} and {value}); the first is used."
            )
            continue
        result.parameters.setdefault(name, value)


def _first_arm(result: ParseResult, arms_in_order: list[str]) -> str:
    """Set the comparison parameter and return the arm the claim is about."""
    if result.template == "minor_piece_pair_substitution":
        compare = {
            frozenset({"BB", "NN"}): "BB_vs_NN",
            frozenset({"BB", "BN"}): "BB_vs_BN",
            frozenset({"BN", "NN"}): "BN_vs_NN",
        }.get(frozenset(arms_in_order[:2]), "BB_vs_NN")
        result.parameters["compare"] = compare
        return compare.split("_vs_")[0]
    if result.template == "knight_rim_relocation":
        return "RIM"
    return ""


def _interpret(text: str, matches: list[Match], unsupported: list[Unsupported]) -> ParseResult:
    templates = sorted({m.sets["template"] for m in matches if "template" in m.sets})
    result = ParseResult(
        text=text,
        template=None,
        parameters={},
        claim=None,
        concepts=matches,
        unsupported=unsupported,
    )
    if not templates:
        result.messages.append(
            "No template matches this question. Supported principles: the bishop pair versus two knights, "
            "and the knight on the rim. Rephrase using the vocabulary, or choose a template directly."
        )
    elif len(templates) > 1:
        result.messages.append(
            f"The question mentions concepts of several templates ({', '.join(templates)}); test them separately."
        )
    else:
        result.template = templates[0]
    _collect_parameters(result, matches)
    directions = [m.sets["direction"] for m in matches if "direction" in m.sets]
    arms_in_order: list[str] = []
    for m in matches:
        arm = m.sets.get("arm")
        if arm and arm not in arms_in_order and m.sets.get("template") == result.template:
            arms_in_order.append(arm)
    first = _first_arm(result, arms_in_order)
    if directions and result.template:
        direction = directions[0]
        # "Are two knights better than the bishop pair?" names the second arm first.
        if arms_in_order and arms_in_order[0] != first and direction in {"greater", "less"}:
            direction = "less" if direction == "greater" else "greater"
        result.parameters["direction"] = direction
        if len(set(directions)) > 1:
            result.messages.append(
                "The question contains words for more than one direction; the first is used."
            )
    if result.template:
        result.claim = {"direction": result.parameters.get("direction"), "first_arm": first}
    if unsupported:
        result.messages.append(
            "Some phrases are not in the vocabulary and were not used: "
            + ", ".join(f"'{u.phrase}'" for u in unsupported)
            + "."
        )
    return result

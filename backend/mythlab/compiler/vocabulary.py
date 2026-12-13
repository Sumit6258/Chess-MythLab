# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Loading and checking the Myth Compiler vocabulary (``vocabulary.yaml``)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

VOCABULARY_PATH = Path(__file__).parent / "vocabulary.yaml"


class Sets(BaseModel):
    model_config = ConfigDict(extra="forbid")

    template: str | None = None
    arm: str | None = None
    parameter: Literal["openness", "phase", "quiet", "queens"] | None = None
    value: Any = None
    direction: Literal["greater", "less", "two_sided"] | None = None


class Entry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    concept: str
    phrases: list[str] = Field(min_length=1)
    sets: Sets
    definition: str

    @model_validator(mode="after")
    def _normalise(self) -> Entry:
        self.phrases = [" ".join(p.lower().split()) for p in self.phrases]
        return self


class Vocabulary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: int
    entries: list[Entry]
    ignore: list[str]

    @model_validator(mode="after")
    def _unique(self) -> Vocabulary:
        seen: dict[str, str] = {}
        for entry in self.entries:
            for phrase in entry.phrases:
                if phrase in seen:
                    raise ValueError(
                        f"phrase '{phrase}' belongs to both {seen[phrase]} and {entry.concept}"
                    )
                seen[phrase] = entry.concept
        return self

    def public(self) -> dict[str, Any]:
        return self.model_dump(mode="json")


@lru_cache(maxsize=1)
def load_vocabulary() -> Vocabulary:
    return Vocabulary.model_validate(yaml.safe_load(VOCABULARY_PATH.read_text(encoding="utf-8")))

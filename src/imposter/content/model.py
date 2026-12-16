"""Immutable content model: categories, word entries and difficulty (spec §10.1)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from imposter.shared.text import match_key


class Difficulty(StrEnum):
    """Word difficulty. A missing difficulty means *unrated*."""

    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"


ALL_DIFFICULTIES: frozenset[Difficulty] = frozenset(Difficulty)
"""Selecting every level means "Any": no restriction, unrated words included."""


class Source(StrEnum):
    """Where a category came from."""

    BUNDLED = "bundled"
    USER = "user"


@dataclass(frozen=True, slots=True)
class WordEntry:
    """One word of a category, after validation.

    ``hints`` holds only *usable* hints and ``related`` only resolved, valid related-word IDs
    (same category, not the entry itself, different match key).
    """

    id: str
    category_id: str
    word: str
    difficulty: Difficulty | None = None
    hints: tuple[str, ...] = ()
    related: tuple[str, ...] = ()
    aliases: tuple[str, ...] = ()
    tags: tuple[str, ...] = ()

    @property
    def key(self) -> str:
        """The match key of the display word."""
        return match_key(self.word)

    @property
    def keys(self) -> frozenset[str]:
        """Match keys of the word and all aliases."""
        return frozenset({match_key(self.word), *(match_key(a) for a in self.aliases)})


@dataclass(frozen=True, slots=True)
class Category:
    """A category of words loaded from one content file."""

    id: str
    name: str
    words: tuple[WordEntry, ...]
    description: str = ""
    language: str = "en"
    source: Source = Source.BUNDLED
    origin: str = ""
    """Report label of the file the category came from, e.g. ``"bundled/animals.json"``."""


def matches_difficulty(entry: WordEntry, difficulties: frozenset[Difficulty]) -> bool:
    """Apply the difficulty filter (spec §10.1).

    With all three levels selected there is no restriction (unrated words included).
    With a strict subset, only rated words whose difficulty is in the subset pass.
    """
    if difficulties >= ALL_DIFFICULTIES:
        return True
    return entry.difficulty is not None and entry.difficulty in difficulties

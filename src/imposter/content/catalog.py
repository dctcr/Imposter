"""The content catalog: immutable lookup over loaded categories and words (spec §7).

The catalog knows nothing about rounds, modes or history. Mode-specific eligibility is
passed in as a predicate over entries; the difficulty filter is a content concept.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable

from imposter.content.model import Category, Difficulty, WordEntry, matches_difficulty
from imposter.shared.errors import ContentError
from imposter.shared.text import match_key

type EligibilityRule = Callable[[WordEntry], bool]
"""Mode-specific word eligibility (spec §10.1), e.g. "has at least one usable hint"."""


def any_entry(entry: WordEntry) -> bool:
    """Eligibility rule that accepts every valid entry."""
    return True


class ContentCatalog:
    """Categories and words by ID, normalized lookup and eligibility queries."""

    def __init__(self, categories: Iterable[Category] = ()) -> None:
        self._categories: tuple[Category, ...] = tuple(categories)
        self._by_id: dict[str, Category] = {}
        self._entries: dict[str, WordEntry] = {}
        self._by_key: dict[str, list[WordEntry]] = {}
        for category in self._categories:
            if category.id in self._by_id:
                raise ContentError(f"duplicate category id {category.id!r}")
            self._by_id[category.id] = category
            for entry in category.words:
                if entry.id in self._entries:
                    raise ContentError(f"duplicate word id {entry.id!r}")
                self._entries[entry.id] = entry
                for key in sorted(entry.keys):
                    self._by_key.setdefault(key, []).append(entry)

    # ------------------------------------------------------------------ categories
    @property
    def categories(self) -> tuple[Category, ...]:
        """All categories in load order (bundled first)."""
        return self._categories

    @property
    def category_ids(self) -> tuple[str, ...]:
        """All category IDs in load order."""
        return tuple(c.id for c in self._categories)

    def has_category(self, category_id: str) -> bool:
        """Whether a category with this ID is loaded."""
        return category_id in self._by_id

    def get_category(self, category_id: str) -> Category | None:
        """Return the category, or ``None`` if it is not loaded."""
        return self._by_id.get(category_id)

    def category(self, category_id: str) -> Category:
        """Return the category; raise :class:`ContentError` if it is not loaded."""
        try:
            return self._by_id[category_id]
        except KeyError:
            raise ContentError(f"unknown category {category_id!r}") from None

    # ------------------------------------------------------------------ words
    @property
    def is_empty(self) -> bool:
        """Whether no category is loaded."""
        return not self._categories

    @property
    def word_count(self) -> int:
        """Total number of loaded words."""
        return len(self._entries)

    def get_entry(self, word_id: str) -> WordEntry | None:
        """Return the entry, or ``None`` if it is not loaded."""
        return self._entries.get(word_id)

    def entry(self, word_id: str) -> WordEntry:
        """Return the entry; raise :class:`ContentError` if it is not loaded."""
        try:
            return self._entries[word_id]
        except KeyError:
            raise ContentError("unknown word id") from None

    def lookup(self, text: str) -> tuple[WordEntry, ...]:
        """Entries whose word or an alias has the same match key as ``text``.

        Searches every loaded category. Results are in load order, then by ID.
        """
        key = match_key(text)
        if not key:
            return ()
        order = {c.id: i for i, c in enumerate(self._categories)}
        found = {e.id: e for e in self._by_key.get(key, [])}
        return tuple(sorted(found.values(), key=lambda e: (order[e.category_id], e.id)))

    def related_entries(self, entry: WordEntry) -> tuple[WordEntry, ...]:
        """The resolved related entries of ``entry`` (forward references only)."""
        return tuple(self._entries[ref] for ref in entry.related if ref in self._entries)

    # ------------------------------------------------------------------ eligibility
    def eligible_ids(
        self,
        category_id: str,
        difficulties: frozenset[Difficulty],
        rule: EligibilityRule = any_entry,
    ) -> tuple[str, ...]:
        """Sorted IDs of the words in a category that pass the filter and the mode rule."""
        category = self._by_id.get(category_id)
        if category is None:
            return ()
        return tuple(
            sorted(e.id for e in category.words if matches_difficulty(e, difficulties) and rule(e))
        )

    def unrated_count(self, category_id: str, rule: EligibilityRule = any_entry) -> int:
        """How many unrated words in a category satisfy the mode rule."""
        category = self._by_id.get(category_id)
        if category is None:
            return 0
        return sum(1 for e in category.words if e.difficulty is None and rule(e))

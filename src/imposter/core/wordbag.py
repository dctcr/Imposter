"""Word selection and repetition prevention (spec §12, D-18, D-19, D-20).

Each category keeps an ordered list of exposed word IDs (most recent last). A draw takes an
unused word from the category's eligible pool; an exhausted pool is reset *only for the
words in that pool*, keeping the few most recent exposures so they are not drawn first in
the next cycle. Every draw samples from a sorted, non-empty sequence: no retry loops, and no
dependence on set iteration order.
"""

from __future__ import annotations

import random
from collections.abc import Callable, Mapping, Sequence

from imposter.core.config import CategoryWeighting
from imposter.core.rules import POOL_RESET_CARRY_OVER


class WordHistory:
    """Per-category used-word lists (persisted as ``word_bags``)."""

    def __init__(self, bags: Mapping[str, Sequence[str]] | None = None) -> None:
        self._bags: dict[str, list[str]] = {}
        for category_id, used in (bags or {}).items():
            unique = list(dict.fromkeys(used))
            if unique:
                self._bags[category_id] = unique

    def used(self, category_id: str) -> tuple[str, ...]:
        """Exposed word IDs of a category, oldest first."""
        return tuple(self._bags.get(category_id, ()))

    @property
    def bags(self) -> dict[str, tuple[str, ...]]:
        """A copy of every non-empty bag, by category ID (sorted)."""
        return {c: tuple(u) for c, u in sorted(self._bags.items()) if u}

    def set_used(self, category_id: str, used: Sequence[str]) -> None:
        """Replace a category's used list (applies a pool-scoped reset)."""
        unique = list(dict.fromkeys(used))
        if unique:
            self._bags[category_id] = unique
        else:
            self._bags.pop(category_id, None)

    def mark_exposed(self, category_id: str, word_id: str) -> None:
        """Move ``word_id`` to the end of the category's list, appending if absent."""
        bag = self._bags.setdefault(category_id, [])
        if word_id in bag:
            bag.remove(word_id)
        bag.append(word_id)

    def clear(self) -> None:
        """Forget every exposure (Settings → reset word history)."""
        self._bags.clear()

    def prune(self, is_known: Callable[[str, str], bool]) -> int:
        """Drop IDs for which ``is_known(category_id, word_id)`` is false; return the count."""
        removed = 0
        for category_id in list(self._bags):
            kept = [w for w in self._bags[category_id] if is_known(category_id, w)]
            removed += len(self._bags[category_id]) - len(kept)
            self.set_used(category_id, kept)
        return removed


def choose_category(
    pools: Sequence[tuple[str, int]], weighting: CategoryWeighting, rng: random.Random
) -> str:
    """Choose the category of a database round among those with a non-empty pool.

    Args:
        pools: ``(category_id, eligible pool size)`` pairs in catalog order.
        weighting: Equal per category, or proportional to pool size.
        rng: The session RNG.

    Raises:
        ValueError: If no pool is non-empty (callers validate first: C02).
    """
    active = [(cid, size) for cid, size in pools if size > 0]
    if not active:
        raise ValueError("no active category")
    if weighting is CategoryWeighting.EQUAL_CATEGORY:
        return rng.choice(active)[0]
    total = sum(size for _, size in active)
    target = rng.random() * total
    cumulative = 0
    for category_id, size in active:
        cumulative += size
        if cumulative > target:
            return category_id
    return active[-1][0]


def draw_word(
    pool: Sequence[str], used: Sequence[str], rng: random.Random
) -> tuple[str, tuple[str, ...]]:
    """Draw a word from an eligible pool, resetting the pool's history when exhausted.

    Returns the drawn word ID and the category's used list *after any reset* (the draw
    itself is not marked: words are marked exposed when the round closes or is canceled).

    Raises:
        ValueError: If the pool is empty.
    """
    eligible = set(pool)
    if not eligible:
        raise ValueError("empty pool")
    new_used = tuple(used)
    available = eligible.difference(new_used)
    if not available:
        carry_over = min(POOL_RESET_CARRY_OVER, len(eligible) - 1)
        in_pool = [w for w in used if w in eligible]
        keep = in_pool[-carry_over:] if carry_over > 0 else []
        new_used = tuple([w for w in used if w not in eligible] + keep)
        available = eligible.difference(new_used)
    return rng.choice(sorted(available)), new_used


def choose_alternate(related: Sequence[str], used: Sequence[str], rng: random.Random) -> str:
    """Pick the Hidden-mode alternate: an unused related word if any, else any related word.

    Raises:
        ValueError: If there is no related word.
    """
    candidates = sorted(set(related))
    if not candidates:
        raise ValueError("no related word")
    used_set = set(used)
    unused = [r for r in candidates if r not in used_set]
    return rng.choice(unused or candidates)


def choose_hint(hints: Sequence[str], rng: random.Random) -> str:
    """Pick the round's hint uniformly among the usable hints (spec §12.6).

    Raises:
        ValueError: If there is no hint.
    """
    if not hints:
        raise ValueError("no hint")
    return rng.choice(list(hints))

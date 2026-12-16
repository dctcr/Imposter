from __future__ import annotations

import pytest

from imposter.content.catalog import ContentCatalog
from imposter.content.model import ALL_DIFFICULTIES, Difficulty, WordEntry
from imposter.shared.errors import ContentError


def has_hints(entry: WordEntry) -> bool:
    return bool(entry.hints)


def has_related(entry: WordEntry) -> bool:
    return bool(entry.related)


def test_lookup_matches_words_and_aliases(valid_catalog: ContentCatalog) -> None:
    assert [e.id for e in valid_catalog.lookup("APPLE!")] == ["fruit_apple"]
    assert [e.id for e in valid_catalog.lookup(" pomme ")] == ["fruit_apple"]
    assert valid_catalog.lookup("banana") == ()
    assert valid_catalog.lookup("???") == ()


def test_entry_and_category_access(valid_catalog: ContentCatalog) -> None:
    assert valid_catalog.entry("tools_saw").word == "Saw"
    assert valid_catalog.get_entry("nope") is None
    assert valid_catalog.category("tools").name == "Tools"
    assert valid_catalog.get_category("nope") is None
    with pytest.raises(ContentError):
        valid_catalog.entry("nope")
    with pytest.raises(ContentError):
        valid_catalog.category("nope")


def test_related_entries(valid_catalog: ContentCatalog) -> None:
    apple = valid_catalog.entry("fruit_apple")
    assert [e.id for e in valid_catalog.related_entries(apple)] == ["fruit_pear", "fruit_cherry"]


def test_difficulty_filter_and_unrated(valid_catalog: ContentCatalog) -> None:
    every = valid_catalog.eligible_ids("fruit", ALL_DIFFICULTIES)
    assert len(every) == 6 and "fruit_mango" in every
    easy = valid_catalog.eligible_ids("fruit", frozenset({Difficulty.EASY}))
    assert easy == ("fruit_apple", "fruit_pear")
    no_hard = valid_catalog.eligible_ids("fruit", frozenset({Difficulty.EASY, Difficulty.MEDIUM}))
    assert "fruit_mango" not in no_hard and "fruit_plum" not in no_hard
    assert valid_catalog.unrated_count("fruit") == 1
    assert valid_catalog.eligible_ids("nope", ALL_DIFFICULTIES) == ()


def test_mode_rules(valid_catalog: ContentCatalog) -> None:
    assert len(valid_catalog.eligible_ids("tools", ALL_DIFFICULTIES, has_hints)) == 4
    assert len(valid_catalog.eligible_ids("tools", ALL_DIFFICULTIES, has_related)) == 4


def test_catalog_rejects_duplicates() -> None:
    from imposter.content.model import Category

    entry = WordEntry(id="a_x", category_id="a", word="X")
    with pytest.raises(ContentError):
        ContentCatalog([Category("a", "A", (entry,)), Category("a", "A2", ())])
    with pytest.raises(ContentError):
        ContentCatalog([Category("a", "A", (entry,)), Category("b", "B", (entry,))])

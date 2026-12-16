from __future__ import annotations

from imposter.content.model import Category, WordEntry
from imposter.content.validate import cross_validate


def _entry(entry_id: str, word: str, category: str, **kw: object) -> WordEntry:
    return WordEntry(id=entry_id, category_id=category, word=word, **kw)  # type: ignore[arg-type]


def test_r05_related_word_with_same_match_key_is_dropped() -> None:
    # Parsed files cannot produce this (E06 skips the colliding entry first), but catalogs
    # built in code can, so the validator keeps the check as defense in depth.
    category = Category(
        id="c",
        name="C",
        origin="code",
        words=(
            _entry("c_spider_man", "Spider-Man", "c", related=("c_spiderman",), hints=("Web",)),
            _entry("c_spiderman", "Spiderman", "c", related=("c_spider_man",), hints=("Mask",)),
        ),
    )
    result = cross_validate([category])
    codes = sorted(i.code for i in result.issues)
    assert codes == ["R05", "R05", "R06", "R06"]
    assert all(w.related == () for w in result.categories[0].words)


def test_cross_file_duplicate_word_id_skips_later_entry() -> None:
    first = Category(
        id="e02",
        name="A",
        origin="a.json",
        words=(_entry("e02_more_alpha", "Alpha", "e02"), _entry("e02_beta", "Beta", "e02")),
    )
    second = Category(
        id="e02_more",
        name="B",
        origin="b.json",
        words=(
            _entry("e02_more_alpha", "Alpha", "e02_more"),
            _entry("e02_more_gamma", "Gamma", "e02_more"),
        ),
    )
    result = cross_validate([first, second])
    e02 = [i for i in result.issues if i.code == "E02"]
    assert len(e02) == 1 and e02[0].location == "b.json#e02_more_alpha"
    assert [w.id for w in result.categories[1].words] == ["e02_more_gamma"]


def test_category_emptied_by_duplicates_is_skipped() -> None:
    first = Category(id="a", name="A", origin="a.json", words=(_entry("a_x", "X1", "a"),))
    second = Category(id="b", name="B", origin="b.json", words=(_entry("a_x", "X2", "b"),))
    result = cross_validate([first, second])
    assert [c.id for c in result.categories] == ["a"]
    assert {i.code for i in result.issues} >= {"E02", "F08"}


def test_inputs_are_not_mutated() -> None:
    entry = _entry("a_x", "X1", "a", related=("a_missing",))
    category = Category(id="a", name="A", origin="a.json", words=(entry,))
    result = cross_validate([category])
    assert category.words[0].related == ("a_missing",)
    assert result.categories[0].words[0].related == ()

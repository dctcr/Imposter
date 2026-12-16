"""The bundled content passes strict validation (AC-07) and matches the audit (Appendix B)."""

from __future__ import annotations

from collections import Counter

from imposter.content.load import bundled_root, load_content
from imposter.content.model import ALL_DIFFICULTIES, Difficulty
from imposter.shared.issues import Severity


def test_bundled_content_passes_strict_validation() -> None:
    result = load_content([bundled_root()], strict=True)
    assert not result.report.has_errors, [i for i in result.report.issues if i.is_error]
    assert result.catalog.category_ids == ("animals", "food", "marvel", "objects")
    assert result.catalog.word_count == 602


def test_bundled_category_names_and_counts() -> None:
    catalog = load_content([bundled_root()]).catalog
    names = {c.id: c.name for c in catalog.categories}
    assert names == {
        "animals": "Animals",
        "food": "Food",
        "marvel": "Marvel Characters",
        "objects": "Objects",
    }
    counts = {c.id: len(c.words) for c in catalog.categories}
    assert counts == {"animals": 152, "food": 150, "marvel": 150, "objects": 150}
    animals = catalog.category("animals").words
    assert Counter(e.difficulty for e in animals) == {
        Difficulty.EASY: 91,
        Difficulty.MEDIUM: 41,
        Difficulty.HARD: 20,
    }


def test_every_bundled_word_is_eligible_in_every_mode() -> None:
    catalog = load_content([bundled_root()]).catalog
    for category in catalog.categories:
        all_ids = catalog.eligible_ids(category.id, ALL_DIFFICULTIES)
        assert len(all_ids) == len(category.words)
        assert all(catalog.entry(i).hints for i in all_ids)
        assert all(catalog.entry(i).related for i in all_ids)


def test_dodo_reference_fixed() -> None:
    catalog = load_content([bundled_root()]).catalog
    assert catalog.entry("animals_dodo_bird").related == ("animals_chicken", "animals_ostrich")


def test_known_quality_findings() -> None:
    report = load_content([bundled_root()], strict=True).report
    by_code = Counter(i.code for i in report.issues)
    # The eight hint leaks of spec Appendix B were fixed in the post-MVP audit (G-1).
    assert by_code["H04"] == 0
    assert report.counts().get(Severity.WARNING, 0) == 0
    assert by_code["H07"] == 10
    assert by_code["R07"] == 28
    assert set(by_code) <= {"H04", "H07", "R07", "E07"}

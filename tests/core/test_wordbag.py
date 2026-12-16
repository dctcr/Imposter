from __future__ import annotations

import itertools
import random
from collections import Counter

import pytest

from imposter.core.config import CategoryWeighting
from imposter.core.wordbag import (
    WordHistory,
    choose_alternate,
    choose_category,
    choose_hint,
    draw_word,
)
from tests.stats_helpers import chi2_gof_p


def test_history_marks_move_to_end_and_dedupe() -> None:
    history = WordHistory({"a": ["x", "y", "x"], "empty": []})
    assert history.used("a") == ("x", "y")
    assert "empty" not in history.bags
    history.mark_exposed("a", "x")
    assert history.used("a") == ("y", "x")
    history.mark_exposed("b", "z")
    assert history.bags == {"a": ("y", "x"), "b": ("z",)}
    history.set_used("a", [])
    assert "a" not in history.bags
    history.clear()
    assert history.bags == {}


def test_prune_unknown_ids() -> None:
    history = WordHistory({"a": ["a_1", "gone"], "gone": ["gone_1"]})
    removed = history.prune(lambda cat, word: cat == "a" and word.startswith("a_"))
    assert removed == 2
    assert history.bags == {"a": ("a_1",)}


# ---------------------------------------------------------------- RNG-free golden vectors
@pytest.mark.parametrize(
    ("pool", "used", "used_after", "available"),
    [
        (
            ["a", "b", "c", "d", "e"],
            ["x", "a", "b", "c", "d", "e"],
            ("x", "c", "d", "e"),
            {"a", "b"},
        ),
        (["a", "b", "c"], ["c", "a", "b"], ("a", "b"), {"c"}),
        (["a", "b"], ["b", "a"], ("a",), {"b"}),
        (["a"], ["q", "a"], ("q",), {"a"}),
        (["a", "b", "c"], ["a"], ("a",), {"b", "c"}),
    ],
)
def test_pool_reset_golden_vectors(
    pool: list[str], used: list[str], used_after: tuple[str, ...], available: set[str]
) -> None:
    drawn = set()
    for seed in range(40):
        word, after = draw_word(pool, used, random.Random(seed))
        assert after == used_after
        drawn.add(word)
    assert drawn == available


def test_draw_rejects_empty_pool() -> None:
    with pytest.raises(ValueError):
        draw_word([], [], random.Random(0))


def _draw_and_mark(pool: list[str], history: WordHistory, cat: str, rng: random.Random) -> str:
    word, after = draw_word(pool, history.used(cat), rng)
    history.set_used(cat, after)
    history.mark_exposed(cat, word)
    return word


def test_permutation_property_over_seeds() -> None:
    pool = [f"w{i}" for i in range(7)]
    for seed in range(500):
        rng = random.Random(seed)
        history = WordHistory()
        first = [_draw_and_mark(pool, history, "c", rng) for _ in range(len(pool))]
        assert sorted(first) == pool
        second = [_draw_and_mark(pool, history, "c", rng) for _ in range(len(pool) - 3)]
        assert len(set(second)) == len(second)
        assert not set(second) & set(first[-3:])  # carry-over words are not drawn first


def test_cycle_boundary_never_repeats_last_exposure() -> None:
    for size in range(2, 6):
        pool = [f"w{i}" for i in range(size)]
        for seed in range(300):
            rng = random.Random(seed)
            history = WordHistory()
            words = [_draw_and_mark(pool, history, "c", rng) for _ in range(size * 4)]
            assert all(a != b for a, b in itertools.pairwise(words))


def test_mid_cycle_filter_and_toggle_changes() -> None:
    universe = {c: [f"{c}_{i}" for i in range(12)] for c in ("a", "b", "c")}
    rng = random.Random(2024)
    history = WordHistory()
    for _ in range(3000):
        enabled = [c for c in universe if rng.random() < 0.7] or ["a"]
        pools = {
            c: sorted(w for w in universe[c] if rng.random() < 0.6) or [universe[c][0]]
            for c in enabled
        }
        weighting = rng.choice(list(CategoryWeighting))
        cat = choose_category([(c, len(p)) for c, p in pools.items()], weighting, rng)
        assert cat in pools
        unused_before = set(pools[cat]) - set(history.used(cat))
        word = _draw_and_mark(pools[cat], history, cat, rng)
        assert word in pools[cat]
        if unused_before:
            assert word in unused_before


def test_category_weighting_frequencies() -> None:
    pools = [("small", 2), ("large", 8), ("empty", 0)]
    rng = random.Random(77)
    equal_category = Counter(
        choose_category(pools, CategoryWeighting.EQUAL_CATEGORY, rng) for _ in range(20_000)
    )
    assert chi2_gof_p(equal_category, {"small": 0.5, "large": 0.5}) > 0.001
    equal_word = Counter(
        choose_category(pools, CategoryWeighting.EQUAL_WORD, rng) for _ in range(20_000)
    )
    assert chi2_gof_p(equal_word, {"small": 0.2, "large": 0.8}) > 0.001
    with pytest.raises(ValueError):
        choose_category([("empty", 0)], CategoryWeighting.EQUAL_WORD, rng)


def test_long_run_equal_word_frequencies() -> None:
    pools = {"a": [f"a{i}" for i in range(3)], "b": [f"b{i}" for i in range(9)]}
    rng = random.Random(5)
    history = WordHistory()
    counts: Counter[str] = Counter()
    for _ in range(12_000):
        cat = choose_category(
            [(c, len(p)) for c, p in pools.items()], CategoryWeighting.EQUAL_WORD, rng
        )
        counts[_draw_and_mark(pools[cat], history, cat, rng)] += 1
    every = [w for p in pools.values() for w in p]
    assert chi2_gof_p(counts, dict.fromkeys(every, 1 / len(every))) > 0.001


def test_alternate_prefers_unused_and_falls_back() -> None:
    rng = random.Random(3)
    picks = {choose_alternate(["r1", "r2", "r3"], ["r1", "r3"], rng) for _ in range(50)}
    assert picks == {"r2"}
    picks = {choose_alternate(["r1", "r2"], ["r1", "r2"], rng) for _ in range(50)}
    assert picks == {"r1", "r2"}
    with pytest.raises(ValueError):
        choose_alternate([], [], rng)


def test_hint_choice_is_uniform() -> None:
    rng = random.Random(8)
    counts = Counter(choose_hint(("x", "y", "z"), rng) for _ in range(9000))
    assert chi2_gof_p(counts, dict.fromkeys("xyz", 1 / 3)) > 0.001
    with pytest.raises(ValueError):
        choose_hint((), rng)

from __future__ import annotations

import random
from collections import Counter

import pytest

from imposter.core.config import BALANCED_PARAMS, SelectionParams
from imposter.core.selection import (
    RoundRecord,
    SelectionHistory,
    compute_weights,
    select_imposters,
    share_factor,
    weighted_sample,
)
from tests.stats_helpers import chi2_gof_p, successive_subset_probabilities

GROUP = ["a", "b", "c", "d", "e"]


def record(index: int, imposters: list[str], participants: list[str] = GROUP) -> RoundRecord:
    return RoundRecord(
        f"r{index}", "2026-12-15T20:00:00Z", "classic", tuple(participants), tuple(imposters)
    )


def test_worked_example_11_6() -> None:
    # oldest first: C at age 2, A at age 1, C at age 0
    history = [record(0, ["c"]), record(1, ["a"]), record(2, ["c"])]
    weights = compute_weights(GROUP, history, BALANCED_PARAMS)
    assert weights["a"] == pytest.approx(0.70, abs=1e-12)
    assert weights["c"] == pytest.approx(0.32, abs=1e-12)
    assert weights["b"] == weights["d"] == weights["e"] == 1.0
    total = sum(weights.values())
    assert total == pytest.approx(4.02, abs=1e-12)
    assert weights["a"] / total == pytest.approx(0.174, abs=5e-4)
    assert weights["c"] / total == pytest.approx(0.080, abs=5e-4)
    with_f = compute_weights([*GROUP, "f"], history, BALANCED_PARAMS)
    assert with_f["f"] == pytest.approx(0.804, abs=1e-12)
    assert with_f["f"] / sum(with_f.values()) == pytest.approx(1 / 6, abs=1e-12)


@pytest.mark.parametrize(
    ("n", "k", "expected"),
    [(5, 2, 0.75), (7, 3, 2 / 3), (9, 1, 1.0), (20, 9, (11 / 20) / (19 / 20))],
)
def test_share_factor(n: int, k: int, expected: float) -> None:
    assert share_factor(n, k) == pytest.approx(expected, abs=1e-12)


def test_recovery_and_floor() -> None:
    expected = [0.50, 0.70, 0.82, 0.892, 0.9352, 0.96112, 0.976672]
    for age, value in enumerate(expected):
        later = [record(i, ["b"], ["b", "c", "d"]) for i in range(1, age + 1)]
        history = [record(0, ["a"]), *later]
        assert compute_weights(GROUP, history, BALANCED_PARAMS)["a"] == pytest.approx(value)
    two = compute_weights(GROUP, [record(0, ["a"]), record(1, ["a"])], BALANCED_PARAMS)
    assert two["a"] == pytest.approx(0.20)
    three = compute_weights(GROUP, [record(i, ["a"]) for i in range(3)], BALANCED_PARAMS)
    assert three["a"] == pytest.approx(0.15)


def test_multi_imposter_rounds_scale_penalty() -> None:
    weights = compute_weights(GROUP, [record(0, ["a", "b"])], BALANCED_PARAMS)
    assert weights["a"] == weights["b"] == pytest.approx(1 - 0.5 * 0.75)


def test_all_new_group_and_random_strategy() -> None:
    assert compute_weights(GROUP, [], BALANCED_PARAMS) == dict.fromkeys(GROUP, 1.0)
    assert compute_weights(GROUP, [record(0, ["a"])], None) == dict.fromkeys(GROUP, 1.0)


def test_newcomer_gets_exactly_one_over_n() -> None:
    rng = random.Random(7)
    for _ in range(200):
        history = SelectionHistory()
        for i in range(rng.randint(1, 25)):
            history.append(record(i, [rng.choice(GROUP)]))
        weights = compute_weights([*GROUP, "new"], history.records, BALANCED_PARAMS)
        assert weights["new"] / sum(weights.values()) == pytest.approx(1 / 6, abs=1e-12)


def test_returning_after_window_is_new_again() -> None:
    history = SelectionHistory([record(0, ["a"])])
    for i in range(1, 21):
        history.append(record(i, ["b"], ["b", "c", "d"]))
    assert not any("a" in r.participants for r in history.records)
    weights = compute_weights(["a", "b", "c", "d"], history.records, BALANCED_PARAMS)
    assert weights["a"] == pytest.approx((weights["b"] + weights["c"] + weights["d"]) / 3)


def test_order_and_name_independence() -> None:
    history = SelectionHistory([record(0, ["c"]), record(1, ["a"])])
    baseline = select_imposters(GROUP, 2, history, BALANCED_PARAMS, random.Random(3))
    for permutation in (list(reversed(GROUP)), ["c", "e", "a", "d", "b"]):
        again = select_imposters(permutation, 2, history, BALANCED_PARAMS, random.Random(3))
        assert again == baseline


def test_input_validation() -> None:
    history = SelectionHistory()
    rng = random.Random(1)
    with pytest.raises(ValueError):
        select_imposters([], 1, history, BALANCED_PARAMS, rng)
    with pytest.raises(ValueError):
        select_imposters(GROUP, 5, history, BALANCED_PARAMS, rng)
    with pytest.raises(ValueError):
        select_imposters(GROUP, 0, history, BALANCED_PARAMS, rng)
    with pytest.raises(ValueError):
        select_imposters(["a", "a", "b"], 1, history, BALANCED_PARAMS, rng)
    with pytest.raises(ValueError):
        weighted_sample({"a": 1.0, "b": 0.0}, 1, rng)


def test_history_is_bounded_and_idempotent() -> None:
    history = SelectionHistory()
    assert history.append(record(0, ["a"]))
    assert not history.append(record(0, ["b"]))
    for i in range(1, 30):
        history.append(record(i, ["a"]))
    assert len(history) == 20
    assert history.records[0].round_id == "r10" and history.records[-1].round_id == "r29"
    history.clear()
    assert len(history) == 0


@pytest.mark.parametrize(
    ("participants", "imposters", "valid"),
    [
        (("a", "b", "c"), ("a",), True),
        (("a", "b", "c"), ("a", "b", "c"), False),
        (("a", "b", "c"), ("z",), False),
        (("a", "a", "b"), ("a",), False),
        (("a", "b", "c"), (), False),
    ],
)
def test_record_validity(
    participants: tuple[str, ...], imposters: tuple[str, ...], valid: bool
) -> None:
    assert RoundRecord("r", "", "classic", participants, imposters).is_valid() is valid


@pytest.mark.parametrize(("n", "k"), [(3, 1), (4, 1), (6, 1), (4, 2), (6, 2)])
def test_sampler_matches_exact_successive_sampling(n: int, k: int) -> None:
    weights = dict(zip("abcdef"[:n], [1.0, 0.5, 0.15, 0.8, 1.0, 0.3][:n], strict=True))
    exact = successive_subset_probabilities(weights, k)
    rng = random.Random(1000 + 10 * n + k)
    observed = Counter(frozenset(weighted_sample(weights, k, rng)) for _ in range(20_000))
    assert chi2_gof_p(observed, exact) > 0.001


@pytest.mark.parametrize(("n", "k"), [(3, 1), (4, 1), (5, 2), (6, 2), (7, 3)])
def test_random_strategy_is_uniform(n: int, k: int) -> None:
    group = [f"p{i}" for i in range(n)]
    history = SelectionHistory()
    rng = random.Random(500 + n * 10 + k)
    observed: Counter[frozenset[str]] = Counter()
    for i in range(20_000):
        chosen = select_imposters(group, k, history, None, rng)
        observed[frozenset(chosen)] += 1
        history.append(RoundRecord(f"r{i}", "", "classic", tuple(group), tuple(chosen)))
    uniform = successive_subset_probabilities(dict.fromkeys(group, 1.0), k)
    assert chi2_gof_p(observed, uniform) > 0.001


def test_group_churn_keeps_invariants() -> None:
    rng = random.Random(99)
    pool = [f"p{i:02d}" for i in range(14)]
    present = set(pool[:6])
    history = SelectionHistory()
    params = SelectionParams(penalty=0.7, decay=0.9, min_weight=0.1)
    for i in range(600):
        if rng.random() < 0.3:
            present.symmetric_difference_update({rng.choice(pool)})
        while len(present) < 3:
            present.add(rng.choice(pool))
        group = sorted(present)
        k = rng.randint(1, (len(group) - 1) // 2)
        weights = compute_weights(group, history.records, params)
        assert all(params.min_weight <= w <= 1.0 for w in weights.values())
        chosen = select_imposters(group, k, history, params, rng)
        assert len(set(chosen)) == k and set(chosen) <= present
        history.append(RoundRecord(f"r{i}", "", "classic", tuple(group), tuple(sorted(chosen))))
        assert len(history) <= 20 and all(r.is_valid() for r in history.records)

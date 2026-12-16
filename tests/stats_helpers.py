"""Statistics helpers for tests (stdlib only)."""

from __future__ import annotations

import itertools
from collections import Counter
from collections.abc import Hashable, Mapping, Sequence

from simulate_selection import chi2_sf

__all__ = ["chi2_gof_p", "chi2_sf", "successive_subset_probabilities"]


def chi2_gof_p(observed: Mapping[Hashable, int], expected_prob: Mapping[Hashable, float]) -> float:
    """p-value of a chi-square goodness-of-fit test."""
    total = sum(observed.values())
    stat = 0.0
    for key, prob in expected_prob.items():
        expected = total * prob
        stat += (observed.get(key, 0) - expected) ** 2 / expected
    assert set(observed) <= set(expected_prob), "observed outcome with zero probability"
    return chi2_sf(stat, len(expected_prob) - 1)


def successive_subset_probabilities(
    weights: Mapping[str, float], k: int
) -> dict[frozenset[str], float]:
    """Exact probability of each unordered k-subset under successive weighted sampling."""
    result: Counter[frozenset[str]] = Counter()
    players: Sequence[str] = sorted(weights)
    for order in itertools.permutations(players, k):
        remaining = sum(weights.values())
        prob = 1.0
        for player in order:
            prob *= weights[player] / remaining
            remaining -= weights[player]
        result[frozenset(order)] += prob
    return dict(result)

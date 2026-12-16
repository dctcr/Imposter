"""Balanced imposter selection over long runs (spec §11.9 "Balanced behavior", Appendix C).

3,000 rounds × 3 seeds per configuration, measured with the same code as
``tools/simulate_selection.py`` (the real ``compute_weights`` and ``weighted_sample``).
Seeds are fixed, so the suite is deterministic; thresholds leave margin over Appendix C.
"""

from __future__ import annotations

import pytest

from simulate_selection import Metrics, aggregate, simulate

pytestmark = pytest.mark.slow

ROUNDS = 3_000
SEEDS = (11, 22, 33)
CONFIGS = [(3, 1), (4, 1), (5, 1), (6, 1), (8, 1), (10, 1), (5, 2), (8, 2), (7, 3)]


def run(players: int, imposters: int, *, balanced: bool) -> tuple[Metrics, list[Metrics]]:
    params = {} if balanced else {"params": None}
    runs = [simulate(players, imposters, ROUNDS, seed, **params) for seed in SEEDS]
    return aggregate(runs), runs


@pytest.mark.parametrize(("players", "imposters"), CONFIGS)
def test_balanced_selection_meets_the_targets(players: int, imposters: int) -> None:
    balanced, runs = run(players, imposters, balanced=True)
    uniform, _ = run(players, imposters, balanced=False)
    repeat_limit = 0.65 if imposters == 1 else 0.90
    assert balanced.repeat_ratio <= repeat_limit, balanced
    assert balanced.guessability <= 1.50, balanced
    # Long-run shares stay equal: every seed's per-player totals pass χ² (p > 0.001).
    assert min(r.chi2_p for r in runs) > 0.001, [r.counts for r in runs]
    assert sum(balanced.counts) == ROUNDS * len(SEEDS) * imposters
    # Rotation is visibly better than chance in small groups and never worse anywhere.
    if players <= 6:
        assert balanced.spread <= 0.90 * uniform.spread, (balanced.spread, uniform.spread)
    assert balanced.spread <= uniform.spread, (balanced.spread, uniform.spread)


def test_random_strategy_is_the_reference() -> None:
    """Sanity check of the metrics: chance-level repeats and guessability for Random."""
    uniform, _ = run(5, 1, balanced=False)
    assert uniform.repeat_ratio == pytest.approx(1.0, abs=0.08)
    assert uniform.guessability == pytest.approx(1.0, abs=0.05)

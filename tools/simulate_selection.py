"""Simulate imposter selection and report fairness metrics (spec §11.9, Appendix C).

Runs the real selection code (``imposter.core.selection``) for a stable group of N players
with k imposters per round and reports:

* **repeat ratio** - P(imposter again in round t+1 | imposter in round t) / (k/N);
* **guessability** - expected hits when guessing the k highest-weight players (ties split
  evenly), divided by the k·k/N hits expected by chance;
* **spread** - mean over consecutive 20-round blocks of the standard deviation of
  per-player imposter counts;
* **chi2_p** - p-value of a chi-square test of equal long-run shares.

Usage::

    python tools/simulate_selection.py [--rounds 1500] [--seeds 4] [--strategy balanced]
"""

from __future__ import annotations

import argparse
import math
import random
import statistics
from collections.abc import Sequence
from dataclasses import dataclass

from imposter.core.config import BALANCED_PARAMS, SelectionParams
from imposter.core.selection import (
    RoundRecord,
    SelectionHistory,
    compute_weights,
    weighted_sample,
)
from imposter.shared.ids import SequentialIds

DEFAULT_CONFIGS = ((3, 1), (4, 1), (5, 1), (6, 1), (8, 1), (10, 1), (5, 2), (8, 2), (7, 3))


@dataclass(frozen=True, slots=True)
class Metrics:
    """Selection-quality metrics for one simulated configuration."""

    players: int
    imposters: int
    rounds: int
    repeat_ratio: float
    guessability: float
    spread: float
    chi2_p: float
    counts: tuple[int, ...]


def chi2_sf(statistic: float, dof: int) -> float:
    """Survival function of the chi-square distribution (regularized upper gamma Q)."""
    if statistic <= 0:
        return 1.0
    a, x = dof / 2.0, statistic / 2.0
    log_prefix = -x + a * math.log(x) - math.lgamma(a)
    if x < a + 1.0:  # series for the lower function P, then Q = 1 - P
        term = total = 1.0 / a
        n = a
        for _ in range(100_000):
            n += 1.0
            term *= x / n
            total += term
            if abs(term) < abs(total) * 1e-15:
                break
        return max(0.0, 1.0 - total * math.exp(log_prefix))
    tiny = 1e-300  # continued fraction (modified Lentz) for Q
    b = x + 1.0 - a
    c = 1.0 / tiny
    d = 1.0 / b
    h = d
    for i in range(1, 100_000):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        d = tiny if abs(d) < tiny else d
        c = b + an / c
        c = tiny if abs(c) < tiny else c
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-15:
            break
    return min(1.0, math.exp(log_prefix) * h)


def expected_hits(weights: dict[str, float], imposters: Sequence[str], k: int) -> float:
    """Expected correct guesses when naming the k highest-weight players, ties split evenly."""
    ranked = sorted(set(weights.values()), reverse=True)
    hits = 0.0
    slots = k
    for value in ranked:
        group = [p for p, w in weights.items() if w == value]
        in_group = sum(1 for p in group if p in imposters)
        if len(group) <= slots:
            hits += in_group
            slots -= len(group)
        else:
            hits += in_group * slots / len(group)
            slots = 0
        if slots == 0:
            break
    return hits


def simulate(
    players: int,
    imposters: int,
    rounds: int,
    seed: int,
    params: SelectionParams | None = BALANCED_PARAMS,
) -> Metrics:
    """Simulate ``rounds`` committed rounds of a stable group with the given strategy."""
    rng = random.Random(seed)
    ids = SequentialIds()
    group = [ids() for _ in range(players)]
    history = SelectionHistory()
    previous: frozenset[str] = frozenset()
    repeats = 0
    picks = 0
    hits = 0.0
    counts = dict.fromkeys(group, 0)
    blocks: list[float] = []
    block_counts = dict.fromkeys(group, 0)
    for index in range(rounds):
        weights = compute_weights(group, history.records, params)
        chosen = weighted_sample(weights, imposters, rng)
        hits += expected_hits(weights, chosen, imposters)
        repeats += sum(1 for p in chosen if p in previous)
        picks += len(previous)
        previous = frozenset(chosen)
        for player in chosen:
            counts[player] += 1
            block_counts[player] += 1
        if (index + 1) % 20 == 0:
            blocks.append(statistics.pstdev(block_counts.values()))
            block_counts = dict.fromkeys(group, 0)
        history.append(RoundRecord(f"r{index}", "", "classic", tuple(group), tuple(sorted(chosen))))
    share = imposters / players
    expected = rounds * share
    chi2 = sum((c - expected) ** 2 / expected for c in counts.values())
    return Metrics(
        players=players,
        imposters=imposters,
        rounds=rounds,
        repeat_ratio=(repeats / picks) / share if picks else 0.0,
        guessability=(hits / rounds) / (imposters * share),
        spread=statistics.fmean(blocks) if blocks else 0.0,
        chi2_p=chi2_sf(chi2, players - 1),
        counts=tuple(counts.values()),
    )


def aggregate(results: Sequence[Metrics]) -> Metrics:
    """Average metrics over several seeds (counts are summed)."""
    first = results[0]
    totals = [sum(col) for col in zip(*(r.counts for r in results), strict=True)]
    return Metrics(
        players=first.players,
        imposters=first.imposters,
        rounds=sum(r.rounds for r in results),
        repeat_ratio=statistics.fmean(r.repeat_ratio for r in results),
        guessability=statistics.fmean(r.guessability for r in results),
        spread=statistics.fmean(r.spread for r in results),
        chi2_p=min(r.chi2_p for r in results),
        counts=tuple(totals),
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--rounds", type=int, default=1500)
    parser.add_argument("--seeds", type=int, default=4)
    args = parser.parse_args(argv)
    print("  N  k   repeat  guess   spread B/R     min chi2 p")
    for players, imposters in DEFAULT_CONFIGS:
        balanced = aggregate(
            [simulate(players, imposters, args.rounds, s) for s in range(args.seeds)]
        )
        uniform = aggregate(
            [simulate(players, imposters, args.rounds, s, None) for s in range(args.seeds)]
        )
        print(
            f"{players:>3} {imposters:>2}   {balanced.repeat_ratio:5.2f}  "
            f"{balanced.guessability:5.2f}   {balanced.spread:4.2f} / {uniform.spread:4.2f}"
            f"   {balanced.chi2_p:9.4f}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

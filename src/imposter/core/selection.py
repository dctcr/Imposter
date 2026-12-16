"""Adaptive imposter selection (spec §11, D-16).

Balanced weights: an additive, recency-weighted penalty with a floor, scaled by each past
round's imposter share; players new to the history window get the established players'
mean weight. Random: every weight is 1. Imposters are drawn by successive weighted sampling
without replacement over candidates in canonical (ID) order, so results never depend on
seating order or names.
"""

from __future__ import annotations

import random
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from imposter.core.config import SelectionParams
from imposter.core.rules import HISTORY_WINDOW


@dataclass(frozen=True, slots=True)
class RoundRecord:
    """A committed round as stored in the selection history (``imposter_rounds``)."""

    round_id: str
    ended_at: str
    mode: str
    participants: tuple[str, ...]
    imposters: tuple[str, ...]

    def is_valid(self) -> bool:
        """Imposters are a non-empty strict subset of distinct participants."""
        participants = set(self.participants)
        imposters = set(self.imposters)
        return (
            len(participants) == len(self.participants)
            and len(imposters) == len(self.imposters)
            and 1 <= len(imposters) < len(participants)
            and imposters <= participants
        )


class SelectionHistory:
    """The last committed rounds, oldest first, bounded by the window (L = 20)."""

    def __init__(self, records: Iterable[RoundRecord] = (), window: int = HISTORY_WINDOW):
        self._window = window
        self._records: list[RoundRecord] = []
        for record in records:
            self.append(record)

    @property
    def records(self) -> tuple[RoundRecord, ...]:
        """Committed rounds, oldest first."""
        return tuple(self._records)

    def __len__(self) -> int:
        return len(self._records)

    def contains(self, round_id: str) -> bool:
        """Whether a round with this ID is in the window."""
        return any(r.round_id == round_id for r in self._records)

    def append(self, record: RoundRecord) -> bool:
        """Append a committed round; a repeated ``round_id`` is a no-op (returns False)."""
        if self.contains(record.round_id):
            return False
        self._records.append(record)
        del self._records[: max(0, len(self._records) - self._window)]
        return True

    def clear(self) -> None:
        """Forget every committed round (Settings → reset imposter history)."""
        self._records.clear()


def share_factor(participants: int, imposters: int) -> float:
    """``s_r = (1 − k/n) / (1 − 1/n)``; exactly 1 for a solo imposter."""
    if imposters <= 1 or participants <= 1:
        return 1.0
    return (1 - imposters / participants) / (1 - 1 / participants)


def compute_weights(
    eligible: Sequence[str], records: Sequence[RoundRecord], params: SelectionParams | None
) -> dict[str, float]:
    """Selection weight of every eligible player (spec §11.3).

    Args:
        eligible: The round's participants.
        records: Committed rounds, oldest first (ages count back from the newest).
        params: Balanced parameters, or ``None`` for Random (all weights 1).
    """
    if params is None:
        return {player: 1.0 for player in eligible}
    penalties: dict[str, float] = {}
    participated: set[str] = set()
    for age, record in enumerate(reversed(records)):
        participated.update(record.participants)
        cost = params.penalty * params.decay**age
        cost *= share_factor(len(record.participants), len(record.imposters))
        for player in record.imposters:
            penalties[player] = penalties.get(player, 0.0) + cost
    weights = {
        player: max(params.min_weight, 1.0 - penalties.get(player, 0.0))
        for player in eligible
        if player in participated
    }
    mean = sum(weights.values()) / len(weights) if weights else 1.0
    return {player: weights.get(player, mean) for player in eligible}


def weighted_sample(weights: Mapping[str, float], k: int, rng: random.Random) -> list[str]:
    """Successive weighted sampling without replacement, in canonical ID order (§11.4).

    Raises:
        ValueError: If ``k`` is not in ``1..len(weights) − 1`` or a weight is not positive.
    """
    candidates = sorted(weights)
    if not 1 <= k < len(candidates):
        raise ValueError("imposter count out of range")
    if any(weights[c] <= 0 for c in candidates):
        raise ValueError("weights must be positive")
    chosen: list[str] = []
    for _ in range(k):
        total = sum(weights[c] for c in candidates)
        target = rng.random() * total
        pick = candidates[-1]
        cumulative = 0.0
        for candidate in candidates:
            cumulative += weights[candidate]
            if cumulative > target:
                pick = candidate
                break
        candidates.remove(pick)
        chosen.append(pick)
    return chosen


def select_imposters(
    eligible: Sequence[str],
    k: int,
    history: SelectionHistory,
    params: SelectionParams | None,
    rng: random.Random,
) -> tuple[str, ...]:
    """Choose ``k`` imposters among the eligible players.

    Raises:
        ValueError: For an empty or duplicated eligible list, or ``k`` outside ``1..N−1``
            (configuration validation rejects these first).
    """
    if not eligible or len(set(eligible)) != len(eligible):
        raise ValueError("eligible players must be non-empty and distinct")
    weights = compute_weights(eligible, history.records, params)
    return tuple(weighted_sample(weights, k, rng))

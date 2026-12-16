"""Builders shared by core tests."""

from __future__ import annotations

from imposter.core.players import Player
from imposter.shared.ids import SequentialIds


def make_players(count: int, *, start: int = 1) -> list[Player]:
    ids = SequentialIds(start)
    return [Player(ids(), f"P{start + i}", True, i % 12) for i in range(count)]

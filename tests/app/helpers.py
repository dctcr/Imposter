"""Builders and a scripted player for AppServices tests."""

from __future__ import annotations

import random
from collections.abc import Sequence
from pathlib import Path

from imposter.app.services import AppServices
from imposter.app.views import DiscussionView, ResultView
from imposter.content.load import ContentRoot
from imposter.content.model import Source
from imposter.core.custom import CustomWordSpec
from imposter.core.modes.base import PlayerCard
from imposter.shared.ids import SequentialIds
from tests.conftest import VALID_CONTENT, FakeWallClock

FIXTURE_ROOTS = [ContentRoot(VALID_CONTENT, Source.BUNDLED, "bundled")]
NAMES = ("Zephyrine", "Quillon", "Marisol", "Thaddeus", "Ottoline", "Bramwell")


def open_services(
    data_dir: Path,
    *,
    seed: int = 1,
    roots: Sequence[ContentRoot] | None = None,
    ids_start: int = 1,
) -> AppServices:
    return AppServices.open(
        data_dir,
        rng=random.Random(seed),
        content_roots=FIXTURE_ROOTS if roots is None else roots,
        id_factory=SequentialIds(ids_start),
        clock=FakeWallClock(),
        durable=False,
    )


def add_players(services: AppServices, count: int) -> list[str]:
    for name in NAMES[:count]:
        assert services.add_player(name) == []
    return [p.id for p in services.lobby_view().players]


def reveal_everyone(services: AppServices) -> tuple[dict[str, PlayerCard], DiscussionView]:
    cards: dict[str, PlayerCard] = {}
    while True:
        handoff = services.current_handoff()
        cards[handoff.player.id] = services.reveal_current()
        after = services.conceal_current()
        if isinstance(after, DiscussionView):
            return cards, after


def play_round(
    services: AppServices, custom: CustomWordSpec | None = None
) -> tuple[dict[str, PlayerCard], DiscussionView, ResultView]:
    handoff, issues = services.start_round(custom)
    assert handoff is not None, issues
    cards, discussion = reveal_everyone(services)
    return cards, discussion, services.show_results()

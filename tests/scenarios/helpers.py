"""Content builders and round drivers for the scenario suites."""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from imposter.app.services import AppServices
from imposter.app.views import ResultView
from imposter.content.load import ContentRoot
from imposter.content.model import Source
from imposter.core.custom import CustomWordSpec
from imposter.core.modes.base import Headline, PlayerCard
from imposter.core.round import Phase

ROSTER = tuple(f"Player {chr(ord('A') + i)}{i:02d}" for i in range(60))


def entry(
    category: str,
    word: str,
    *,
    hints: Sequence[str] = (),
    related: Sequence[str] = (),
    difficulty: str | None = "easy",
) -> dict[str, Any]:
    """One word entry; ``related`` names other words of the same category."""
    slug = word.lower().replace(" ", "_")
    data: dict[str, Any] = {"id": f"{category}_{slug}", "word": word}
    if difficulty is not None:
        data["difficulty"] = difficulty
    if hints:
        data["hints"] = list(hints)
    if related:
        data["related"] = [f"{category}_{r.lower().replace(' ', '_')}" for r in related]
    return data


def write_category(root: Path, category: str, name: str, entries: Sequence[dict[str, Any]]) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    path = root / f"{category}.json"
    document = {
        "schema_version": 1,
        "id": category,
        "name": name,
        "language": "en",
        "words": list(entries),
    }
    path.write_text(json.dumps(document, indent=2), encoding="utf-8")
    return path


def bundled(path: Path) -> ContentRoot:
    return ContentRoot(path, Source.BUNDLED, "bundled")


def add(services: AppServices, count: int, start: int = 0) -> list[str]:
    """Add ``count`` players; returns the IDs of everyone in the roster."""
    for name in ROSTER[start : start + count]:
        services.add_player(name)
    return [p.id for p in services.lobby_view().players]


def deal(services: AppServices, custom: CustomWordSpec | None = None) -> dict[str, PlayerCard]:
    """Start a round and let everyone look; returns each participant's card."""
    handoff, issues = services.start_round(custom)
    assert handoff is not None, [i.code for i in issues]
    cards: dict[str, PlayerCard] = {}
    while services.phase is Phase.HANDOFF:
        player = services.current_handoff().player.id
        assert player not in cards, "nobody sees two cards"
        cards[player] = services.reveal_current()
        services.conceal_current()
    assert services.phase is Phase.DISCUSSION
    return cards


def finish(services: AppServices) -> ResultView:
    """Show the results and leave them."""
    result = services.show_results()
    services.leave_results()
    assert services.phase is None
    return result


def imposters_of(cards: dict[str, PlayerCard], result: ResultView) -> set[str]:
    return {p.id for p in result.imposters}


def crew_words(cards: dict[str, PlayerCard], imposters: set[str]) -> set[str]:
    return {c.main_text for p, c in cards.items() if p not in imposters}


def is_imposter_card(card: PlayerCard) -> bool:
    return card.headline is Headline.YOU_ARE_IMPOSTER

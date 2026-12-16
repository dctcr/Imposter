"""Long randomized sessions over the real bundled content (M5: repeated gameplay,
concealment and persistence).

A seeded "monkey" mixes every lobby, configuration and round action in random order,
restarts the app at any moment (mid-round included) and checks after each step that the
round obeys the rules, that nothing is lost or invented across restarts, and that no
secret or player name reaches the log.
"""

from __future__ import annotations

import json
import logging
import random
from dataclasses import replace
from pathlib import Path

import pytest

from imposter.app.services import AppServices
from imposter.app.views import ResultView
from imposter.content.catalog import ContentCatalog
from imposter.content.load import bundled_root
from imposter.content.model import Difficulty, WordEntry
from imposter.core.config import CategorySelection, CategoryWeighting, GameConfig, TimerConfig
from imposter.core.custom import SETTER_OUTSIDE, CustomWordSpec
from imposter.core.modes.base import Headline, PlayerCard
from imposter.core.round import Phase
from imposter.core.rules import (
    HISTORY_WINDOW,
    MAX_PLAYERS,
    MIN_PLAYERS,
    max_imposters,
)
from imposter.shared.errors import PhaseError
from imposter.shared.ids import SequentialIds
from tests.conftest import FakeWallClock

pytestmark = pytest.mark.slow

NAMES = (
    "Quorra", "Zebulon", "Thistlewood", "Marigold", "Peregrine", "Isolde", "Ignatius",
    "Wilhelmina", "Barnaby", "Cordelia", "Leopold", "Octavia", "Rosalind", "Fitzgerald",
    "Evangeline", "Montgomery", "Philippa", "Sebastiano", "Theodora", "Valentina",
    "Augustus", "Bartholomew", "Clementine", "Desmondo", "Esmeralda",
)  # fmt: skip
CUSTOM = (
    ("Moonstone", "Glowing", "Sunstone", "Minerals"),
    ("Harborfront", "Seagulls", "Marina", "Coastline"),
    ("Zeppelin", "Floating", "Blimp", "Aircraft"),
    ("Kaleidoscope", "Mirrors", "Telescope", "Optics"),
)


def enabled_categories(config: GameConfig, catalog: ContentCatalog) -> set[str]:
    if config.categories.use_all:
        return set(catalog.category_ids)
    return set(config.categories.selected) & set(catalog.category_ids)


def eligible(entry: WordEntry, config: GameConfig, catalog: ContentCatalog) -> bool:
    """An independent statement of the eligibility rules (spec §12.1, §12.2)."""
    if entry.difficulty is None:
        if len(config.difficulties) < len(Difficulty):
            return False
    elif entry.difficulty not in config.difficulties:
        return False
    if config.mode == "classic" and config.options_for("classic").get("hints") is True:
        return bool(entry.hints)
    if config.mode == "hidden":
        return bool(catalog.related_entries(entry))
    return True


class Monkey:
    def __init__(self, data_dir: Path, seed: int) -> None:
        self.rng = random.Random(seed)
        self.data_dir = data_dir
        self.ids = SequentialIds()
        self.secrets: set[str] = set()
        self.committed = 0
        self.rounds = 0
        self.restarts = 0
        self.blocked = 0
        self.undo: str | None = None
        self.services = self._open()
        self.catalog = self.services.catalog
        self.by_label = {(c.name, e.word): e for c in self.catalog.categories for e in c.words}

    # ------------------------------------------------------------------ app lifecycle
    def _open(self) -> AppServices:
        return AppServices.open(
            self.data_dir,
            rng=random.Random(self.rng.random()),
            content_roots=[bundled_root()],
            id_factory=self.ids,  # one counter across restarts: IDs never repeat
            clock=FakeWallClock(),
            durable=False,
        )

    def snapshot(self) -> tuple[object, ...]:
        view = self.services.lobby_view()
        return (
            [(p.id, p.name, p.active, p.color) for p in view.players],
            self.services.config,
            self.services.preferences,
        )

    def restart(self) -> None:
        """Close the app (as the window does) and open it again."""
        before = self.snapshot()
        self.services.shutdown()
        self.services = self._open()
        assert self.services.phase is None  # never resumed
        assert self.services.pending_notices() == []
        assert self.snapshot() == before
        self.check_history()
        self.restarts += 1
        self.undo = None

    def check_history(self) -> None:
        path = self.data_dir / "history.json"  # written at the first commit
        rounds = json.loads(path.read_text())["imposter_rounds"] if path.is_file() else []
        assert len(rounds) == min(self.committed, HISTORY_WINDOW)

    def idle(self) -> None:
        if self.services.phase is Phase.RESULTS:
            self.services.leave_results()
        assert self.services.phase is None

    # ------------------------------------------------------------------ lobby actions
    def players(self) -> list[str]:
        return [p.id for p in self.services.lobby_view().players]

    def add(self) -> None:
        self.idle()
        name = self.rng.choice(NAMES)
        taken = {p.name for p in self.services.lobby_view().players}
        issues = {i.code for i in self.services.add_player(name)}
        if name in taken:
            assert issues == {"P04"}
        self.secrets.add(name)
        self.undo = None

    def rename(self) -> None:
        self.idle()
        if ids := self.players():
            name = self.rng.choice(NAMES)
            self.services.rename_player(self.rng.choice(ids), name)
            self.secrets.add(name)

    def remove(self) -> None:
        self.idle()
        if ids := self.players():
            token, _ = self.services.remove_player(self.rng.choice(ids))
            self.undo = token

    def restore(self) -> None:
        self.idle()
        if self.undo is not None:
            self.services.undo_remove(self.undo)
            self.undo = None

    def toggle(self) -> None:
        self.idle()
        view = self.services.lobby_view()
        if view.players:
            player = self.rng.choice(view.players)
            issues = {i.code for i in self.services.set_active(player.id, not player.active)}
            if not player.active and view.active_count >= MAX_PLAYERS:
                assert issues == {"P06"}

    def move(self) -> None:
        self.idle()
        if ids := self.players():
            self.services.move_player(self.rng.choice(ids), self.rng.randrange(len(ids)))

    def configure(self) -> None:
        rng = self.rng
        config = self.services.config
        active = self.services.lobby_view().active_count
        top = max(1, max_imposters(active))
        categories = (
            CategorySelection()
            if rng.random() < 0.5
            else CategorySelection(
                use_all=False,
                selected=tuple(c for c in self.catalog.category_ids if rng.random() < 0.5),
            )
        )
        levels = frozenset(d for d in Difficulty if rng.random() < 0.7)
        if not levels and rng.random() < 0.8:
            levels = frozenset(Difficulty)
        config = replace(
            config,
            mode=rng.choice(["classic", "hidden"]),
            imposter_count=rng.randint(1, top + (1 if rng.random() < 0.1 else 0)),
            categories=categories,
            difficulties=levels,
            weighting=rng.choice(list(CategoryWeighting)),
            show_category=rng.random() < 0.5,
            timer=TimerConfig(rng.random() < 0.5, rng.choice([30, 180, 900])),
        ).with_mode_option("classic", "hints", rng.random() < 0.5)
        self.services.update_config(config)

    def fix_config(self) -> None:
        """Reset what blocks a round, as a host would after reading the issues."""
        config = replace(
            self.services.config,
            imposter_count=1,
            categories=CategorySelection(),
            difficulties=frozenset(Difficulty),
        )
        self.services.update_config(config)
        while self.services.lobby_view().active_count < MIN_PLAYERS + 1:
            view = self.services.lobby_view()
            if sitting := [p for p in view.players if not p.active]:
                self.services.set_active(sitting[0].id, True)
            else:
                self.services.add_player(f"Extra {self.ids()[-4:]}")

    def reset(self) -> None:
        self.idle()
        choice = self.rng.random()
        if choice < 0.4:
            self.services.reset_imposter_history()
            self.committed = 0
        elif choice < 0.8:
            self.services.reset_word_history()
        else:
            self.services.reset_all()
            self.committed = 0
        self.undo = None
        self.check_history()

    # ------------------------------------------------------------------ rounds
    def custom_spec(self) -> CustomWordSpec | None:
        word, hint, alternate, label = self.rng.choice(CUSTOM)
        active = [p for p in self.services.lobby_view().players if p.active]
        setter = (
            self.rng.choice(active).id if active and self.rng.random() < 0.6 else SETTER_OUTSIDE
        )
        hidden = self.services.config.mode == "hidden"
        return CustomWordSpec(
            setter=setter,
            word=word,
            hint=None if hidden else hint,
            no_hint=False,
            alternate=alternate if hidden else None,
            category_label=label if self.rng.random() < 0.5 else None,
        )

    def play(self, custom: bool) -> None:
        services = self.services
        if services.phase is None or self.rng.random() < 0.5:
            self.idle()  # otherwise "play again" straight from the results
        spec = self.custom_spec() if custom else None
        config = services.config
        if spec is not None:
            self.secrets |= {t for t in (spec.word, spec.hint, spec.alternate) if t}
            self.secrets |= {spec.category_label} if spec.category_label else set()
            config_ok = services.setup_check(spec).can_start
        else:
            config_ok = services.setup_check().can_start
        lobby = services.lobby_view()
        participants = [
            p.id
            for p in lobby.players
            if p.active and (spec is None or p.id != spec.setter_player_id)
        ]
        handoff, issues = services.start_round(spec)
        if not config_ok:
            assert handoff is None and any(i.severity.value == "error" for i in issues)
            self.blocked += 1
            self.fix_config()
            return
        assert handoff is not None
        cards: dict[str, PlayerCard] = {}
        while services.phase is Phase.HANDOFF:
            current = services.current_handoff()
            assert current.player.id == participants[len(cards)]  # seating order
            assert current.total == len(participants)
            if self.rng.random() < 0.03:
                services.cancel_round()  # canceled before the discussion
                self.rounds += 1
                return
            cards[current.player.id] = services.reveal_current()
            if self.rng.random() < 0.01:
                self.restart()  # the app closes with a card on screen
                self.rounds += 1
                return
            services.conceal_current()
        assert set(cards) == set(participants)
        discussion = services.discussion_view()
        assert discussion.imposter_count == config.imposter_count
        assert {p.id for p in discussion.turn_order} == set(participants)
        assert discussion.turn_order[0] == discussion.starting_player
        assert (discussion.category_label is not None) is config.show_category
        if self.rng.random() < 0.2:
            who = self.rng.choice(participants)
            assert services.begin_peek(who).peek
            assert services.reveal_peek() == cards[who]  # the same card as before
            services.end_peek()
        self.rounds += 1
        ending = self.rng.random()
        if ending < 0.05:
            self.committed += 1  # closing the app during discussion ends the round (T14)
            self.restart()
            return
        if ending < 0.2:
            services.end_round()
            self.committed += 1
            return
        result = services.show_results()
        self.committed += 1
        self.check_round(config, spec, participants, cards, result)

    def check_round(
        self,
        config: GameConfig,
        spec: CustomWordSpec | None,
        participants: list[str],
        cards: dict[str, PlayerCard],
        result: ResultView,
    ) -> None:
        imposters = {p.id for p in result.imposters}
        assert len(imposters) == config.imposter_count and imposters <= set(participants)
        self.secrets |= {result.secret_word, result.category_label}
        self.secrets |= {t for t in (result.hint, result.alternate_word) if t}
        if spec is None:
            entry = self.by_label[(result.category_label, result.secret_word)]
            assert entry.category_id in enabled_categories(config, self.catalog)
            assert eligible(entry, config, self.catalog)
            if config.mode == "hidden":
                related = {e.word for e in self.catalog.related_entries(entry)}
                assert result.alternate_word in related
            if result.hint is not None:
                assert result.hint in entry.hints
        else:
            assert result.custom and result.secret_word == spec.word
        for player, card in cards.items():
            assert (card.category_label is not None) is config.show_category
            if player not in imposters:
                assert card.headline is Headline.YOUR_WORD
                assert card.main_text == result.secret_word and card.hint is None
            elif config.mode == "classic":
                assert card.headline is Headline.YOU_ARE_IMPOSTER and card.main_text == ""
                assert card.hint == result.hint
            else:
                assert card.headline is Headline.YOUR_WORD
                assert card.main_text == result.alternate_word != result.secret_word

    # ------------------------------------------------------------------ driver
    def step(self) -> None:
        actions = (
            (self.add, 6),
            (self.rename, 2),
            (self.remove, 2),
            (self.restore, 1),
            (self.toggle, 3),
            (self.move, 1),
            (self.configure, 4),
            (lambda: self.play(custom=False), 14),
            (lambda: self.play(custom=True), 4),
            (self.restart, 1),
            (self.reset, 0.3),
        )
        action = self.rng.choices([a for a, _ in actions], [w for _, w in actions])[0]
        action()
        if self.services.phase is None:
            self.check_history()


@pytest.mark.parametrize("seed", [101, 202, 303])
def test_long_random_session(tmp_path: Path, caplog: pytest.LogCaptureFixture, seed: int) -> None:
    caplog.set_level(logging.DEBUG, logger="imposter")
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    monkey = Monkey(data_dir, seed)
    for _ in range(700):
        monkey.step()
    monkey.restart()
    assert monkey.rounds > 250 and monkey.restarts > 5 and monkey.blocked > 0
    with pytest.raises(PhaseError):
        monkey.services.show_results()  # nothing is open after a restart
    text = caplog.text
    assert "dealt" in text
    leaked = sorted(s for s in monkey.secrets if s in text)
    assert leaked == []

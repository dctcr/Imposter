"""Group sizes, multiple imposters, roster churn, canceled and restarted rounds, every mode
with database and custom words, and what the views reveal (M5 scenarios)."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from imposter.app.services import AppServices
from imposter.core import codes
from imposter.core.custom import SETTER_OUTSIDE, CustomWordSpec
from imposter.core.modes.base import Headline
from imposter.core.round import Phase
from imposter.core.rules import MAX_PLAYERS, MAX_ROSTER, max_imposters, recommended_imposters
from imposter.shared.errors import PhaseError
from tests.app.helpers import open_services
from tests.scenarios.helpers import ROSTER, add, crew_words, deal, finish, is_imposter_card


@pytest.fixture
def services(data_dir: Path) -> AppServices:
    return open_services(data_dir, seed=21)


def history_rounds(data_dir: Path) -> list[dict[str, object]]:
    return json.loads((data_dir / "history.json").read_text())["imposter_rounds"]


def word_bags(data_dir: Path) -> dict[str, list[str]]:
    return json.loads((data_dir / "history.json").read_text())["word_bags"]


# ------------------------------------------------------------------ group sizes
def test_smallest_group(services: AppServices) -> None:
    add(services, 2)
    check = services.setup_check()
    assert not check.can_start and codes.TOO_FEW_PLAYERS in {i.code for i in check.errors}
    add(services, 1, start=2)
    assert services.config_view().max_imposters == 1
    for _ in range(12):
        cards = deal(services)
        result = finish(services)
        imposters = {p.id for p in result.imposters}
        assert len(cards) == 3 and len(imposters) == 1
        assert crew_words(cards, imposters) == {result.secret_word}
        assert all(is_imposter_card(cards[p]) for p in imposters)


def test_largest_group(services: AppServices) -> None:
    add(services, MAX_PLAYERS)
    issues = services.add_player(ROSTER[MAX_PLAYERS])  # the 21st sits out (D-35)
    assert [i.code for i in issues] == [codes.ADDED_SITTING_OUT]
    view = services.lobby_view()
    assert view.active_count == MAX_PLAYERS and view.sitting_out_count == 1
    assert services.config_view().max_imposters == max_imposters(MAX_PLAYERS) == 9
    k = recommended_imposters(MAX_PLAYERS)
    services.update_config(replace(services.config, imposter_count=k))
    cards = deal(services)
    result = finish(services)
    assert len(cards) == MAX_PLAYERS and len(result.imposters) == k == 3
    sitting_out = next(p.id for p in view.players if not p.active)
    assert sitting_out not in cards
    # Making the 21st active is refused while 20 play.
    assert codes.TOO_MANY_ACTIVE in {i.code for i in services.set_active(sitting_out, True)}


@pytest.mark.parametrize("mode", ["classic", "hidden"])
@pytest.mark.parametrize("players", [3, 6, 10, 20])
def test_acceptance_group_sizes(services: AppServices, mode: str, players: int) -> None:
    """AC-02: both modes play from start to results with 3, 6, 10 and 20 participants."""
    add(services, players)
    services.update_config(
        replace(services.config, mode=mode, imposter_count=recommended_imposters(players))
    )
    for _ in range(3):
        cards = deal(services)
        result = finish(services)
        assert len(cards) == players
        assert len(result.imposters) == recommended_imposters(players)


def test_roster_limit(services: AppServices) -> None:
    add(services, MAX_ROSTER)
    assert not services.lobby_view().can_add
    assert [i.code for i in services.add_player("One Too Many")] == [codes.ROSTER_FULL]
    assert len(services.lobby_view().players) == MAX_ROSTER


@pytest.mark.parametrize("mode", ["classic", "hidden"])
@pytest.mark.parametrize(("players", "k"), [(5, 2), (8, 3), (12, 2)])
def test_multiple_imposters(services: AppServices, mode: str, players: int, k: int) -> None:
    add(services, players)
    config = replace(services.config, mode=mode, imposter_count=k)
    services.update_config(config.with_mode_option("classic", "hints", True))
    for _ in range(5):
        cards = deal(services)
        result = finish(services)
        imposters = {p.id for p in result.imposters}
        assert len(imposters) == k
        crew = {p: c for p, c in cards.items() if p not in imposters}
        assert {c.main_text for c in crew.values()} == {result.secret_word}
        their = [cards[p] for p in imposters]
        if mode == "classic":
            assert all(c.headline is Headline.YOU_ARE_IMPOSTER for c in their)
            assert len({c.hint for c in their}) == 1 and their[0].hint == result.hint  # one hint
        else:
            assert {c.main_text for c in their} == {result.alternate_word}  # one shared word
            assert all(c.headline is Headline.YOUR_WORD for c in cards.values())


def test_too_many_imposters_after_players_leave(services: AppServices) -> None:
    ids = add(services, 7)
    services.update_config(replace(services.config, imposter_count=3))
    assert services.setup_check().can_start
    services.set_active(ids[0], False)
    services.set_active(ids[1], False)
    check = services.setup_check()
    (issue,) = [i for i in check.errors if i.code == codes.IMPOSTER_COUNT_INVALID]
    assert dict(issue.params)["suggested"] == 2  # never clamped silently
    assert services.config.imposter_count == 3


# ------------------------------------------------------------------ churn
def test_players_join_leave_and_are_renamed_between_rounds(services: AppServices) -> None:
    ids = add(services, 4)
    seen_names: set[str] = set()
    for step in range(10):
        if step == 2:
            ids = add(services, 1, start=4)  # a newcomer
        if step == 3:
            services.set_active(ids[0], False)  # sits out
        if step == 4:
            services.rename_player(ids[1], "Renamed One")
        if step == 5:
            token, issues = services.remove_player(ids[2])
            assert token is not None and not issues
        if step == 6:
            assert services.undo_remove(token) == []  # back, same ID
        if step == 7:
            services.set_active(ids[0], True)
        if step == 8:
            services.move_player(ids[4], 0)
        active = {p.id for p in services.lobby_view().players if p.active}
        cards = deal(services)
        assert set(cards) == active
        result = finish(services)
        seen_names |= {p.name for p in result.imposters}
        assert {p.id for p in result.imposters} <= active
    view = services.lobby_view()
    assert view.players[0].id == ids[4]
    assert {p.name for p in view.players if p.id == ids[1]} == {"Renamed One"}
    assert ids[2] in {p.id for p in view.players}


def test_a_removed_player_never_comes_back_on_their_own(services: AppServices) -> None:
    ids = add(services, 5)
    services.remove_player(ids[0])
    for _ in range(6):
        cards = deal(services)
        assert ids[0] not in cards
        finish(services)


# ------------------------------------------------------------------ cancel, end, restart
def test_cancel_and_restart(services: AppServices, data_dir: Path) -> None:
    add(services, 4)
    deal(services)
    finish(services)
    assert len(history_rounds(data_dir)) == 1
    for _ in range(8):
        handoff, _ = services.start_round()
        assert handoff is not None
        services.reveal_current()
        services.conceal_current()
        services.cancel_round()  # allowed until the discussion starts
        assert services.phase is None
    assert len(history_rounds(data_dir)) == 1  # canceled rounds never count for roles
    bags = word_bags(data_dir)
    assert sum(len(v) for v in bags.values()) >= 5  # but their words were shown: used up
    cards = deal(services)  # and the next round starts normally
    assert len(cards) == 4
    services.end_round()  # ends without results; roles count (discussion reached)
    assert services.phase is None and len(history_rounds(data_dir)) == 2


def test_cancel_is_refused_once_the_discussion_starts(services: AppServices) -> None:
    add(services, 3)
    deal(services)
    with pytest.raises(PhaseError):
        services.cancel_round()
    assert services.phase is Phase.DISCUSSION


def test_restart_during_each_phase(data_dir: Path) -> None:
    for stop in ("handoff", "revealed", "discussion", "results"):
        services = open_services(data_dir, seed=3)
        if not services.lobby_view().players:
            add(services, 4)
        handoff, _ = services.start_round()
        assert handoff is not None
        if stop == "revealed":
            services.reveal_current()
        if stop in ("discussion", "results"):
            while services.phase is Phase.HANDOFF:
                services.reveal_current()
                services.conceal_current()
        if stop == "results":
            services.show_results()
        services.shutdown()
        reopened = open_services(data_dir, seed=3)
        assert reopened.phase is None  # rounds are never resumed (D-26)
        assert reopened.setup_check().can_start


# ------------------------------------------------------------------ modes × word sources
MODES = [
    ("classic", {"hints": False}, False),
    ("classic", {"hints": True}, False),
    ("classic", {"hints": False}, True),
    ("classic", {"hints": True}, True),
    ("hidden", {}, False),
    ("hidden", {}, True),
]


@pytest.mark.parametrize(("mode", "options", "show_category"), MODES)
def test_every_mode_with_database_words(
    services: AppServices, mode: str, options: dict[str, bool], show_category: bool
) -> None:
    add(services, 5)
    config = replace(services.config, mode=mode, show_category=show_category)
    for key, value in options.items():
        config = config.with_mode_option(mode, key, value)
    services.update_config(config)
    for _ in range(6):
        cards = deal(services)
        result = finish(services)
        imposters = {p.id for p in result.imposters}
        for player, card in cards.items():
            assert (card.category_label is not None) is show_category
            if show_category:
                assert card.category_label == result.category_label
            if mode == "classic" and player in imposters:
                assert card.main_text == ""
                assert (card.hint is not None) is options["hints"]
            elif mode == "hidden" and player in imposters:
                assert card.main_text == result.alternate_word != result.secret_word
            else:
                assert card.main_text == result.secret_word and card.hint is None


@pytest.mark.parametrize("mode", ["classic", "hidden"])
@pytest.mark.parametrize("setter", ["player", "outside"])
def test_every_mode_with_custom_words(services: AppServices, mode: str, setter: str) -> None:
    ids = add(services, 5)
    config = replace(services.config, mode=mode).with_mode_option("classic", "hints", True)
    services.update_config(config)
    host = ids[2] if setter == "player" else SETTER_OUTSIDE
    spec = CustomWordSpec(
        setter=host,
        word="Lighthouse",
        hint="Coast" if mode == "classic" else None,
        alternate="Windmill" if mode == "hidden" else None,
        category_label="Buildings",
    )
    assert services.setup_check(spec).can_start
    cards = deal(services, spec)
    assert set(cards) == (set(ids) - {host})
    discussion = services.discussion_view()
    assert discussion.custom and (discussion.host is not None) is (setter == "player")
    result = finish(services)
    assert result.custom and result.secret_word == "Lighthouse"
    imposters = {p.id for p in result.imposters}
    assert host not in imposters
    if mode == "classic":
        assert all(cards[p].hint == "Coast" for p in imposters)
    else:
        assert {cards[p].main_text for p in imposters} == {"Windmill"}


def test_custom_word_mistakes_are_explained(services: AppServices) -> None:
    ids = add(services, 3)
    services.update_config(replace(services.config, mode="hidden"))
    blank = CustomWordSpec(setter=None, word="Lighthouse", alternate="Lighthouse")
    found = {i.code for i in services.setup_check(blank).errors}
    assert len(found) >= 2  # no setter; alternate equals the secret
    in_group = CustomWordSpec(setter=ids[0], word="Lighthouse", alternate="Windmill")
    codes_ = {i.code for i in services.setup_check(in_group).errors}
    assert codes.TOO_FEW_PLAYERS in codes_  # the setter sits out: only 2 left
    handoff, issues = services.start_round(in_group)
    assert handoff is None and issues and services.phase is None


def test_database_match_marks_the_entry_used(services: AppServices, data_dir: Path) -> None:
    ids = add(services, 4)
    (match,) = services.match_custom_word("  APPLE ")
    spec = CustomWordSpec(setter=ids[0], word="Apple", matched_entry_id=match.entry_id)
    deal(services, spec)
    finish(services)
    assert "fruit_apple" in word_bags(data_dir).get("fruit", [])


# ------------------------------------------------------------------ concealment
def test_views_reveal_nothing_outside_their_phase(services: AppServices) -> None:
    add(services, 4)
    handoff, _ = services.start_round()
    assert handoff is not None
    with pytest.raises(PhaseError):
        services.show_results()
    with pytest.raises(PhaseError):
        services.result_view()
    with pytest.raises(PhaseError):
        services.discussion_view()
    handoff_repr = repr(services.current_handoff())
    card = services.reveal_current()
    with pytest.raises(PhaseError):
        services.current_handoff()  # nothing else is reachable while a card is up
    if card.main_text:
        assert card.main_text not in repr(card) and card.main_text not in handoff_repr
    services.conceal_current()
    while services.phase is Phase.HANDOFF:
        services.reveal_current()
        services.conceal_current()
    discussion = services.discussion_view()
    assert "secret" not in {f for f in type(discussion).__slots__}
    result = services.show_results()
    assert result.secret_word not in repr(result)
    assert all(p.name not in repr(result) for p in result.imposters)

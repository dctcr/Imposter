"""GameSession: dealing, commits (§9.3), custom words and repeated play."""

from __future__ import annotations

import itertools
import random
from dataclasses import replace

import pytest

from imposter.content.catalog import ContentCatalog
from imposter.core.config import CategorySelection, GameConfig, SelectionConfig, Strategy
from imposter.core.custom import SETTER_OUTSIDE, CustomWordSpec
from imposter.core.modes.base import Headline
from imposter.core.players import Player
from imposter.core.round import Phase, Round
from imposter.core.session import CommitResult, GameSession
from imposter.shared.errors import PhaseError, ValidationError
from imposter.shared.ids import SequentialIds
from tests.conftest import FakeWallClock
from tests.core.helpers import make_players


def new_session(catalog: ContentCatalog, seed: int = 1) -> GameSession:
    return GameSession(
        catalog=catalog,
        rng=random.Random(seed),
        id_factory=SequentialIds(9000),
        clock=FakeWallClock(),
    )


def reveal_all(rnd: Round) -> dict[str, object]:
    cards = {}
    while rnd.phase is Phase.HANDOFF:
        player = rnd.current_player
        cards[player] = rnd.reveal()
        rnd.conceal()
    assert rnd.phase is Phase.DISCUSSION
    return cards


@pytest.mark.parametrize("mode", ["classic", "hidden"])
@pytest.mark.parametrize("count", [3, 6, 10, 20])
def test_full_headless_game(valid_catalog: ContentCatalog, mode: str, count: int) -> None:
    session = new_session(valid_catalog)
    players = make_players(count)
    k = 1 if count < 8 else 2
    rnd, closed = session.start_round(GameConfig(mode=mode, imposter_count=k), players)
    assert not closed.history_changed
    assert rnd.participants == tuple(p.id for p in players)
    cards = reveal_all(rnd)
    assert len(cards) == count
    result, commit = session.show_results()
    assert commit.imposters_recorded and commit.words_recorded
    assert len(result.imposters) == k and set(result.imposters) <= set(rnd.participants)
    assert result.starting_player in rnd.participants
    for player_id, card in cards.items():
        if mode == "hidden":
            assert card.headline is Headline.YOUR_WORD  # type: ignore[attr-defined]
            imposter = player_id in result.imposters
            expected = result.details.alternate if imposter else result.secret_text
            assert card.main_text == expected  # type: ignore[attr-defined]
        else:
            imposter = player_id in result.imposters
            assert (card.headline is Headline.YOU_ARE_IMPOSTER) is imposter  # type: ignore[attr-defined]
    assert len(session.selection_history) == 1
    exposed = {w for bag in session.word_history.bags.values() for w in bag}
    assert len(exposed) == (2 if mode == "hidden" else 1)


def test_commit_is_exactly_once(valid_catalog: ContentCatalog) -> None:
    session = new_session(valid_catalog)
    players = make_players(4)
    rnd, _ = session.start_round(GameConfig(), players)
    reveal_all(rnd)
    session.show_results()
    assert len(session.selection_history) == 1
    # starting the next round closes the shown one (T13) without re-committing
    rnd2, closed = session.start_round(GameConfig(), players)
    assert closed == CommitResult() and rnd.phase is Phase.CLOSED
    assert len(session.selection_history) == 1
    reveal_all(rnd2)
    assert session.end_round() == CommitResult(True, True)
    assert len(session.selection_history) == 2
    assert [r.round_id for r in session.selection_history.records] == [rnd.round_id, rnd2.round_id]


def test_app_exit_after_results_changes_nothing(valid_catalog: ContentCatalog) -> None:
    session = new_session(valid_catalog)
    rnd, _ = session.start_round(GameConfig(), make_players(4))
    reveal_all(rnd)
    session.show_results()
    assert session.app_exit() == CommitResult()
    assert rnd.phase is Phase.CLOSED and session.current_round is None
    assert len(session.selection_history) == 1


def test_start_from_discussion_commits_previous(valid_catalog: ContentCatalog) -> None:
    session = new_session(valid_catalog)
    players = make_players(4)
    rnd, _ = session.start_round(GameConfig(), players)
    reveal_all(rnd)
    _, closed = session.start_round(GameConfig(), players)
    assert closed.imposters_recorded and rnd.phase is Phase.CLOSED
    assert len(session.selection_history) == 1


def test_cancel_records_word_but_not_imposters(valid_catalog: ContentCatalog) -> None:
    session = new_session(valid_catalog)
    rnd, _ = session.start_round(GameConfig(), make_players(4))
    rnd.reveal()
    commit = session.cancel_round()
    assert commit.words_recorded and not commit.imposters_recorded
    assert len(session.selection_history) == 0
    assert sum(len(b) for b in session.word_history.bags.values()) == 1
    assert session.current_round is None


def test_cancel_before_any_reveal_still_marks_word(valid_catalog: ContentCatalog) -> None:
    session = new_session(valid_catalog)
    session.start_round(GameConfig(mode="hidden"), make_players(4))
    session.cancel_round()
    assert sum(len(b) for b in session.word_history.bags.values()) == 2  # secret + alternate


def test_app_exit_semantics(valid_catalog: ContentCatalog) -> None:
    session = new_session(valid_catalog)
    players = make_players(4)
    session.start_round(GameConfig(), players)
    assert session.app_exit().imposters_recorded is False
    assert len(session.selection_history) == 0
    rnd, _ = session.start_round(GameConfig(), players)
    reveal_all(rnd)
    rnd.peek(players[0].id)
    assert session.app_exit().imposters_recorded
    assert len(session.selection_history) == 1
    assert session.app_exit().history_changed is False


def test_start_blocked_during_reveal_and_by_validation(valid_catalog: ContentCatalog) -> None:
    session = new_session(valid_catalog)
    with pytest.raises(ValidationError) as excinfo:
        session.start_round(GameConfig(), make_players(2))
    assert [i.code for i in excinfo.value.issues] == ["G01"]
    session.start_round(GameConfig(), make_players(4))
    with pytest.raises(PhaseError):
        session.start_round(GameConfig(), make_players(4))
    with pytest.raises(PhaseError):
        session.reset_word_history()


def test_events_without_round_raise(valid_catalog: ContentCatalog) -> None:
    session = new_session(valid_catalog)
    for call in (
        session.show_results,
        session.end_round,
        session.cancel_round,
        session.leave_results,
    ):
        with pytest.raises(PhaseError):
            call()


def test_config_snapshot_is_frozen_for_the_round(valid_catalog: ContentCatalog) -> None:
    session = new_session(valid_catalog)
    config = GameConfig()
    rnd, _ = session.start_round(config, make_players(4))
    assert rnd.config is config  # frozen dataclass: cannot change under the round


def test_custom_word_round_setter_sits_out(valid_catalog: ContentCatalog) -> None:
    session = new_session(valid_catalog)
    players = make_players(5)
    setter = players[2]
    spec = CustomWordSpec(setter.id, "  Kiwi  ", category_label="Snacks")
    for _ in range(30):
        rnd, _ = session.start_round(GameConfig(), players, spec)
        assert setter.id not in rnd.participants and len(rnd.participants) == 4
        cards = reveal_all(rnd)
        assert setter.id not in cards
        result, _ = session.show_results()
        assert setter.id not in result.imposters
        assert result.secret_text == "Kiwi" and result.category_label == "Snacks"
        assert result.custom and result.setter == setter.id
    # nothing was added to word history: the custom word matched no database entry
    assert session.word_history.bags == {}
    # the setter is not penalized: they never appear in a record's participants
    assert all(setter.id not in r.participants for r in session.selection_history.records)


def test_custom_word_database_match_is_exposed(valid_catalog: ContentCatalog) -> None:
    session = new_session(valid_catalog)
    spec = CustomWordSpec(SETTER_OUTSIDE, "pomme", alternate="Pear", matched_entry_id="fruit_apple")
    session.start_round(GameConfig(mode="hidden"), make_players(4), spec)
    session.cancel_round()
    assert session.word_history.bags == {"fruit": ("fruit_apple",)}
    # an accepted match that no longer matches the edited word is ignored
    stale = replace(spec, word="Banana")
    session.start_round(GameConfig(mode="hidden"), make_players(4), stale)
    session.cancel_round()
    assert session.word_history.bags == {"fruit": ("fruit_apple",)}


def test_custom_default_label_and_classic_hint(valid_catalog: ContentCatalog) -> None:
    session = new_session(valid_catalog)
    config = GameConfig().with_mode_option("classic", "hints", True)
    spec = CustomWordSpec(SETTER_OUTSIDE, "Kiwi", no_hint=True)
    rnd, _ = session.start_round(config, make_players(4), spec)
    cards = reveal_all(rnd)
    result, _ = session.show_results()
    assert result.category_label == "Custom"
    assert result.details.hint_shown and result.details.hint is None
    for card in cards.values():
        assert card.hint is None  # type: ignore[attr-defined]


def test_pool_exhaustion_cycles_without_early_repeats(valid_catalog: ContentCatalog) -> None:
    session = new_session(valid_catalog, seed=11)
    config = GameConfig(categories=CategorySelection(False, ("tools",)))
    players = make_players(4)
    drawn = []
    for _ in range(12):
        rnd, _ = session.start_round(config, players)
        reveal_all(rnd)
        result, _ = session.show_results()
        drawn.append(result.secret_text)
    for cycle_start in range(0, 12, 4):
        assert len(set(drawn[cycle_start : cycle_start + 4])) == 4
    assert all(a != b for a, b in itertools.pairwise(drawn))


def test_random_strategy_still_records_history(valid_catalog: ContentCatalog) -> None:
    session = new_session(valid_catalog)
    config = GameConfig(selection=SelectionConfig(Strategy.RANDOM))
    rnd, _ = session.start_round(config, make_players(4))
    reveal_all(rnd)
    session.end_round()
    assert len(session.selection_history) == 1


def test_resets(valid_catalog: ContentCatalog) -> None:
    session = new_session(valid_catalog)
    rnd, _ = session.start_round(GameConfig(), make_players(4))
    reveal_all(rnd)
    session.show_results()
    session.reset_imposter_history()  # allowed while results are shown
    session.reset_word_history()
    assert len(session.selection_history) == 0 and session.word_history.bags == {}


def test_sitting_out_players_are_not_dealt(valid_catalog: ContentCatalog) -> None:
    session = new_session(valid_catalog)
    players = make_players(5)
    players[1] = Player(players[1].id, players[1].name, active=False)
    active = [p for p in players if p.active]
    rnd, _ = session.start_round(GameConfig(), active)
    assert players[1].id not in rnd.participants and rnd.player_count == 4


def test_empty_histories_passed_in_are_shared(valid_catalog: ContentCatalog) -> None:
    # regression: ``history or SelectionHistory()`` replaced an empty (falsy) history
    from imposter.core.selection import SelectionHistory
    from imposter.core.wordbag import WordHistory

    selection, words = SelectionHistory(), WordHistory()
    session = GameSession(
        catalog=valid_catalog, rng=random.Random(1), selection_history=selection, word_history=words
    )
    assert session.selection_history is selection and session.word_history is words

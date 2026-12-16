"""Round state machine: every valid transition, every invalid pair (spec §9.2, S1, S3)."""

from __future__ import annotations

from collections.abc import Callable

import pytest

from imposter.core.config import GameConfig
from imposter.core.modes.base import Headline, PlayerCard, ResultDetails, SecretWord
from imposter.core.round import Phase, Round
from imposter.shared.errors import PhaseError

PLAYERS = ("p1", "p2", "p3")


def make_round() -> Round:
    cards = {
        "p1": PlayerCard(Headline.YOUR_WORD, "Apple", "Fruit"),
        "p2": PlayerCard(Headline.YOU_ARE_IMPOSTER, "", "Fruit"),
        "p3": PlayerCard(Headline.YOUR_WORD, "Apple", "Fruit"),
    }
    return Round(
        round_id="r1",
        config=GameConfig(),
        participants=PLAYERS,
        imposters=("p2",),
        secret=SecretWord("Apple", "Fruit", "fruit_apple", "fruit"),
        cards=cards,
        details=ResultDetails(),
        starting_player="p3",
    )


def to_phase(phase: Phase) -> Round:
    """A fresh round driven into ``phase`` through valid transitions only."""
    rnd = make_round()
    if phase is Phase.CANCELED:
        rnd.cancel()
    elif phase is Phase.REVEALED:
        rnd.reveal()
    elif phase is not Phase.HANDOFF:
        for _ in PLAYERS:
            rnd.reveal()
            rnd.conceal()
        if phase in (Phase.PEEK_HANDOFF, Phase.PEEK_REVEALED):
            rnd.peek("p1")
        if phase is Phase.PEEK_REVEALED:
            rnd.reveal()
        elif phase is Phase.RESULTS:
            rnd.show_results()
        elif phase is Phase.CLOSED:
            rnd.end_round()
    assert rnd.phase is phase
    return rnd


EVENTS: dict[str, Callable[[Round], object]] = {
    "reveal": lambda r: r.reveal(),
    "conceal": lambda r: r.conceal(),
    "focus_lost": lambda r: r.focus_lost(),
    "cancel": lambda r: r.cancel(),
    "peek": lambda r: r.peek("p1"),
    "back": lambda r: r.back(),
    "show_results": lambda r: r.show_results(),
    "end_round": lambda r: r.end_round(),
    "leave_results": lambda r: r.leave_results(),
    "app_exit": lambda r: r.app_exit(),
    "result": lambda r: r.result(),
}

ALLOWED = {
    Phase.HANDOFF: {"reveal", "cancel", "app_exit"},
    Phase.REVEALED: {"conceal", "focus_lost", "cancel", "app_exit"},
    Phase.DISCUSSION: {"peek", "show_results", "end_round", "app_exit"},
    Phase.PEEK_HANDOFF: {"reveal", "back", "app_exit"},
    Phase.PEEK_REVEALED: {"conceal", "focus_lost", "app_exit"},
    Phase.RESULTS: {"leave_results", "app_exit", "result"},
    Phase.CLOSED: set(),
    Phase.CANCELED: set(),
}


INVALID = [(p, e) for p in Phase for e in EVENTS if e not in ALLOWED[p]]


@pytest.mark.parametrize(("phase", "event"), INVALID)
def test_invalid_pairs_raise_and_change_nothing(phase: Phase, event: str) -> None:
    rnd = to_phase(phase)
    before = (rnd.phase, rnd.reveal_index, rnd.reached_discussion)
    with pytest.raises(PhaseError):
        EVENTS[event](rnd)
    assert (rnd.phase, rnd.reveal_index, rnd.reached_discussion) == before


def test_reveal_sequence_t2_t3_t4_t5() -> None:
    rnd = make_round()
    assert rnd.current_player == "p1"
    card = rnd.reveal()  # T2
    assert card.main_text == "Apple" and rnd.phase is Phase.REVEALED
    rnd.focus_lost()  # T5: same player
    assert rnd.phase is Phase.HANDOFF and rnd.current_player == "p1"
    rnd.reveal()
    rnd.conceal()  # T3
    assert rnd.current_player == "p2" and rnd.reveal_index == 1
    assert rnd.reveal().headline is Headline.YOU_ARE_IMPOSTER
    rnd.conceal()
    rnd.reveal()
    assert not rnd.reached_discussion
    rnd.conceal()  # T4
    assert rnd.phase is Phase.DISCUSSION and rnd.reached_discussion


def test_peek_flow_t7_to_t10() -> None:
    rnd = to_phase(Phase.DISCUSSION)
    with pytest.raises(ValueError):
        rnd.peek("stranger")
    rnd.peek("p2")  # T7
    assert rnd.phase is Phase.PEEK_HANDOFF and rnd.current_player == "p2"
    rnd.back()  # T9
    assert rnd.phase is Phase.DISCUSSION
    rnd.peek("p2")
    assert rnd.reveal().headline is Headline.YOU_ARE_IMPOSTER  # T8
    rnd.conceal()  # T10
    assert rnd.phase is Phase.DISCUSSION
    rnd.peek("p1")
    rnd.reveal()
    rnd.focus_lost()  # T10 (focus)
    assert rnd.phase is Phase.DISCUSSION


def test_results_and_closing_t11_t12_t13() -> None:
    rnd = to_phase(Phase.DISCUSSION)
    result = rnd.show_results()  # T11
    assert result.imposters == ("p2",) and result.secret_text == "Apple"
    assert result.starting_player == "p3" and rnd.result() == result
    rnd.leave_results()  # T13
    assert rnd.phase is Phase.CLOSED and not rnd.is_open
    other = to_phase(Phase.DISCUSSION)
    other.end_round()  # T12
    assert other.phase is Phase.CLOSED


@pytest.mark.parametrize(
    ("phase", "expected"),
    [
        (Phase.HANDOFF, Phase.CANCELED),
        (Phase.REVEALED, Phase.CANCELED),
        (Phase.DISCUSSION, Phase.CLOSED),
        (Phase.PEEK_REVEALED, Phase.CLOSED),
        (Phase.RESULTS, Phase.CLOSED),
    ],
)
def test_app_exit_t14(phase: Phase, expected: Phase) -> None:
    rnd = to_phase(phase)
    assert rnd.app_exit() is expected


def test_secrets_withheld_before_discussion() -> None:
    rnd = make_round()
    with pytest.raises(PhaseError):
        _ = rnd.starting_player
    with pytest.raises(PhaseError):
        _ = rnd.secret_category_label
    rnd = to_phase(Phase.DISCUSSION)
    assert rnd.starting_player == "p3" and rnd.secret_category_label == "Fruit"


def test_repr_shows_only_ids_and_phase() -> None:
    rnd = to_phase(Phase.RESULTS)
    text = repr(rnd) + repr(rnd.result())
    for secret in ("Apple", "Fruit", "fruit_apple", "imposters", "starting_player"):
        assert secret not in text
    assert "r1" in text and "results" in text


def test_constructor_guards() -> None:
    with pytest.raises(ValueError):
        Round(
            round_id="r",
            config=GameConfig(),
            participants=("a", "b", "c"),
            imposters=("a",),
            secret=SecretWord("W", "C"),
            cards={},
            details=ResultDetails(),
            starting_player="a",
        )

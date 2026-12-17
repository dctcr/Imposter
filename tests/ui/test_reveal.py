"""Private reveal protections RP1–RP10 (spec §14.6, §16.4)."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import replace
from typing import Any

import pytest
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QAbstractButton, QApplication, QLabel, QPushButton, QWidget

from imposter.core.round import Phase
from imposter.shared.errors import PhaseError
from tests.ui.conftest import Card, Gui, texts


def configure(gui: Gui, **changes: Any) -> None:
    gui.services.update_config(replace(gui.services.config, **changes))


def hints_on(gui: Gui) -> None:
    gui.services.update_config(gui.services.config.with_mode_option("classic", "hints", True))


def secrets_of(card: Card) -> list[str]:
    """The texts that must not survive the card: the word and every detail line."""
    found = [card.word, *[line for line in card.detail.split("\n") if line]]
    return [s for s in found if s]


# ---------------------------------------------------------------------- RP1, RP4, RP8
@pytest.mark.parametrize("mode", ["classic", "hidden"])
def test_after_hide_no_widget_holds_the_previous_word(gui: Gui, mode: str) -> None:
    configure(gui, mode=mode)
    if mode == "classic":
        hints_on(gui)
    gui.add_players(5)
    gui.start_round()

    def check(card: Card) -> None:
        held = texts(gui.reveal)
        for secret in secrets_of(card):
            assert not any(secret in text for text in held), (secret, held)
        assert not gui.reveal.card.isVisible()

    cards = gui.reveal_all(after_each=check)
    assert len(cards) == 5
    assert any(c.word == "Imposter" for c in cards) == (mode == "classic")
    assert gui.reveal.panels.currentWidget() is gui.reveal.done_panel


def test_reveal_button_names_the_player(gui: Gui) -> None:
    gui.add_players(3)
    gui.start_round()
    name = gui.services.current_handoff().player.name
    assert gui.reveal.reveal_button.text() == f"I'm {name}: show my card"
    assert name in gui.reveal.pass_to.text()


def test_card_text_exists_only_while_revealed(gui: Gui) -> None:
    gui.add_players(3)
    gui.start_round()
    for holder in (gui.reveal.headline, gui.reveal.word, gui.reveal.detail):
        assert holder.text() == ""
    card = gui.show_card()
    assert card.word and card.headline
    gui.hide_card()
    assert [gui.reveal.headline.text(), gui.reveal.word.text(), gui.reveal.detail.text()] == [
        "",
        "",
        "",
    ]


# ---------------------------------------------------------------------- RP2, RP3
def test_click_during_the_600_ms_lockout_does_nothing(make_gui: Callable[..., Gui]) -> None:
    gui = make_gui(fast=False)
    gui.add_players(3)
    started = time.monotonic()  # the lockout starts inside start_round()
    gui.start_round()
    reveal = gui.reveal
    gui.qtbot.mouseClick(reveal.reveal_button, Qt.MouseButton.LeftButton)
    assert gui.services.phase is Phase.HANDOFF
    gui.qtbot.wait(300)
    gui.qtbot.mouseClick(reveal.reveal_button, Qt.MouseButton.LeftButton)
    assert gui.services.phase is Phase.HANDOFF
    gui.qtbot.waitUntil(lambda: not reveal.locked, timeout=3000)
    assert time.monotonic() - started >= 0.6
    gui.qtbot.mouseClick(reveal.reveal_button, Qt.MouseButton.LeftButton)
    assert gui.services.phase is Phase.REVEALED
    gui.hide_card()
    # The next handoff is locked again: a double click on Hide can't show the next card.
    gui.qtbot.mouseClick(reveal.reveal_button, Qt.MouseButton.LeftButton)
    assert gui.services.phase is Phase.HANDOFF


def test_hide_and_reveal_sit_in_different_places(gui: Gui) -> None:
    gui.add_players(3)
    gui.start_round()
    reveal_at = gui.reveal.reveal_button.mapTo(gui.window, gui.reveal.reveal_button.rect().center())
    gui.show_card()
    hide = gui.reveal.hide_button
    hide_rect = hide.rect().translated(hide.mapTo(gui.window, hide.rect().topLeft()))
    assert not hide_rect.contains(reveal_at)


def test_press_during_lockout_cannot_complete_after_it(make_gui: Callable[..., Gui]) -> None:
    gui = make_gui(fast=False)
    gui.add_players(3)
    gui.start_round()
    button = gui.reveal.reveal_button
    QTest.mousePress(button, Qt.MouseButton.LeftButton)
    gui.wait_unlocked()
    QTest.mouseRelease(button, Qt.MouseButton.LeftButton)
    assert gui.services.phase is Phase.HANDOFF


def _send_key(widget: QWidget, key: Qt.Key, *, repeat: bool) -> None:
    for kind in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease):
        event = QKeyEvent(kind, key, Qt.KeyboardModifier.NoModifier, "", repeat)
        QApplication.sendEvent(widget, event)


@pytest.mark.parametrize("key", [Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter])
def test_key_repeat_cannot_reveal_but_a_fresh_press_can(gui: Gui, key: Qt.Key) -> None:
    gui.add_players(3)
    gui.start_round()
    gui.wait_unlocked()
    button = gui.reveal.reveal_button
    button.setFocus()
    for _ in range(5):
        _send_key(button, key, repeat=True)
    assert gui.services.phase is Phase.HANDOFF
    _send_key(button, key, repeat=False)
    assert gui.services.phase is Phase.REVEALED


def test_reveal_button_is_never_a_default_button(gui: Gui) -> None:
    gui.add_players(3)
    gui.start_round()
    gui.wait_unlocked()
    for button in gui.window.findChildren(QPushButton):
        assert not button.autoDefault() and not button.isDefault(), button.objectName()
    gui.window.centralWidget().setFocus()
    QTest.keyClick(gui.window.centralWidget(), Qt.Key.Key_Return)
    assert gui.services.phase is Phase.HANDOFF


# ---------------------------------------------------------------------- RP5
def _deactivate(gui: Gui) -> None:
    other = QWidget()
    gui.qtbot.addWidget(other)
    other.show()
    other.activateWindow()
    gui.qtbot.waitUntil(lambda: not gui.window.isActiveWindow(), timeout=3000)


def _minimize(gui: Gui) -> None:
    gui.window.showMinimized()
    gui.qtbot.waitUntil(lambda: gui.window.isMinimized(), timeout=3000)


def _app_inactive(gui: Gui) -> None:
    app = QApplication.instance()
    assert isinstance(app, QApplication)
    app.applicationStateChanged.emit(Qt.ApplicationState.ApplicationInactive)


@pytest.mark.parametrize("lose_focus", [_deactivate, _minimize, _app_inactive])
def test_focus_loss_conceals_the_card(gui: Gui, lose_focus: Callable[[Gui], None]) -> None:
    gui.add_players(4)
    gui.start_round()
    first = gui.show_card()
    lose_focus(gui)
    assert gui.services.phase is Phase.HANDOFF
    assert gui.services.current_handoff().player.name == first.player  # same player again
    assert not gui.reveal.card_shown
    held = texts(gui.reveal)
    assert not any(secret in text for secret in secrets_of(first) for text in held)


def test_focus_loss_during_a_recheck_returns_to_the_discussion(gui: Gui) -> None:
    gui.add_players(3)
    gui.start_round()
    gui.reveal_all()
    gui.to_discussion()
    gui.click(gui.discussion.recheck_button)
    player = gui.services.discussion_view().turn_order[0]
    gui.click(gui.discussion.findChild(QPushButton, f"recheck-{player.id}"))
    card = gui.show_card()
    _app_inactive(gui)
    assert gui.services.phase is Phase.DISCUSSION
    assert gui.current == "discussion"
    assert not any(s in t for s in secrets_of(card) for t in texts(gui.reveal))


# ---------------------------------------------------------------------- RP6
def test_escape_hides_the_card_before_pausing(gui: Gui) -> None:
    gui.add_players(3)
    gui.start_round()
    card = gui.show_card()
    gui.key(gui.reveal.hide_button, Qt.Key.Key_Escape)
    assert not gui.reveal.card_shown
    assert gui.services.phase is Phase.HANDOFF
    assert not any(s in t for s in secrets_of(card) for t in texts(gui.reveal))
    pause = gui.window.pause
    assert pause.isVisible()
    assert pause.cancel_button.isVisible() and not pause.end_button.isVisible()
    assert not pause.help_button.isVisible()  # no How to play during the reveal (§9.1)
    gui.click(pause.resume_button)
    assert not pause.isVisible()


def test_cancel_from_the_pause_overlay(gui: Gui) -> None:
    gui.add_players(3)
    gui.start_round()
    gui.click(gui.reveal.pause_button)
    gui.dialogs.answer = False
    gui.click(gui.window.pause.cancel_button)
    assert gui.services.phase is Phase.HANDOFF
    gui.dialogs.answer = True
    gui.click(gui.window.pause.cancel_button)
    assert gui.services.phase is None
    assert gui.current == "lobby"


# ---------------------------------------------------------------------- RP7
def test_results_are_unreachable_during_the_reveal(gui: Gui) -> None:
    gui.add_players(3)
    gui.start_round()
    for reveal_card in (False, True):
        if reveal_card:
            gui.show_card()
        assert not gui.navigator.go("results")
        assert not gui.navigator.go("discussion")
        assert gui.current == "reveal"
        with pytest.raises(PhaseError):
            gui.services.show_results()
        assert gui.reveal.findChild(QAbstractButton, "reveal-results") is None
    gui.hide_card()
    gui.reveal_all()
    gui.to_discussion()
    gui.dialogs.answer = False
    gui.click(gui.discussion.results_button)
    assert gui.services.phase is Phase.DISCUSSION
    assert gui.dialogs.asked == ["Reveal the imposter?"]


# ---------------------------------------------------------------------- RP9, RP10
def snapshot(root: QWidget, skip_text: set[str]) -> list[tuple[Any, ...]]:
    """Every widget's type, name, visibility, geometry, style, font, colors and text."""
    rows = []
    for widget in [root, *root.findChildren(QWidget)]:
        name = widget.objectName()
        font = widget.font()
        palette = widget.palette()
        text = widget.text() if isinstance(widget, QLabel | QAbstractButton) else None
        rows.append(
            (
                type(widget).__name__,
                name,
                widget.isVisible(),
                widget.isEnabled(),
                widget.geometry().getRect(),
                widget.property("role"),
                widget.property("variant"),
                widget.styleSheet(),
                font.family(),
                font.weight(),
                None if name == "card-word" else font.pixelSize(),
                palette.windowText().color().name(),
                palette.window().color().name(),
                type(widget.graphicsEffect()).__name__,
                None if name in skip_text else text,
            )
        )
    return rows


def _trees(gui: Gui, skip_text: set[str]) -> tuple[dict[str, list[tuple[Any, ...]]], set[str]]:
    trees: dict[str, list[tuple[Any, ...]]] = {}
    while gui.services.phase is Phase.HANDOFF:
        card = gui.show_card()
        trees[card.player] = snapshot(gui.reveal.card_panel, skip_text)
        gui.hide_card()
    gui.to_discussion()
    gui.to_results()
    imposters = set(gui.results.imposter_names())
    return trees, imposters


def test_hidden_mode_cards_match_property_for_property(gui: Gui) -> None:
    configure(gui, mode="hidden")
    gui.add_players(5)
    gui.start_round()
    trees, imposters = _trees(gui, skip_text={"card-word"})
    regular = [t for name, t in trees.items() if name not in imposters]
    impostor = [t for name, t in trees.items() if name in imposters]
    assert regular and impostor
    for tree in [*regular[1:], *impostor]:
        assert tree == regular[0]


def test_classic_imposter_card_differs_only_in_text(gui: Gui) -> None:
    gui.add_players(5)
    gui.start_round()
    trees, imposters = _trees(gui, skip_text={"card-word", "card-headline"})
    first, *others = trees.values()
    assert imposters
    for tree in others:
        assert tree == first


# ---------------------------------------------------------------------- re-check (FR-R7)
def test_recheck_shows_the_same_card_behind_a_handoff(gui: Gui) -> None:
    gui.add_players(3)
    gui.start_round()
    cards = {c.player: c for c in gui.reveal_all()}
    gui.to_discussion()
    view = gui.services.discussion_view()
    target = view.turn_order[1]
    gui.click(gui.discussion.recheck_button)
    gui.click(gui.discussion.findChild(QPushButton, f"recheck-{target.id}"))
    assert gui.current == "reveal" and gui.services.phase is Phase.PEEK_HANDOFF
    assert gui.reveal.back_button.isVisible()
    assert gui.reveal.progress.text() == "Re-check a card"
    gui.click(gui.reveal.back_button)
    assert gui.current == "discussion" and gui.services.phase is Phase.DISCUSSION

    gui.click(gui.discussion.recheck_button)
    gui.click(gui.discussion.findChild(QPushButton, f"recheck-{target.id}"))
    again = gui.show_card()
    original = cards[target.name]
    assert (again.headline, again.word, again.detail) == (
        original.headline,
        original.word,
        original.detail,
    )
    gui.hide_card()
    assert gui.current == "discussion" and gui.services.phase is Phase.DISCUSSION
    assert not any(s in t for s in secrets_of(again) for t in texts(gui.reveal))


def test_escape_during_a_recheck_returns_to_the_discussion(gui: Gui) -> None:
    gui.add_players(3)
    gui.start_round()
    gui.reveal_all()
    gui.to_discussion()
    player = gui.services.discussion_view().turn_order[0]
    gui.click(gui.discussion.recheck_button)
    gui.click(gui.discussion.findChild(QPushButton, f"recheck-{player.id}"))
    gui.key(gui.reveal.reveal_button, Qt.Key.Key_Escape)
    assert gui.current == "discussion" and gui.services.phase is Phase.DISCUSSION


# ---------------------------------------------------------------------- recovery (§15.6)
def test_error_recovery_never_shows_a_card(gui: Gui) -> None:
    gui.add_players(3)
    gui.start_round()
    card = gui.show_card()
    gui.window.recover_from_error("Traceback: boom")
    assert gui.current == "lobby"
    assert gui.services.phase is None
    assert gui.dialogs.errors == ["Traceback: boom"]
    assert not any(s in t for s in secrets_of(card) for t in texts(gui.reveal))


def test_the_ground_follows_the_phase(gui: Gui) -> None:
    """Spec §14.2: the stage while one person should look, the plain ground afterwards."""
    gui.add_players(3)
    gui.start_round()
    while gui.services.phase is Phase.HANDOFF:
        assert gui.reveal.property("ground") == "stage"
        gui.show_card()
        assert gui.reveal.property("ground") == "stage"
        gui.hide_card()
    assert gui.reveal.property("ground") == ""

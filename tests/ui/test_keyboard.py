"""A whole game with the keyboard alone (AC-14): every control a round needs is reachable
with Tab and works with Return or Space. Keys go to whichever widget has focus."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from imposter.core.round import Phase
from tests.app.helpers import NAMES
from tests.ui.conftest import Gui, settle


def focused(gui: Gui) -> QWidget:
    widget = QApplication.focusWidget()
    assert widget is not None and gui.window.isAncestorOf(widget), "focus left the window"
    return widget


def press(gui: Gui, key: Qt.Key) -> None:
    QTest.keyClick(focused(gui), key)
    settle()


def tab_to(gui: Gui, target: QWidget, limit: int = 80) -> None:
    """Press Tab until ``target`` has focus; fail if it is not in the tab chain."""
    for _ in range(limit):
        if focused(gui) is target:
            return
        press(gui, Qt.Key.Key_Tab)
    raise AssertionError(f"{target.objectName() or target!r} is not reachable with Tab")


def type_text(gui: Gui, text: str) -> None:
    QTest.keyClicks(focused(gui), text)
    settle()


def test_a_full_game_with_the_keyboard_alone(gui: Gui) -> None:
    gui.dialogs.answer = True  # confirmations are answered (their own keys are Qt's)
    assert gui.current == "main_menu"
    tab_to(gui, gui.menu.play)
    press(gui, Qt.Key.Key_Return)
    assert gui.current == "lobby"

    tab_to(gui, gui.lobby.add_field)
    for name in NAMES[:4]:
        type_text(gui, name)
        press(gui, Qt.Key.Key_Return)  # adds the player and keeps focus in the field
    assert len(gui.services.lobby_view().players) == 4

    for round_number in range(2):
        if round_number == 0:
            tab_to(gui, gui.lobby.start)
            press(gui, Qt.Key.Key_Return)
        assert gui.current == "reveal"
        seen = 0
        while gui.services.phase is Phase.HANDOFF:
            gui.wait_unlocked()
            tab_to(gui, gui.reveal.reveal_button)
            press(gui, Qt.Key.Key_Space)
            assert gui.reveal.card_shown
            tab_to(gui, gui.reveal.hide_button)
            press(gui, Qt.Key.Key_Return)
            assert not gui.reveal.card_shown
            seen += 1
        assert seen == 4
        tab_to(gui, gui.reveal.start_discussion)
        press(gui, Qt.Key.Key_Return)
        assert gui.current == "discussion"

        tab_to(gui, gui.discussion.results_button)
        press(gui, Qt.Key.Key_Return)
        assert gui.current == "results"
        gui.results.finish_stagger()
        if round_number == 0:
            tab_to(gui, gui.results.play_again)
            press(gui, Qt.Key.Key_Return)  # straight into the next round
    assert gui.dialogs.errors == []
    assert len(gui.services.lobby_view().players) == 4


def test_escape_pauses_and_resumes_with_keys(gui: Gui) -> None:
    gui.add_players(3)
    gui.start_round()
    press(gui, Qt.Key.Key_Escape)
    assert gui.window.pause.isVisible()
    tab_to(gui, gui.window.pause.resume_button)
    press(gui, Qt.Key.Key_Return)
    assert not gui.window.pause.isVisible()
    assert gui.current == "reveal" and gui.services.phase is Phase.HANDOFF

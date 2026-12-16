"""GUI fixtures (spec §16.4): a real window over fixture content, driven like a player."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from typing import Any, TypeVar, cast

import pytest
import shiboken6
from PySide6.QtCore import QEvent, QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QCheckBox,
    QLabel,
    QLineEdit,
    QRadioButton,
    QWidget,
)
from pytestqt.qtbot import QtBot

from imposter.app.services import AppServices
from imposter.core.round import Phase
from imposter.persistence.model import Theme
from imposter.ui.navigator import Navigator, Screen
from imposter.ui.screens import build_screens
from imposter.ui.screens.custom_word import CustomWordScreen
from imposter.ui.screens.discussion import DiscussionScreen
from imposter.ui.screens.game_options import GameOptionsScreen
from imposter.ui.screens.lobby import LobbyScreen
from imposter.ui.screens.main_menu import MainMenuScreen
from imposter.ui.screens.results import ResultsScreen
from imposter.ui.screens.reveal import RevealScreen
from imposter.ui.screens.settings import SettingsScreen
from imposter.ui.theme.fonts import load_fonts
from imposter.ui.theme.manager import ThemeManager
from imposter.ui.window import MainWindow
from tests.app.helpers import NAMES, open_services

W = TypeVar("W", bound=QWidget)


@cache
def bundled_font() -> str:
    """The font the game ships with, registered once. Without it the tests would measure
    the test platform's fallback font, which no player sees (on Windows that is a bitmap
    font with its own sizes)."""
    return load_fonts()


@dataclass
class Dialogs:
    """Stands in for confirmation dialogs and the error dialog."""

    answer: bool = True
    asked: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def confirm(self, title: str, question: str, accept: str) -> bool:
        self.asked.append(title)
        return self.answer

    def error(self, details: str) -> None:
        self.errors.append(details)


@dataclass
class Card:
    """What one player saw."""

    player: str
    headline: str
    word: str
    detail: str


def texts(root: QWidget) -> list[str]:
    """Every text a widget tree holds: labels, buttons, fields, accessible names, tooltips."""
    found: list[str] = []
    for widget in [root, *root.findChildren(QWidget)]:
        if isinstance(widget, QLabel | QAbstractButton | QLineEdit):
            found.append(widget.text())
        found.extend((widget.accessibleName(), widget.accessibleDescription(), widget.toolTip()))
    return [t for t in found if t]


def settle() -> None:
    """Run pending work: Qt shows widgets added to a visible layout via a queued call."""
    QApplication.processEvents()


class Gui:
    """A main window plus helpers that drive it through its widgets."""

    def __init__(self, window: MainWindow, qtbot: QtBot, dialogs: Dialogs) -> None:
        self.window = window
        self.qtbot = qtbot
        self.dialogs = dialogs

    # ------------------------------------------------------------------ access
    @property
    def services(self) -> AppServices:
        return self.window.services

    @property
    def navigator(self) -> Navigator:
        return self.window.navigator

    @property
    def current(self) -> str:
        return self.navigator.current_name

    def screen(self, name: str) -> Screen:
        return self.navigator.screen(name)

    @property
    def menu(self) -> MainMenuScreen:
        return cast(MainMenuScreen, self.screen("main_menu"))

    @property
    def lobby(self) -> LobbyScreen:
        return cast(LobbyScreen, self.screen("lobby"))

    @property
    def options(self) -> GameOptionsScreen:
        return cast(GameOptionsScreen, self.screen("game_options"))

    @property
    def custom(self) -> CustomWordScreen:
        return cast(CustomWordScreen, self.screen("custom_word"))

    @property
    def reveal(self) -> RevealScreen:
        return cast(RevealScreen, self.screen("reveal"))

    @property
    def discussion(self) -> DiscussionScreen:
        return cast(DiscussionScreen, self.screen("discussion"))

    @property
    def results(self) -> ResultsScreen:
        return cast(ResultsScreen, self.screen("results"))

    @property
    def settings(self) -> SettingsScreen:
        return cast(SettingsScreen, self.screen("settings"))

    def find(self, kind: type[W], name: str, root: QWidget | None = None) -> W:
        """The one visible widget of a type with this object name (under ``root``)."""
        base = root or self.window
        found = [w for w in base.findChildren(kind, name) if w.isVisible()]
        assert len(found) == 1, f"{len(found)} visible {kind.__name__} named {name!r}"
        return found[0]

    def button(self, name: str, root: QWidget | None = None) -> QAbstractButton:
        return self.find(QAbstractButton, name, root)

    # ------------------------------------------------------------------ input
    def click(self, widget: QWidget) -> None:
        """A real mouse click, then the event loop runs on (as it would for a player)."""
        assert widget.isVisible(), f"{widget.objectName()} is not visible"
        pos = QPoint()  # the center
        if isinstance(widget, QCheckBox | QRadioButton):
            pos = QPoint(8, widget.height() // 2)  # the indicator: not the whole row is clickable
        QTest.mouseClick(widget, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, pos)
        settle()

    def key(
        self, widget: QWidget, key: Qt.Key, modifier: Any = Qt.KeyboardModifier.NoModifier
    ) -> None:
        QTest.keyClick(widget, key, modifier)
        settle()

    def type_into(self, field_: QLineEdit, text: str, enter: bool = True) -> None:
        field_.setFocus()
        field_.selectAll()
        QTest.keyClicks(field_, text)
        settle()
        if enter:
            self.key(field_, Qt.Key.Key_Return)

    # ------------------------------------------------------------------ flows
    def to_lobby(self) -> LobbyScreen:
        if self.current != "lobby":
            assert self.navigator.go("lobby")
        return self.lobby

    def add_players(self, count: int, names: tuple[str, ...] = NAMES) -> None:
        lobby = self.to_lobby()
        for name in names[:count]:
            self.type_into(lobby.add_field, name)
        assert len(lobby.rows()) >= count

    def start_round(self) -> None:
        lobby = self.to_lobby()
        assert lobby.start.isEnabled(), lobby.issues.texts()
        self.click(lobby.start)
        assert self.current == "reveal"

    def wait_unlocked(self) -> None:
        self.qtbot.waitUntil(lambda: not self.reveal.locked, timeout=3000)

    def show_card(self) -> Card:
        reveal = self.reveal
        self.wait_unlocked()
        name = self.services.current_handoff().player.name
        self.click(reveal.reveal_button)
        assert reveal.card_shown
        return Card(name, reveal.headline.text(), reveal.word.text(), reveal.detail.text())

    def hide_card(self) -> None:
        self.click(self.reveal.hide_button)

    def reveal_all(self, after_each: Callable[[Card], None] | None = None) -> list[Card]:
        cards = []
        while self.services.phase is Phase.HANDOFF:
            card = self.show_card()
            cards.append(card)
            self.hide_card()
            if after_each is not None:
                after_each(card)
        return cards

    def to_discussion(self) -> None:
        assert self.reveal.panels.currentWidget() is self.reveal.done_panel
        self.click(self.reveal.start_discussion)
        assert self.current == "discussion"

    def to_results(self) -> None:
        self.dialogs.answer = True
        self.click(self.discussion.results_button)
        assert self.current == "results"
        self.results.finish_stagger()

    def play_round(self) -> list[Card]:
        self.start_round()
        cards = self.reveal_all()
        self.to_discussion()
        self.to_results()
        return cards


@pytest.fixture
def dialogs() -> Dialogs:
    return Dialogs()


@pytest.fixture
def make_gui(qtbot: QtBot, tmp_path: Path, dialogs: Dialogs) -> Iterator[Callable[..., Gui]]:
    """Build windows: ``make_gui(theme=..., seed=..., data_dir=...)``."""
    windows: list[MainWindow] = []
    managers: list[ThemeManager] = []

    def make(
        *,
        theme: Theme = Theme.LIGHT,
        seed: int = 1,
        data_dir: Path | None = None,
        services: AppServices | None = None,
        fast: bool = True,
    ) -> Gui:
        if services is None:
            services = open_services(data_dir or tmp_path / "data", seed=seed)
        app = QApplication.instance()
        assert isinstance(app, QApplication)
        manager = ThemeManager(app, theme, font_family=bundled_font())
        managers.append(manager)
        manager.apply()
        window = MainWindow(
            services, manager, animations=False, confirm=dialogs.confirm, error=dialogs.error
        )
        window.add_screens(build_screens(window))
        qtbot.addWidget(window)
        windows.append(window)
        window.resize(1100, 760)
        window.navigator.go("main_menu")
        window.show()
        window.activateWindow()
        qtbot.waitActive(window)
        if fast:
            cast(RevealScreen, window.navigator.screen("reveal")).lockout_ms = 1
        return Gui(window, qtbot, dialogs)

    yield make
    for window in windows:
        if shiboken6.isValid(window):
            window.shutdown()
            window.close()
            window.deleteLater()
    for manager in managers:
        manager.deleteLater()
    # Delete them now: a lingering window would be re-styled (slowly) by the next test's theme.
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


@pytest.fixture
def gui(make_gui: Callable[..., Gui]) -> Gui:
    return make_gui()

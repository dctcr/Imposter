"""A seeded random walk through the real window (M5 GUI integration).

The walk is deterministic: a seed always takes the same path, on any machine. Nothing it
decides may depend on wall-clock time, so it waits out the reveal lockout as a player would,
finishes the results stagger, gives the discussion timer a fake clock and keeps toasts up
until the app replaces or withdraws them.

Any visible, enabled control may be used next: buttons, text fields (valid and invalid
text), Escape, Return, focus loss, confirmations answered either way, and closing the
window, which is then opened again on the same data. After every step the window must agree
with the services, no error dialog may have appeared, and no word, hint or alias may be on
screen except on a card being shown, on the results, or in the custom-word form.
"""

from __future__ import annotations

import json
import random
import re
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QAbstractButton, QLabel, QLineEdit, QWidget

from imposter.app.services import AppServices
from imposter.core.round import Phase
from tests.app.helpers import open_services
from tests.conftest import VALID_CONTENT, FakeMonotonic
from tests.ui.conftest import Gui, settle

pytestmark = pytest.mark.slow

CARD_PHASES = {Phase.HANDOFF, Phase.REVEALED, Phase.PEEK_HANDOFF, Phase.PEEK_REVEALED}
SHOWN = {Phase.REVEALED, Phase.PEEK_REVEALED}
NAMES = (
    "Zephyrine", "Quillon", "Marisol", "Thaddeus", "Ottoline", "Bramwell", "Ida", "Lionel",
    "Wen", "", "   ", "N" * 30, "Zephyrine",
)  # fmt: skip
CUSTOM_TEXTS = ("Lighthouse", "Coast", "Windmill", "Harbor", "Places", "", "W" * 50)
WEIGHTS = {
    # Lean toward playing, so the walk reaches rounds often ...
    "play": 4.0,
    "start": 8.0,
    "reveal": 12.0,
    "hide": 12.0,
    "start-discussion": 8.0,
    "reveal-results": 4.0,
    "play-again": 4.0,
    "done": 3.0,
    "back": 2.0,
    "back-to-lobby": 2.0,
    # ... and away from what empties the lobby, only repaints or ends the walk
    # (restyling takes ~0.8 s).
    "remove": 0.3,
    "playing": 0.5,
    "quit": 0.1,
    "theme-light": 0.1,
    "theme-dark": 0.1,
    "theme-system": 0.1,
}


def fixture_secrets() -> set[str]:
    found: set[str] = set()
    for path in VALID_CONTENT.glob("*.json"):
        for entry in json.loads(path.read_text())["words"]:
            found.add(entry["word"])
            found.update(entry.get("hints", []))
            found.update(entry.get("aliases", []))
    return found | {t for t in CUSTOM_TEXTS if t.strip()}


SECRETS = re.compile(
    r"\b("
    + "|".join(re.escape(s) for s in sorted(fixture_secrets(), key=len, reverse=True))
    + r")\b"
)


def visible_texts(root: QWidget) -> Iterator[tuple[QWidget, str]]:
    for widget in root.findChildren(QWidget):
        if not widget.isVisible():
            continue
        if isinstance(widget, QLabel | QAbstractButton | QLineEdit):
            yield widget, widget.text()
        yield widget, widget.accessibleName()
        yield widget, widget.accessibleDescription()
        yield widget, widget.toolTip()


class Walker:
    def __init__(self, make_gui: Callable[..., Gui], data_dir: Path, seed: int) -> None:
        self.rng = random.Random(seed)
        self.make_gui = make_gui
        self.data_dir = data_dir
        self.opened = 0
        self.closes = 0
        self.rounds = 0
        self.screens: set[str] = set()
        self.guests = 0
        self.gui = self.open()

    def open(self) -> Gui:
        self.opened += 1
        services = open_services(
            self.data_dir, seed=self.rng.randrange(10**6), ids_start=10_000 * self.opened
        )
        gui = self.make_gui(services=services)
        gui.settings.open_folder = lambda url: True  # never launch a file manager
        gui.discussion.clock = FakeMonotonic()  # the timer never runs out mid-walk
        toast = gui.window.toast
        show = toast.show_message
        toast.show_message = lambda text, action=None, callback=None, timeout_ms=0: show(  # type: ignore[method-assign]
            text, action, callback, timeout_ms=24 * 3600 * 1000
        )
        return gui

    def take_time_out(self) -> None:
        """Make the next decision independent of how fast this machine is."""
        gui = self.gui
        if gui.current == "reveal" and gui.reveal.locked:
            gui.wait_unlocked()  # a player waits out the lockout too
        if gui.current == "results":
            gui.results.finish_stagger()

    @staticmethod
    def snapshot(services: AppServices) -> tuple[object, ...]:
        players = [(p.id, p.name, p.active) for p in services.lobby_view().players]
        return players, services.config

    # ------------------------------------------------------------------ actions
    def candidates(self) -> list[QAbstractButton]:
        window = self.gui.window
        root: QWidget = window.pause if window.pause.isVisible() else window
        return [
            b
            for b in root.findChildren(QAbstractButton)
            if b.isVisible() and b.isEnabled() and (root is not window or not _in_pause(b, window))
        ]

    def click_something(self) -> None:
        buttons = self.candidates()
        if not buttons:
            QTest.qWait(3)  # e.g. the reveal lockout
            return
        weights = [WEIGHTS.get(b.objectName(), 1.0) for b in buttons]
        self.gui.click(self.rng.choices(buttons, weights)[0])

    def type_something(self) -> None:
        window = self.gui.window
        if window.pause.isVisible():
            return
        fields = [
            f
            for f in window.findChildren(QLineEdit)
            if f.isVisible() and f.isEnabled() and not f.isReadOnly()
        ]
        if not fields:
            return
        field_ = self.rng.choice(fields)
        texts = CUSTOM_TEXTS if self.gui.current == "custom_word" else NAMES
        self.gui.type_into(field_, self.rng.choice(texts), enter=self.rng.random() < 0.7)

    def add_guest(self) -> None:
        """Keep the lobby stocked: a fresh valid name, as a host would add."""
        self.guests += 1
        self.gui.type_into(self.gui.lobby.add_field, f"Guest {self.guests}")

    def escape(self) -> None:
        self.gui.key(self.gui.window, Qt.Key.Key_Escape)

    def press_return(self) -> None:
        focus = self.gui.window.focusWidget() or self.gui.window
        self.gui.key(focus, Qt.Key.Key_Return)

    def lose_focus(self) -> None:
        self.gui.window.focus_lost()
        settle()

    def close(self) -> None:
        before = self.snapshot(self.gui.services)
        self.gui.window.close()
        settle()
        if self.gui.window.isVisible():
            assert self.gui.services.phase not in (None, Phase.RESULTS)  # refused mid-round
            return
        self.reopen(before)

    def reopen(self, before: tuple[object, ...]) -> None:
        self.closes += 1
        self.gui = self.open()
        assert self.gui.current == "main_menu"
        assert self.gui.services.phase is None
        assert self.snapshot(self.gui.services) == before

    # ------------------------------------------------------------------ checks
    def check(self) -> None:
        gui = self.gui
        assert gui.dialogs.errors == []
        phase = gui.services.phase
        current = gui.current
        self.screens.add(current)
        assert current in gui.navigator.names
        all_seen = gui.reveal.panels.currentWidget() is gui.reveal.done_panel
        if current == "reveal":
            assert phase in CARD_PHASES or (phase is Phase.DISCUSSION and all_seen)
        if current == "discussion":
            assert phase is Phase.DISCUSSION
        if current == "results":
            assert phase is Phase.RESULTS
        if phase in CARD_PHASES:
            assert current == "reveal"
        if phase is Phase.DISCUSSION:
            assert current in ("discussion", "how_to_play") or (current == "reveal" and all_seen)
        shown = current == "reveal" and gui.reveal.card_shown
        assert shown == (phase in SHOWN)
        if shown or current in ("results", "custom_word"):
            return
        for widget, text in visible_texts(gui.window):
            match = SECRETS.search(text)
            assert match is None, f"{match.group()!r} visible on {current} in {widget!r}"

    # ------------------------------------------------------------------ driver
    def step(self) -> None:
        self.take_time_out()
        gui = self.gui
        gui.dialogs.answer = self.rng.random() < 0.75
        phase_before = gui.services.phase
        actions: tuple[tuple[Callable[[], None], float], ...] = (
            (self.click_something, 70),
            (self.type_something, 14),
            (self.escape, 4),
            (self.press_return, 3),
            (self.lose_focus, 4),
            (self.close, 0.4),
        )
        action = self.rng.choices([a for a, _ in actions], [w for _, w in actions])[0]
        lobby_open = gui.current == "lobby" and not gui.window.pause.isVisible()
        if lobby_open and gui.services.lobby_view().active_count < 4 and self.rng.random() < 0.6:
            action = self.add_guest
        action()
        if not self.gui.window.isVisible() and self.gui is gui:  # "Quit" on the main menu
            self.reopen(self.snapshot(gui.services))
        if phase_before not in CARD_PHASES and self.gui.services.phase in CARD_PHASES:
            self.rounds += 1
        self.check()


def _in_pause(widget: QWidget, window: QWidget) -> bool:
    parent = widget.parentWidget()
    while parent is not None and parent is not window:
        if parent.objectName() == "PauseOverlay":
            return True
        parent = parent.parentWidget()
    return False


@pytest.mark.parametrize("seed", [7, 8, 9])
def test_random_walk(make_gui: Callable[..., Gui], tmp_path: Path, seed: int) -> None:
    walker = Walker(make_gui, tmp_path / "data", seed)
    # Start from a playable lobby so the walk reaches rounds early.
    walker.gui.add_players(4)
    for step in range(500):
        if step == 250:  # at least one close and reopen, whatever the walk did
            walker.gui.dialogs.answer = True
            walker.close()
            walker.check()
        walker.step()
    assert walker.rounds >= 5, walker.rounds
    assert walker.closes >= 1
    assert {"lobby", "reveal", "discussion", "results"} <= walker.screens, walker.screens

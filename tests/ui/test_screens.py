"""Every screen renders in both themes; every control has a name (spec §14.7, §16.4)."""

from __future__ import annotations

from collections.abc import Callable

import pytest
from PySide6.QtWidgets import QAbstractButton, QComboBox, QLineEdit, QWidget

from imposter.persistence.model import Theme
from tests.ui.conftest import Gui

ALL_SCREENS = (
    "main_menu",
    "how_to_play",
    "settings",
    "lobby",
    "game_options",
    "custom_word",
    "reveal",
    "discussion",
    "results",
)


def visit_every_screen(gui: Gui, visit: Callable[[str], None]) -> list[str]:
    """Walk the app the way a group would, calling ``visit`` on each screen once."""
    seen: list[str] = []

    def here() -> None:
        if gui.current not in seen:
            seen.append(gui.current)
            visit(gui.current)

    here()
    gui.click(gui.button("how-to-play"))
    here()
    gui.click(gui.button("back"))
    gui.click(gui.button("settings"))
    here()
    gui.click(gui.button("back"))
    gui.click(gui.menu.play)
    here()
    gui.add_players(4)
    gui.click(gui.button("change"))
    here()
    gui.click(gui.options.done)
    gui.click(gui.lobby.custom)
    here()
    gui.click(gui.button("cancel"))
    gui.start_round()
    here()
    gui.reveal_all()
    gui.to_discussion()
    here()
    gui.to_results()
    here()
    return seen


def unnamed_controls(screen: QWidget) -> list[str]:
    """Visible controls a screen reader could not name."""
    missing = []
    for widget in screen.findChildren(QWidget):
        if not widget.isVisible():
            continue
        if isinstance(widget, QAbstractButton):
            name = widget.accessibleName() or widget.text()
        elif isinstance(widget, QLineEdit):
            if isinstance(widget.parentWidget(), QComboBox):
                continue  # an editable combo box's own field: the combo box carries the name
            name = widget.accessibleName()
        elif isinstance(widget, QComboBox):
            name = widget.accessibleName()
        else:
            continue
        if not name.strip():
            missing.append(f"{type(widget).__name__}#{widget.objectName()}")
    return missing


@pytest.mark.parametrize("theme", [Theme.LIGHT, Theme.DARK])
def test_every_screen_renders(make_gui: Callable[..., Gui], theme: Theme) -> None:
    gui = make_gui(theme=theme)

    def render(name: str) -> None:
        image = gui.window.grab().toImage()
        assert not image.isNull(), name
        assert image.width() >= 720 and image.height() >= 540
        # Not a blank frame: a rendered screen has more than a couple of colors.
        sample = {
            image.pixel(x, y)
            for x in range(0, image.width(), 37)
            for y in range(0, image.height(), 29)
        }
        assert len(sample) > 2, f"{name} looks blank"

    assert visit_every_screen(gui, render) == list(ALL_SCREENS)


def test_every_visible_control_has_an_accessible_name(gui: Gui) -> None:
    problems: dict[str, list[str]] = {}

    def check(name: str) -> None:
        missing = unnamed_controls(gui.screen(name))
        if missing:
            problems[name] = missing

    visit_every_screen(gui, check)
    assert problems == {}


def test_all_screens_are_registered(gui: Gui) -> None:
    assert sorted(gui.navigator.names) == sorted(ALL_SCREENS)

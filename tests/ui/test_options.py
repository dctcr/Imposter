"""Game options: every change is saved at once; invalid setups explain themselves (§13.4)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtWidgets import QCheckBox

from imposter.content.model import Difficulty
from imposter.core.config import CategoryWeighting, Strategy
from imposter.ui.screens.game_options import GameOptionsScreen
from tests.app.helpers import open_services
from tests.ui.conftest import Gui

SEVEN = ("Avery", "Blake", "Casey", "Devon", "Emery", "Finley", "Gray")


def options(gui: Gui, players: int = 4) -> GameOptionsScreen:
    gui.add_players(players, SEVEN)
    gui.click(gui.button("change"))
    assert gui.current == "game_options"
    return gui.options


def test_mode_change_is_saved_immediately(make_gui: Callable[..., Gui], tmp_path: Path) -> None:
    gui = make_gui(data_dir=tmp_path / "d")
    screen = options(gui)
    gui.click(screen.mode_buttons["hidden"])
    assert gui.services.config.mode == "hidden"
    assert screen.mode_buttons["hidden"].isChecked()
    assert not screen.mode_buttons["classic"].isChecked()
    reopened = open_services(tmp_path / "d")  # what a restart would load
    assert reopened.config.mode == "hidden"


def test_hidden_mode_explains_that_hints_do_not_apply(gui: Gui) -> None:
    screen = options(gui)
    hints = gui.find(QCheckBox, "option-hints", screen.options_box)
    assert hints.isEnabled() and not screen.mode_note.isVisible()
    gui.click(screen.mode_buttons["hidden"])
    hints = gui.find(QCheckBox, "option-hints", screen.options_box)
    assert not hints.isEnabled()
    assert screen.mode_note.isVisible() and "Hidden" in screen.mode_note.text()


def test_classic_hints_toggle(gui: Gui) -> None:
    screen = options(gui)
    gui.click(gui.find(QCheckBox, "option-hints", screen.options_box))
    assert gui.services.config.options_for("classic")["hints"] is True
    assert "Hints on" in (gui.to_lobby().summary.text())


def test_imposter_stepper_respects_the_maximum(gui: Gui) -> None:
    screen = options(gui, players=7)  # at most ⌊(7−1)/2⌋ = 3
    stepper = screen.imposters
    assert stepper.value() == 1 and not stepper.minus.isEnabled()
    gui.click(stepper.plus)
    gui.click(stepper.plus)
    assert gui.services.config.imposter_count == 3
    assert not stepper.plus.isEnabled()
    assert "Maximum 3" in screen.imposter_info.text()
    gui.click(stepper.minus)
    assert gui.services.config.imposter_count == 2


def test_empty_category_selection_offers_all_categories(gui: Gui) -> None:
    screen = options(gui)
    assert all(not chip.isEnabled() for chip in screen.category_buttons.values())
    gui.click(screen.all_categories)
    assert all(chip.isEnabled() for chip in screen.category_buttons.values())
    for category_id in list(screen.category_buttons):
        gui.click(screen.category_buttons[category_id])
    assert gui.services.config.categories.selected == ()
    fix = gui.button("fix-G08", screen)
    assert fix.text() == "Use all categories"
    gui.click(fix)
    assert gui.services.config.categories.use_all
    assert screen.all_categories.isChecked()


def test_one_category(gui: Gui) -> None:
    screen = options(gui)
    gui.click(screen.all_categories)
    gui.click(screen.category_buttons["tools"])
    assert gui.services.config.categories.selected == ("fruit",)
    assert screen.pool_note.text() == "6 words available"


def test_no_difficulty_offers_every_difficulty(gui: Gui) -> None:
    screen = options(gui)
    for chip in screen.difficulty_buttons.values():
        gui.click(chip)
    assert gui.services.config.difficulties == frozenset()
    gui.click(gui.button("fix-G04", screen))
    assert gui.services.config.difficulties == frozenset(Difficulty)
    assert all(chip.isChecked() for chip in screen.difficulty_buttons.values())


def test_timer_and_cards(gui: Gui) -> None:
    screen = options(gui)
    assert not screen.timer_length.isEnabled()
    gui.click(screen.timer_on)
    assert gui.services.config.timer.enabled and screen.timer_length.isEnabled()
    screen.timer_length.setCurrentIndex(screen.timer_length.findData(120))
    assert gui.services.config.timer.seconds == 120
    shown = gui.services.config.show_category
    gui.click(screen.show_category)
    assert gui.services.config.show_category is not shown


def test_weighting_and_strategy(gui: Gui) -> None:
    screen = options(gui)
    gui.click(screen.weighting_buttons[CategoryWeighting.EQUAL_WORD])
    assert gui.services.config.weighting is CategoryWeighting.EQUAL_WORD
    gui.click(screen.strategy_buttons[Strategy.RANDOM])
    assert gui.services.config.selection.strategy is Strategy.RANDOM


def test_showing_the_screen_changes_nothing(make_gui: Callable[..., Gui], tmp_path: Path) -> None:
    gui = make_gui(data_dir=tmp_path / "d")
    gui.add_players(4)
    settings = tmp_path / "d" / "settings.v1.json"
    before = settings.read_bytes() if settings.exists() else None
    config = gui.services.config
    gui.click(gui.button("change"))
    gui.options.refresh()
    gui.click(gui.options.done)
    assert gui.current == "lobby"
    assert gui.services.config == config
    assert (settings.read_bytes() if settings.exists() else None) == before

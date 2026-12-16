"""Whole games through the GUI: rounds, results, replay, restarts, exits and errors."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QEvent

from imposter.core.round import Phase
from imposter.persistence.model import Theme
from tests.ui.conftest import Gui, texts


def test_full_game_and_play_again(gui: Gui) -> None:
    gui.add_players(5)
    cards = gui.play_round()
    assert len(cards) == 5
    imposters = [c.player for c in cards if c.headline == "You are the"]
    crew_words = {c.word for c in cards if c.headline == "Your word is"}
    result = gui.services.result_view()
    assert gui.results.imposter_names() == [p.name for p in result.imposters] == imposters
    assert gui.results.title.text() == "The imposter was…"
    assert {gui.results.word.text()} == crew_words
    assert gui.results.play_again.isEnabled()
    gui.click(gui.results.play_again)
    assert gui.current == "reveal" and gui.services.phase is Phase.HANDOFF
    # Leaving the results forgot them (RP8).
    assert not any(name in texts(gui.results) for name in imposters)
    assert gui.results.word.text() == ""


def test_many_rounds_in_a_row(gui: Gui) -> None:
    gui.add_players(4)
    imposters = []
    for _ in range(6):
        gui.play_round()
        imposters.append(tuple(gui.results.imposter_names()))
        gui.click(gui.button("back-to-lobby", gui.results))
        assert gui.current == "lobby" and gui.services.phase is None
    assert all(len(names) == 1 for names in imposters)
    assert len(set(imposters)) >= 2  # balanced selection spreads the role around


def test_main_menu_from_the_results(gui: Gui) -> None:
    gui.add_players(3)
    gui.play_round()
    gui.click(gui.button("main-menu", gui.results))
    assert gui.current == "main_menu" and gui.services.phase is None


def test_play_again_explains_a_blocked_setup(gui: Gui) -> None:
    gui.add_players(3)
    gui.play_round()
    gui.services.leave_results()  # (another way to reach an idle state)
    gui.to_lobby()
    gui.click(gui.lobby.rows()[0].playing)  # only two left playing
    assert not gui.lobby.start.isEnabled()
    assert gui.lobby.issues.texts()


def test_a_restart_keeps_players_settings_and_history(
    make_gui: Callable[..., Gui], tmp_path: Path
) -> None:
    data = tmp_path / "data"
    first = make_gui(data_dir=data, seed=3)
    first.add_players(4)
    first.click(first.button("change"))
    first.click(first.options.mode_buttons["hidden"])
    first.click(first.options.done)
    first.play_round()
    first.click(first.button("back-to-lobby", first.results))
    first.window.close()
    second = make_gui(data_dir=data, seed=3)
    second.to_lobby()
    assert len(second.lobby.rows()) == 4
    assert second.services.config.mode == "hidden"
    assert second.lobby.summary.text().startswith("Hidden")


def test_closing_during_a_round_asks_first(gui: Gui) -> None:
    gui.add_players(3)
    gui.start_round()
    gui.show_card()
    gui.dialogs.answer = False
    gui.window.close()
    assert gui.window.isVisible()
    assert gui.dialogs.asked == ["Leave the game?"]
    assert gui.services.phase is Phase.REVEALED
    gui.dialogs.answer = True
    gui.window.close()
    assert not gui.window.isVisible()
    assert gui.services.phase is None  # the round was cancelled, not shown
    assert not gui.reveal.card_shown and gui.reveal.word.text() == ""


def test_closing_on_the_menu_asks_nothing(gui: Gui) -> None:
    gui.window.close()
    assert not gui.window.isVisible() and gui.dialogs.asked == []


def test_closing_saves_the_window_size(make_gui: Callable[..., Gui], tmp_path: Path) -> None:
    data = tmp_path / "data"
    first = make_gui(data_dir=data)
    first.window.resize(900, 640)
    first.window.close()
    second = make_gui(data_dir=data)
    window = second.services.preferences.window
    assert (window.width, window.height) == (900, 640)


def test_notices_appear_on_the_main_menu(make_gui: Callable[..., Gui], tmp_path: Path) -> None:
    data = tmp_path / "data"
    data.mkdir()
    (data / "settings.json").write_text("{ not json", encoding="utf-8")
    gui = make_gui(data_dir=data)
    assert gui.current == "main_menu"
    banners = gui.menu.banner_texts()
    assert len(banners) == 1, "a damaged settings file is reported once"
    assert gui.menu.notices.isVisible()
    assert gui.services.config.mode == "classic"  # defaults are used


def test_error_recovery_returns_to_the_lobby(gui: Gui) -> None:
    gui.add_players(3)
    gui.start_round()
    gui.reveal_all()
    gui.to_discussion()
    gui.window.recover_from_error("Traceback: boom")
    assert gui.current == "lobby" and gui.services.phase is None
    assert gui.dialogs.errors == ["Traceback: boom"]
    gui.start_round()  # the app is usable again
    assert gui.current == "reveal"


def test_dark_theme_round(make_gui: Callable[..., Gui]) -> None:
    gui = make_gui(theme=Theme.DARK)
    gui.add_players(3)
    assert len(gui.play_round()) == 3


def test_focus_loss_while_closing_touches_no_round(gui: Gui) -> None:
    """Regression: the window deactivating after shutdown used to conceal a closed round."""
    gui.add_players(3)
    gui.start_round()
    gui.show_card()
    gui.window.shutdown()
    gui.window.focus_lost()
    gui.window.changeEvent(QEvent(QEvent.Type.ActivationChange))
    assert gui.services.phase is None
    assert gui.dialogs.errors == []

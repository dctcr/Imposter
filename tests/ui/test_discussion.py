"""Discussion: public information only, the optional timer, pause and ending (§13.7)."""

from __future__ import annotations

from dataclasses import replace

from PySide6.QtWidgets import QLabel

from imposter.core.config import TimerConfig
from imposter.core.round import Phase
from tests.conftest import FakeMonotonic
from tests.ui.conftest import Gui, texts


def discuss(gui: Gui, players: int = 4, *, timer: int | None = None) -> FakeMonotonic:
    clock = FakeMonotonic()
    gui.discussion.clock = clock
    if timer is not None:
        config = gui.services.config
        gui.services.update_config(replace(config, timer=TimerConfig(True, timer)))
    gui.add_players(players)
    gui.start_round()
    gui.reveal_all()
    gui.to_discussion()
    return clock


def test_public_information(gui: Gui) -> None:
    discuss(gui)
    screen = gui.discussion
    view = gui.services.discussion_view()
    assert screen.summary.text() == "1 imposter among 4 players"
    assert screen.starts.text() == f"{view.starting_player.name} starts"
    order = [p.name for p in view.turn_order]
    shown = [t for t in (w.text() for w in screen.findChildren(QLabel)) if ". " in t]
    assert shown == [f"{i + 1}. {name}" for i, name in enumerate(order)]
    assert not screen.timer_card.isVisible()
    assert not screen.host.isVisible()


def test_timer_runs_pauses_resets_and_expires(gui: Gui) -> None:
    clock = discuss(gui, timer=60)
    screen = gui.discussion
    assert screen.timer_card.isVisible()
    assert screen.time_text.text() == "1:00" and screen.start_pause.text() == "Start"
    gui.click(screen.start_pause)
    assert screen.start_pause.text() == "Pause"
    clock.advance(30)
    gui.qtbot.waitUntil(lambda: screen.time_text.text() == "0:30", timeout=2000)
    gui.click(screen.start_pause)
    assert screen.start_pause.text() == "Resume"
    clock.advance(100)
    gui.qtbot.wait(300)
    assert screen.time_text.text() == "0:30"  # paused
    gui.click(screen.reset)
    assert screen.time_text.text() == "1:00" and screen.start_pause.text() == "Start"
    gui.click(screen.start_pause)
    clock.advance(61)
    gui.qtbot.waitUntil(lambda: screen.times_up.isVisible(), timeout=2000)
    assert screen.time_text.text() == "0:00"
    assert not screen.start_pause.isEnabled()
    assert gui.services.phase is Phase.DISCUSSION  # time's up only informs


def test_coming_back_from_a_recheck_keeps_the_timer(gui: Gui) -> None:
    clock = discuss(gui, timer=60)
    screen = gui.discussion
    gui.click(screen.start_pause)
    clock.advance(20)
    gui.click(screen.recheck_button)
    player = gui.services.discussion_view().turn_order[0]
    gui.click(gui.button(f"recheck-{player.id}", screen))
    assert gui.current == "reveal"
    gui.click(gui.reveal.back_button)
    assert gui.current == "discussion"
    clock.advance(10)
    gui.qtbot.waitUntil(lambda: screen.time_text.text() == "0:30", timeout=2000)


def test_category_line_follows_the_option(gui: Gui) -> None:
    gui.services.update_config(replace(gui.services.config, show_category=True))
    discuss(gui)
    assert gui.discussion.category.isVisible()
    assert gui.discussion.category.text().startswith("Category: ")


def test_reveal_results_asks_first(gui: Gui) -> None:
    discuss(gui)
    gui.dialogs.answer = False
    gui.click(gui.discussion.results_button)
    assert gui.current == "discussion" and gui.dialogs.asked == ["Reveal the imposter?"]
    gui.dialogs.answer = True
    gui.click(gui.discussion.results_button)
    assert gui.current == "results"


def test_end_round_from_the_pause_menu_reveals_nothing(gui: Gui) -> None:
    gui.add_players(4)
    gui.start_round()
    words = {card.word for card in gui.reveal_all() if card.headline == "Your word is"}
    gui.to_discussion()
    gui.click(gui.button("pause", gui.discussion))
    pause = gui.window.pause
    assert pause.isVisible() and pause.end_button.isVisible() and pause.help_button.isVisible()
    assert not pause.cancel_button.isVisible()
    gui.click(pause.end_button)
    assert gui.current == "lobby" and gui.services.phase is None
    assert not any(word in text for word in words for text in texts(gui.window))


def test_help_from_the_pause_menu_returns_to_the_discussion(gui: Gui) -> None:
    discuss(gui)
    gui.click(gui.button("pause", gui.discussion))
    gui.click(gui.window.pause.help_button)
    assert gui.current == "how_to_play"
    gui.click(gui.button("back"))
    assert gui.current == "discussion"
    assert gui.services.phase is Phase.DISCUSSION

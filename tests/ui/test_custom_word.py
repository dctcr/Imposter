"""Custom words: privacy prompt, no preselected setter, matches, and nothing kept (§13.5)."""

from __future__ import annotations

from dataclasses import replace

from imposter.core.round import Phase
from tests.app.helpers import NAMES
from tests.ui.conftest import Gui, settle, texts


def open_form(gui: Gui, players: int = 4) -> None:
    gui.add_players(players)
    gui.click(gui.lobby.custom)
    assert gui.current == "custom_word"
    screen = gui.custom
    assert screen.prompt.isVisible()  # hand the device over first
    assert not screen.word.isVisible()
    gui.click(screen.continue_button)
    assert screen.form.isVisible()


def choose_setter(gui: Gui, name: str) -> None:
    combo = gui.custom.setter
    index = combo.findText(name)
    assert index > 0
    combo.setCurrentIndex(index)


def test_nobody_is_preselected_as_setter(gui: Gui) -> None:
    open_form(gui)
    screen = gui.custom
    assert screen.setter.currentIndex() == 0 and screen.setter.currentData() is None
    assert [screen.setter.itemText(i) for i in range(1, 5)] == list(NAMES[:4])
    assert screen.setter.itemText(5) == "Someone who isn't playing"
    gui.type_into(screen.word, "Lantern", enter=False)
    assert not screen.start.isEnabled()  # the setter is required
    choose_setter(gui, NAMES[0])
    assert screen.start.isEnabled()


def test_a_known_word_offers_its_details(gui: Gui) -> None:
    gui.services.update_config(gui.services.config.with_mode_option("classic", "hints", True))
    open_form(gui)
    screen = gui.custom
    choose_setter(gui, NAMES[0])
    gui.type_into(screen.word, "apple", enter=False)
    assert screen.match_card.isVisible()
    assert "Apple" in screen.match_text.text() and "Fruit" in screen.match_text.text()
    gui.click(screen.use_match)
    assert not screen.match_card.isVisible()
    assert [screen.hint.itemText(i) for i in range(screen.hint.count())] == ["Orchard", "Crunchy"]
    assert screen.hint.currentText() == "Orchard"
    assert screen.category.text() == "Fruit"
    assert screen.spec().matched_entry_id == "fruit_apple"
    gui.qtbot.keyClicks(screen.word, "s")  # a different word drops the accepted match
    assert screen.spec().matched_entry_id is None


def test_the_setter_gets_no_card_and_hosts(gui: Gui) -> None:
    open_form(gui)
    screen = gui.custom
    choose_setter(gui, NAMES[1])
    gui.type_into(screen.word, "Lantern", enter=False)
    gui.click(screen.start)
    assert gui.current == "reveal"
    cards = gui.reveal_all()
    assert [c.player for c in cards] == [NAMES[0], NAMES[2], NAMES[3]]
    assert {c.word for c in cards if c.headline == "Your word is"} == {"Lantern"}
    gui.to_discussion()
    assert NAMES[1] in gui.discussion.host.text()
    gui.to_results()
    assert gui.results.word.text() == "Lantern"
    assert NAMES[1] in gui.results.host.text()


def test_an_outside_setter_lets_everyone_play(gui: Gui) -> None:
    open_form(gui, players=3)
    screen = gui.custom
    screen.setter.setCurrentIndex(screen.setter.count() - 1)
    gui.type_into(screen.word, "Lantern", enter=False)
    gui.click(screen.start)
    assert len(gui.reveal_all()) == 3


def test_hidden_mode_needs_the_imposters_word(gui: Gui) -> None:
    gui.services.update_config(replace(gui.services.config, mode="hidden"))
    open_form(gui)
    screen = gui.custom
    assert screen.alternate_box.isVisible() and not screen.hint_box.isVisible()
    choose_setter(gui, NAMES[0])
    gui.type_into(screen.word, "Lantern", enter=False)
    assert not screen.start.isEnabled()
    screen.alternate.setEditText("Candle")
    assert screen.start.isEnabled()
    gui.click(screen.start)
    words = {c.word for c in gui.reveal_all()}
    assert words == {"Lantern", "Candle"}


def test_nothing_typed_survives_leaving(gui: Gui) -> None:
    open_form(gui)
    screen = gui.custom
    choose_setter(gui, NAMES[0])
    gui.type_into(screen.word, "Lantern", enter=False)
    gui.type_into(screen.category, "Secret stuff", enter=False)
    gui.click(gui.button("cancel", screen))
    assert gui.current == "lobby"
    assert gui.services.phase is None
    held = texts(screen)
    assert not any("Lantern" in t or "Secret stuff" in t for t in held)
    gui.click(gui.lobby.custom)
    assert screen.prompt.isVisible()
    assert screen.word.text() == "" and screen.setter.count() == 0


def test_custom_word_from_the_results(gui: Gui) -> None:
    gui.add_players(4)
    gui.play_round()
    gui.click(gui.button("custom-word", gui.results))
    assert gui.current == "custom_word"
    gui.click(gui.button("cancel", gui.custom))
    assert gui.current == "results"
    assert gui.services.phase is Phase.RESULTS
    gui.click(gui.button("custom-word", gui.results))
    gui.click(gui.custom.continue_button)
    choose_setter(gui, NAMES[0])
    gui.type_into(gui.custom.word, "Lantern", enter=False)
    gui.click(gui.custom.start)
    assert gui.current == "reveal" and gui.services.phase is Phase.HANDOFF


def test_a_give_away_hint_warns_but_does_not_block(gui: Gui) -> None:
    """Audit G-2 (W12): "Grass" for *Grasshopper* is allowed, with a warning."""
    gui.services.update_config(gui.services.config.with_mode_option("classic", "hints", True))
    open_form(gui)
    screen = gui.custom
    choose_setter(gui, NAMES[0])
    gui.type_into(screen.word, "Grasshopper", enter=False)
    screen.hint.setEditText("Grass")
    assert any("may guess it" in t for t in screen.issues.texts())
    assert screen.start.isEnabled()
    screen.hint.setEditText("Meadow")
    assert not any("may guess it" in t for t in screen.issues.texts())
    gui.click(screen.start)
    assert gui.current == "reveal"


def test_the_prompt_fits_the_minimum_window(gui: Gui) -> None:
    """The hidden form's height must not push Continue out of view."""
    gui.add_players(4)
    gui.window.resize(720, 540)
    gui.navigator.go("custom_word")
    settle()
    button = gui.custom.continue_button
    assert button.visibleRegion().boundingRect().height() == button.height()

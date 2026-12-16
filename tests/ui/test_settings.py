"""Settings: appearance, data resets (confirmed first) and the content report (§13.9)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtWidgets import QLabel

from imposter.persistence.model import Theme
from imposter.ui.theme.tokens import Scheme
from tests.ui.conftest import Gui


def settings(gui: Gui) -> None:
    gui.click(gui.button("settings"))
    assert gui.current == "settings"


def test_theme_choice_applies_and_is_saved(make_gui: Callable[..., Gui], tmp_path: Path) -> None:
    data = tmp_path / "data"
    gui = make_gui(data_dir=data)
    settings(gui)
    gui.click(gui.settings.theme_buttons[Theme.DARK])
    assert gui.services.preferences.theme is Theme.DARK
    assert gui.window.theme.scheme is Scheme.DARK
    gui.click(gui.settings.reduced_motion)
    assert gui.services.preferences.reduced_motion and gui.window.reduced_motion
    gui.window.close()
    again = make_gui(data_dir=data)
    assert again.services.preferences.theme is Theme.DARK
    assert again.services.preferences.reduced_motion


def test_resets_ask_first(gui: Gui) -> None:
    gui.add_players(4)
    gui.play_round()
    gui.click(gui.button("main-menu", gui.results))
    settings(gui)
    gui.dialogs.answer = False
    gui.click(gui.button("reset-players"))
    assert len(gui.services.lobby_view().players) == 4
    gui.dialogs.answer = True
    gui.click(gui.button("reset-players"))
    assert gui.services.lobby_view().players == ()
    assert gui.window.toast.isVisible() and gui.window.toast.message.text() == "All players removed"
    assert gui.dialogs.asked[-2:] == ["Remove all players", "Remove all players"]


def test_history_resets(gui: Gui) -> None:
    gui.add_players(4)
    gui.play_round()
    gui.click(gui.button("main-menu", gui.results))
    settings(gui)
    gui.click(gui.button("reset-imposters"))
    gui.click(gui.button("reset-words"))
    assert gui.dialogs.asked[-2:] == ["Reset imposter history", "Reset word history"]
    assert gui.window.toast.message.text() == "Word history reset"


def test_reset_everything_restores_the_defaults(gui: Gui) -> None:
    settings(gui)
    gui.click(gui.settings.theme_buttons[Theme.DARK])
    gui.click(gui.button("back"))
    gui.add_players(3)
    gui.to_lobby()
    gui.navigator.go("main_menu")
    settings(gui)
    gui.click(gui.button("reset-all"))
    assert gui.services.preferences.theme is Theme.SYSTEM
    assert gui.settings.theme_buttons[Theme.SYSTEM].isChecked()
    assert gui.services.lobby_view().players == ()


def test_content_report(gui: Gui) -> None:
    settings(gui)
    table = gui.settings.table
    assert table.rowCount() == 2
    rows = {table.item(r, 0).text(): table.item(r, 2).text() for r in range(table.rowCount())}
    assert rows == {"Fruit": "6", "Tools": "4"}
    assert gui.settings.content_summary.text().startswith("2 categories · 10 words")
    assert gui.settings.content_issues.text() == "No problems found in the word lists."


def test_open_data_folder(gui: Gui) -> None:
    opened: list[QUrl] = []
    gui.settings.open_folder = lambda url: opened.append(url) or True
    settings(gui)
    gui.click(gui.button("open-folder"))
    assert [Path(url.toLocalFile()) for url in opened] == [gui.services.data_dir]


def test_about_names_the_licenses(gui: Gui) -> None:
    settings(gui)
    text = " ".join(w.text() for w in gui.settings.findChildren(type(gui.settings.data_note)))
    for name in ("Apache License 2.0", "LGPL", "SIL Open Font License", "offline"):
        assert name in text


def test_about_says_the_game_is_independent(gui: Gui) -> None:
    """The bundled "Marvel Characters" category: no affiliation is implied (README, Trademarks)."""
    settings(gui)
    notice = gui.settings.findChild(QLabel, "trademarks")
    assert notice is not None
    assert "not affiliated with or endorsed by Marvel, Disney" in notice.text()


def test_the_destructive_reset_comes_last(gui: Gui) -> None:
    """Audit U-3: "Reset everything" sat between neutral buttons, above "Open data folder"."""
    gui.navigator.go("settings")
    data = gui.button("reset-all").parentWidget()
    assert data is not None
    layout = data.layout()
    assert layout is not None
    order = [
        item.widget().objectName()
        for item in (layout.itemAt(i) for i in range(layout.count()))
        if item is not None and item.widget() is not None and item.widget().objectName()
    ]
    buttons = [name for name in order if name in {"open-folder"} or name.startswith("reset-")]
    assert buttons[0] == "open-folder"
    assert buttons[-1] == "reset-all"

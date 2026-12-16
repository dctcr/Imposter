"""How to play: bundled Markdown in a text browser (screen 9)."""

from __future__ import annotations

from importlib import resources
from typing import Any, override

from PySide6.QtWidgets import QHBoxLayout, QTextBrowser

from imposter.ui.messages import tr
from imposter.ui.navigator import Screen
from imposter.ui.widgets.common import Page, button, label


def help_markdown() -> str:
    """The bundled help text."""
    path = resources.files("imposter.ui.assets") / "help" / "how_to_play.md"
    return path.read_text(encoding="utf-8")


class HowToPlayScreen(Screen):
    """Rules and tips; reachable from the main menu and the discussion pause menu."""

    name = "how_to_play"

    def __init__(self, window: Any) -> None:
        super().__init__(window)
        self._back = "main_menu"
        page = Page(self)
        header = QHBoxLayout()
        header.addWidget(label(tr("How to play"), "title"), 1)
        self.back_button = button(tr("Back"), on_click=self.on_escape, name="back")
        header.addWidget(self.back_button)
        page.column.addLayout(header)
        self.browser = QTextBrowser()
        self.browser.setOpenExternalLinks(False)
        self.browser.setMarkdown(help_markdown())
        page.column.addWidget(self.browser, 1)

    @override
    def on_enter(self, **kwargs: Any) -> None:
        self._back = str(kwargs.get("back", "main_menu"))
        self.back_button.setText(
            tr("Back to the discussion") if self._back == "discussion" else tr("Back")
        )
        self.browser.verticalScrollBar().setValue(0)
        self.browser.setFocus()

    @override
    def on_escape(self) -> None:
        self.window_.navigator.go(self._back, fresh=False)

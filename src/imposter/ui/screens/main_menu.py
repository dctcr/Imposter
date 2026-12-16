"""Main menu: wordmark, Play, How to play, Settings, Quit, and notice banners (screen 1)."""

from __future__ import annotations

from typing import Any, override

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QVBoxLayout, QWidget

from imposter.ui.messages import issue_text, tr
from imposter.ui.navigator import Screen
from imposter.ui.widgets.common import NoticeBanner, Page, button, label


class MainMenuScreen(Screen):
    """The first screen."""

    name = "main_menu"

    def __init__(self, window: Any) -> None:
        super().__init__(window)
        page = Page(self)
        column = page.column
        column.addStretch(1)
        wordmark = label(tr("Imposter"), "display", name="wordmark")
        wordmark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        column.addWidget(wordmark)
        tagline = label(tr("One word. One device. Someone is bluffing."), "muted")
        tagline.setAlignment(Qt.AlignmentFlag.AlignCenter)
        column.addWidget(tagline)
        column.addSpacing(24)
        self.notices = QWidget()
        self._notices = QVBoxLayout(self.notices)
        self._notices.setContentsMargins(0, 0, 0, 0)
        column.addWidget(self.notices)
        self.play = button(tr("Play"), "primary", on_click=self._play, name="play")
        column.addWidget(self.play)
        column.addWidget(button(tr("How to play"), on_click=self._help, name="how-to-play"))
        column.addWidget(button(tr("Settings"), on_click=self._settings, name="settings"))
        column.addWidget(button(tr("Quit"), "ghost", on_click=self._quit, name="quit"))
        column.addStretch(2)

    @override
    def on_enter(self, **kwargs: Any) -> None:
        for issue in self.services.pending_notices():
            banner = NoticeBanner(issue_text(issue), issue.severity)
            banner.setProperty("code", issue.code)
            self._notices.addWidget(banner)
        self.play.setFocus()

    def banner_texts(self) -> list[str]:
        """Visible notice texts."""
        return [b.text.text() for b in self.notices.findChildren(NoticeBanner) if not b.isHidden()]

    def _play(self) -> None:
        self.window_.navigator.go("lobby")

    def _help(self) -> None:
        self.window_.navigator.go("how_to_play", back="main_menu")

    def _quit(self) -> None:
        self.window_.close()

    def _settings(self) -> None:
        self.window_.navigator.go("settings")

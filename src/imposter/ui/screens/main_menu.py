"""Main menu (screen 1): wordmark, actions and notices beside a table of word cards."""

from __future__ import annotations

from typing import Any, override

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPaintEvent
from PySide6.QtWidgets import QHBoxLayout, QSizePolicy, QVBoxLayout, QWidget

from imposter.ui.messages import issue_text, tr
from imposter.ui.navigator import Screen
from imposter.ui.theme import tokens
from imposter.ui.widgets.common import NoticeBanner, Page, button, label


class CardTable(QWidget):
    """The game in one picture: six word cards, and one of them is not like the others."""

    COLUMNS, ROWS, GAP = 2, 3, 16
    ODD = 3

    def __init__(self, window: Any) -> None:
        super().__init__()
        self.window_ = window
        self.setMinimumSize(220, 300)
        self.setMaximumSize(440, 560)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    @override
    def paintEvent(self, event: QPaintEvent) -> None:
        palette = self.window_.theme.palette
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        width = (self.width() - self.GAP * (self.COLUMNS - 1)) / self.COLUMNS
        height = (self.height() - self.GAP * (self.ROWS - 1)) / self.ROWS
        font = QFont(self.font())
        font.setPixelSize(int(min(width / 4.2, height / 2.6)))
        font.setWeight(QFont.Weight.ExtraBold)
        painter.setFont(font)
        for index in range(self.COLUMNS * self.ROWS):
            odd = index == self.ODD
            row, column = divmod(index, self.COLUMNS)
            card = QRectF(column * (width + self.GAP), row * (height + self.GAP), width, height)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(palette.spot if odd else palette.surface))
            painter.drawRoundedRect(card, tokens.RADIUS_CARD, tokens.RADIUS_CARD)
            painter.setPen(QColor(palette.on_spot if odd else palette.text))
            painter.drawText(card, Qt.AlignmentFlag.AlignCenter, tr("Lime") if odd else tr("Lemon"))
        painter.end()


class MainMenuScreen(Screen):
    """The first screen."""

    name = "main_menu"

    def __init__(self, window: Any) -> None:
        super().__init__(window)
        self.set_ground("stage")
        page = Page(self, scroll=True, width=tokens.WIDE_MAX_WIDTH)
        panes = QHBoxLayout()
        panes.setSpacing(48)
        page.column.addLayout(panes)
        column = QVBoxLayout()
        column.setSpacing(10)
        panes.addLayout(column, 1)
        column.addStretch(1)
        wordmark = QHBoxLayout()
        wordmark.setSpacing(0)
        for part, role in (("Imp", "wordmark"), ("o", "wordmark-odd"), ("ster", "wordmark")):
            wordmark.addWidget(label(part, role, wrap=False))  # one letter doesn't belong
        wordmark.addStretch(1)
        column.addLayout(wordmark)
        column.addWidget(label(tr("One word. One device. Someone is bluffing."), "stage-text"))
        column.addSpacing(22)
        self.notices = QWidget()
        self._notices = QVBoxLayout(self.notices)
        self._notices.setContentsMargins(0, 0, 0, 0)
        column.addWidget(self.notices)
        self.play = button(tr("Play"), "stage-primary", on_click=self._play, name="play")
        column.addWidget(self.play)
        column.addWidget(
            button(tr("How to play"), "stage", on_click=self._help, name="how-to-play")
        )
        column.addWidget(button(tr("Settings"), "stage", on_click=self._settings, name="settings"))
        column.addWidget(button(tr("Quit"), "stage-ghost", on_click=self._quit, name="quit"))
        column.addStretch(1)
        panes.addWidget(CardTable(window), 1)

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

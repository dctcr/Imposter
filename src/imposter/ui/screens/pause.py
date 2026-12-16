"""The pause overlay (spec §14.5): Resume, Cancel or End round, How to play."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from imposter.ui.messages import tr
from imposter.ui.widgets.common import Card, button, label

if TYPE_CHECKING:
    from imposter.ui.window import MainWindow


class PauseOverlay(QWidget):
    """Covers the window; the reveal screen hides any card before showing it (RP6)."""

    def __init__(self, window: MainWindow, parent: QWidget) -> None:
        super().__init__(parent)
        self._host = parent
        self.window_ = window
        self.setObjectName("PauseOverlay")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        outer = QVBoxLayout(self)
        outer.addStretch(1)
        row = QHBoxLayout()
        row.addStretch(1)
        panel = Card("overlay-panel", spacing=12, margins=32)
        panel.setMinimumWidth(360)
        panel.body.addWidget(label(tr("Paused"), "title"))
        self.resume_button = button(tr("Resume"), "primary", on_click=self.resume, name="resume")
        self.help_button = button(tr("How to play"), on_click=self._help, name="pause-help")
        self.end_button = button(tr("End round"), "danger", on_click=self._end, name="end-round")
        self.cancel_button = button(
            tr("Cancel round"), "danger", on_click=self._cancel, name="cancel-round"
        )
        for widget in (self.resume_button, self.help_button, self.end_button, self.cancel_button):
            panel.body.addWidget(widget)
        row.addWidget(panel)
        row.addStretch(1)
        outer.addLayout(row)
        outer.addStretch(1)
        self.hide()

    def open_for(self, context: str) -> None:
        """``reveal``: Resume and Cancel round; ``discussion``: Resume, How to play, End round."""
        reveal = context == "reveal"
        self.cancel_button.setVisible(reveal)
        self.help_button.setVisible(not reveal)
        self.end_button.setVisible(not reveal)
        self.setGeometry(self._host.rect())
        self.show()
        self.raise_()
        self.resume_button.setFocus()

    def resume(self) -> None:
        """Close the overlay."""
        self.hide()

    def _help(self) -> None:
        self.hide()
        self.window_.navigator.go("how_to_play", back="discussion")

    def _end(self) -> None:
        if not self.window_.confirm(
            tr("End the round?"),
            tr("The round ends without showing who the imposter was."),
            tr("End round"),
        ):
            return
        self.hide()
        self.window_.services.end_round()
        self.window_.navigator.go("lobby")

    def _cancel(self) -> None:
        if not self.window_.confirm(
            tr("Cancel the round?"),
            tr("Nobody's role counts, and this word won't come up again soon."),
            tr("Cancel round"),
        ):
            return
        self.hide()
        self.window_.services.cancel_round()
        self.window_.navigator.go("lobby")

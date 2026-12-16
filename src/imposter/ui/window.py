"""The main window: navigation stack, pause overlay, toasts, focus loss and exit handling."""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import override

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QCloseEvent, QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import QApplication, QMainWindow, QMessageBox, QStackedWidget, QWidget

from imposter import APP_DISPLAY_NAME
from imposter.app.services import AppServices
from imposter.core.round import Phase
from imposter.persistence.model import AppPreferences, WindowState
from imposter.ui.messages import tr
from imposter.ui.navigator import Navigator, Screen
from imposter.ui.theme import tokens
from imposter.ui.theme.manager import ThemeManager
from imposter.ui.widgets.common import Toast

log = logging.getLogger(__name__)

type ConfirmHandler = Callable[[str, str, str], bool]
"""(title, question, confirm label) → whether the user confirmed."""

type ErrorHandler = Callable[[str], None]
"""Shows the unexpected-error dialog for a traceback."""


class MainWindow(QMainWindow):
    """Hosts the screens; owns cross-screen behavior (shortcuts, overlay, exit)."""

    def __init__(
        self,
        services: AppServices,
        theme: ThemeManager,
        *,
        animations: bool = True,
        confirm: ConfirmHandler | None = None,
        error: ErrorHandler | None = None,
    ) -> None:
        super().__init__()
        self.services = services
        self.theme = theme
        self.animations_enabled = animations
        self.confirm_handler: ConfirmHandler = confirm or self._ask
        self.error_handler: ErrorHandler = error or self._show_error
        self._shut_down = False
        self.setWindowTitle(APP_DISPLAY_NAME)
        self.setMinimumSize(*tokens.WINDOW_MINIMUM)
        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        self._root = root
        self.stack = QStackedWidget(root)
        self.navigator = Navigator(self, self.stack)
        from imposter.ui.screens.pause import PauseOverlay  # local: screens import this module

        self.pause = PauseOverlay(self, root)
        self.toast = Toast(root)
        self.navigator.changed.connect(self._screen_changed)
        self._restore_geometry(services.preferences.window)
        QShortcut(QKeySequence(Qt.Key.Key_F11), self, self.toggle_fullscreen)
        QShortcut(QKeySequence(Qt.Key.Key_Escape), self, self._escape)
        app = QApplication.instance()
        if isinstance(app, QGuiApplication):
            app.applicationStateChanged.connect(self._application_state)
        theme.changed.connect(self._theme_changed)

    def _screen_changed(self, _name: str = "") -> None:
        """Withdraw an action toast (e.g. Undo): it belongs to the screen that offered it.

        Its action may not be valid elsewhere, such as undoing a removal during a round.
        """
        if self.toast.has_action:
            self.toast.dismiss()

    def _theme_changed(self, _scheme: str = "") -> None:
        self.update()  # repaint the custom-painted widgets (avatars, timer ring)

    # ------------------------------------------------------------------ layout
    @override
    def resizeEvent(self, event: object) -> None:
        self.stack.setGeometry(self._root.rect())
        self.pause.setGeometry(self._root.rect())
        super().resizeEvent(event)  # type: ignore[arg-type]

    def add_screens(self, screens: list[Screen]) -> None:
        """Register every screen."""
        for screen in screens:
            self.navigator.register(screen)

    @property
    def reduced_motion(self) -> bool:
        """The reduced-motion preference."""
        return self.services.preferences.reduced_motion

    # ------------------------------------------------------------------ dialogs and toasts
    def confirm(self, title: str, question: str, accept: str) -> bool:
        """Ask a confirmation (tests replace ``confirm_handler``)."""
        return self.confirm_handler(title, question, accept)

    def _ask(self, title: str, question: str, accept: str) -> bool:
        box = QMessageBox(self)
        box.setWindowTitle(title)
        box.setText(question)
        yes = box.addButton(accept, QMessageBox.ButtonRole.AcceptRole)
        no = box.addButton(tr("Cancel"), QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(no)
        box.exec()
        return box.clickedButton() is yes

    def show_toast(
        self, text: str, action: str | None = None, callback: Callable[[], None] | None = None
    ) -> None:
        """A short non-blocking message."""
        self.toast.show_message(text, action, callback)

    # ------------------------------------------------------------------ keys and focus
    def toggle_fullscreen(self) -> None:
        """F11."""
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    def _escape(self) -> None:
        if self._shut_down:
            return
        if self.pause.isVisible():
            self.pause.resume()
            return
        current = self.navigator.current
        if current is not None:
            current.on_escape()

    @override
    def changeEvent(self, event: QEvent) -> None:
        if (event.type() == QEvent.Type.ActivationChange and not self.isActiveWindow()) or (
            event.type() == QEvent.Type.WindowStateChange and self.isMinimized()
        ):
            self.focus_lost()
        super().changeEvent(event)

    def _application_state(self, state: Qt.ApplicationState) -> None:
        if state != Qt.ApplicationState.ApplicationActive:
            self.focus_lost()

    def focus_lost(self) -> None:
        """Window deactivated or minimized: screens showing a card conceal it (RP5)."""
        if self._shut_down:
            return  # the round is already closed; the window is going away
        current = self.navigator.current
        if current is not None:
            current.on_focus_lost()

    # ------------------------------------------------------------------ exit and recovery
    def round_in_progress(self) -> bool:
        """Whether closing would interrupt a round."""
        phase = self.services.phase
        return phase is not None and phase is not Phase.RESULTS

    @override
    def closeEvent(self, event: QCloseEvent) -> None:
        if self.round_in_progress() and not self.confirm(
            tr("Leave the game?"),
            tr("A round is in progress. If you quit now it ends here."),
            tr("Quit"),
        ):
            event.ignore()
            return
        self.shutdown()
        event.accept()

    def shutdown(self) -> None:
        """Commit or cancel the round and save preferences (once)."""
        if self._shut_down:
            return
        self._shut_down = True
        current = self.navigator.current
        if current is not None:
            current.on_leave()
        self.services.shutdown(self._preferences_with_geometry())

    def _preferences_with_geometry(self) -> AppPreferences:
        prefs = self.services.preferences
        normal = (
            self.normalGeometry()
            if (self.isMaximized() or self.isFullScreen())
            else self.geometry()
        )
        width = max(tokens.WINDOW_MINIMUM[0], normal.width())
        height = max(tokens.WINDOW_MINIMUM[1], normal.height())
        window = WindowState(width, height, self.isMaximized(), self.isFullScreen())
        return AppPreferences(prefs.theme, prefs.reduced_motion, window)

    def _restore_geometry(self, state: WindowState) -> None:
        self.resize(state.width, state.height)
        self._start_state = state

    def show_restored(self) -> None:
        """Show the window in its saved state."""
        state = self._start_state
        if state.fullscreen:
            self.showFullScreen()
        elif state.maximized:
            self.showMaximized()
        else:
            self.show()

    def recover_from_error(self, details: str) -> None:
        """Unexpected error (spec §15.6): end any round without revealing anything."""
        current = self.navigator.current
        if current is not None:
            current.on_leave()  # clears any card or result first
        self.pause.hide()
        try:
            self.services.abort_round()
        except Exception:  # recovery must not raise again
            log.exception("could not close the round during recovery")
        self.navigator.go("lobby")
        self.error_handler(details)

    def _show_error(self, details: str) -> None:
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(tr("Something went wrong"))
        box.setText(tr("Something went wrong. Your players and settings are safe."))
        copy = box.addButton(tr("Copy details"), QMessageBox.ButtonRole.ActionRole)
        box.addButton(tr("OK"), QMessageBox.ButtonRole.AcceptRole)
        box.exec()
        if box.clickedButton() is copy:
            QGuiApplication.clipboard().setText(details)

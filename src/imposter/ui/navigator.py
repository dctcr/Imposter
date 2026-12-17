"""Screen base class and the navigator with its phase guards (spec §9.1, RP7, RP8)."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any, ClassVar

from PySide6.QtCore import QEasingCurve, QObject, QPropertyAnimation, Qt, Signal
from PySide6.QtWidgets import QGraphicsOpacityEffect, QStackedWidget, QWidget

from imposter.core.round import Phase
from imposter.ui.theme import tokens
from imposter.ui.widgets.common import restyle

if TYPE_CHECKING:
    from imposter.ui.window import MainWindow

log = logging.getLogger(__name__)


class Screen(QWidget):
    """A full-window screen. Screens that hold secrets clear them in ``on_leave`` (RP8)."""

    name: ClassVar[str] = ""

    def __init__(self, window: MainWindow) -> None:
        super().__init__()
        self.window_ = window
        self.services = window.services
        self.setObjectName(f"screen-{self.name}")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

    def set_ground(self, ground: str) -> None:
        """The screen's background (spec §14.2): ``stage``, ``finale`` or "" for the plain one.

        It follows the phase of the game, never anyone's role (RP9, RP10).
        """
        self.setProperty("ground", ground)
        restyle(self)

    def on_enter(self, **kwargs: Any) -> None:
        """Called before the screen becomes visible."""

    def on_leave(self) -> None:
        """Called before another screen replaces this one."""

    def on_focus_lost(self) -> None:
        """The window was deactivated or minimized (RP5)."""

    def on_escape(self) -> None:
        """Esc: back in menus and forms (the round screens open the pause overlay)."""

    def category_name(self, category_id: str) -> str:
        """A category's display name for messages (its ID if it no longer exists)."""
        category = self.services.catalog.get_category(category_id)
        return category.name if category is not None else category_id


class Navigator(QObject):
    """Switches screens; refuses any switch the round phase does not allow (RP7)."""

    changed = Signal(str)

    def __init__(self, window: MainWindow, stack: QStackedWidget) -> None:
        super().__init__(window)
        self._window = window
        self._stack = stack
        self._screens: dict[str, Screen] = {}
        self._current: Screen | None = None
        self._animation: QPropertyAnimation | None = None

    def register(self, screen: Screen) -> None:
        """Add a screen."""
        self._screens[screen.name] = screen
        self._stack.addWidget(screen)

    def screen(self, name: str) -> Screen:
        """A registered screen."""
        return self._screens[name]

    @property
    def names(self) -> tuple[str, ...]:
        """Every registered screen, in registration order."""
        return tuple(self._screens)

    @property
    def current(self) -> Screen | None:
        """The visible screen."""
        return self._current

    @property
    def animating(self) -> bool:
        """Whether a screen is still fading in."""
        animation = self._animation
        return animation is not None and animation.state() == QPropertyAnimation.State.Running

    @property
    def current_name(self) -> str:
        """The visible screen's name ("" before the first navigation)."""
        return self._current.name if self._current is not None else ""

    def allowed(self, name: str) -> bool:
        """Whether the current round phase allows showing ``name``."""
        phase = self._window.services.phase
        if name == "results":
            return phase is Phase.RESULTS
        if name == "reveal":
            return phase in (Phase.HANDOFF, Phase.PEEK_HANDOFF)
        if name == "discussion":
            return phase is Phase.DISCUSSION
        if phase is None or phase is Phase.RESULTS:
            return True
        return name == "how_to_play" and phase is Phase.DISCUSSION

    def go(self, name: str, **kwargs: Any) -> bool:
        """Show a screen; returns ``False`` (and changes nothing) if the phase forbids it."""
        if not self.allowed(name):
            phase = self._window.services.phase
            log.warning("navigation to %s refused in phase %s", name, phase)
            return False
        target = self._screens[name]
        if self._current is not None:
            self._current.on_leave()
        target.on_enter(**kwargs)
        self._current = target
        self._stack.setCurrentWidget(target)
        self._fade_in(target)
        self.changed.emit(name)
        return True

    def _fade_in(self, widget: QWidget) -> None:
        if self._window.reduced_motion or not self._window.animations_enabled:
            widget.setGraphicsEffect(None)  # type: ignore[arg-type]  # None removes it
            return
        effect = QGraphicsOpacityEffect(widget)
        widget.setGraphicsEffect(effect)
        animation = QPropertyAnimation(effect, b"opacity", self)
        animation.setDuration(tokens.SCREEN_FADE_MS)
        animation.setStartValue(0.0)
        animation.setEndValue(1.0)
        animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        animation.finished.connect(lambda: widget.setGraphicsEffect(None))  # type: ignore[arg-type]  # None removes it
        animation.start()
        self._animation = animation

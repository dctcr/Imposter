"""Small reusable widgets: buttons, labels, cards, avatars, banners, toasts, rings."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import override

from PySide6.QtCore import QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QFocusEvent,
    QFont,
    QFontMetrics,
    QKeyEvent,
    QPainter,
    QPaintEvent,
    QPen,
    QResizeEvent,
)
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from imposter.shared.issues import Issue, Severity
from imposter.ui.messages import issue_text, tr
from imposter.ui.theme import tokens

_ENTER_KEYS = (Qt.Key.Key_Return, Qt.Key.Key_Enter)


class ActionButton(QPushButton):
    """A push button that Enter activates like Space: a press, then its release (spec §14.7).

    It is never a default or auto-default button (RP3), so Enter pressed elsewhere can't
    reach it, and auto-repeated keys are ignored: holding a key activates it at most once.
    """

    def __init__(self, text: str = "") -> None:
        super().__init__(text)
        self.setAutoDefault(False)
        self.setDefault(False)
        self._enter_down = False

    @override
    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.isAutoRepeat():
            event.accept()
            return
        if event.key() in _ENTER_KEYS:
            event.accept()
            self._enter_down = True
            self.setDown(True)
            return
        super().keyPressEvent(event)

    @override
    def keyReleaseEvent(self, event: QKeyEvent) -> None:
        if event.key() in _ENTER_KEYS:
            event.accept()
            if event.isAutoRepeat() or not self._enter_down:
                return
            self._enter_down = False
            self.setDown(False)
            self.click()
            return
        super().keyReleaseEvent(event)

    @override
    def focusOutEvent(self, event: QFocusEvent) -> None:
        self._enter_down = False
        super().focusOutEvent(event)


def button(
    text: str,
    variant: str | None = None,
    *,
    on_click: Callable[[], None] | None = None,
    name: str | None = None,
) -> ActionButton:
    """A push button that is never a default or auto-default button (RP3)."""
    widget = ActionButton(text)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    if variant:
        widget.setProperty("variant", variant)
    widget.setAccessibleName(text.replace("&", ""))
    if name:
        widget.setObjectName(name)
    if on_click is not None:
        widget.clicked.connect(lambda _checked=False: on_click())
    return widget


def label(
    text: str = "", role: str | None = None, *, wrap: bool = True, name: str | None = None
) -> QLabel:
    """A label with a style role."""
    widget = QLabel(text)
    widget.setWordWrap(wrap)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    if role:
        widget.setProperty("role", role)
    if name:
        widget.setObjectName(name)
    return widget


def clear_layout(layout: QLayout) -> None:
    """Take every widget out of a layout now; Qt deletes them once control returns to the loop.

    Each widget is hidden and detached at once, so nothing (``findChildren`` included) sees a
    stale one, even while the slot that called this still runs inside one of them; the deletion
    itself is deferred because that widget may still be emitting the signal.
    """
    while layout.count():
        item = layout.takeAt(0)
        if item is None:
            continue
        widget = item.widget()
        if widget is not None:
            widget.hide()
            widget.setParent(None)
            widget.deleteLater()
        elif (inner := item.layout()) is not None:
            clear_layout(inner)


def restyle(widget: QWidget) -> None:
    """Re-apply the stylesheet after a dynamic property changed."""
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)
    widget.update()


class Card(QFrame):
    """A rounded surface with a vertical layout."""

    def __init__(self, role: str = "card", spacing: int = 12, margins: int = 24) -> None:
        super().__init__()
        self.setProperty("role", role)
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(margins, margins, margins, margins)
        self.body.setSpacing(spacing)


class SidePanel(Card):
    """The fixed-width card at the right of a two-pane screen; its last row is the main action."""

    def __init__(self) -> None:
        super().__init__(spacing=10, margins=20)
        self.setFixedWidth(tokens.SIDE_PANEL_WIDTH)


class Section(QFrame):
    """One settings group: its title at the left, its controls at the right, a rule above."""

    def __init__(self, title: str, *, stacked: bool = False) -> None:
        super().__init__()
        self.setProperty("role", "section")
        outer = QVBoxLayout(self) if stacked else QHBoxLayout(self)
        outer.setContentsMargins(0, 18, 0, 10)
        outer.setSpacing(8 if stacked else 16)
        self.title = label(title, "subtitle")
        if not stacked:
            self.title.setFixedWidth(tokens.SECTION_LABEL_WIDTH)
        outer.addWidget(self.title, 0, Qt.AlignmentFlag.AlignTop)
        self.body = QVBoxLayout()
        self.body.setSpacing(8)
        outer.addLayout(self.body, 1)

    def add_choice(self, control: QWidget, explanation: str) -> None:
        """A radio button or checkbox with its explanation underneath."""
        control.setAccessibleDescription(explanation)
        choice = QVBoxLayout()
        choice.setSpacing(0)
        choice.addWidget(control)
        note = label(explanation, "muted")
        note.setContentsMargins(34, 0, 0, 6)  # under the control's text, past its indicator
        choice.addWidget(note)
        self.body.addLayout(choice)


class Page(QWidget):
    """A centered content column of at most ``width`` px, optionally scrollable.

    ``footer`` stays in view below the scrolling content, in line with the column.
    """

    def __init__(
        self,
        parent: QWidget,
        *,
        scroll: bool = False,
        spacing: int = 16,
        width: int = tokens.CONTENT_MAX_WIDTH,
    ) -> None:
        outer = QVBoxLayout(parent)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        super().__init__()
        margin = tokens.PAGE_MARGIN
        self.column = QVBoxLayout(self)
        self.column.setContentsMargins(margin, 24, margin, 24)
        self.column.setSpacing(spacing)
        holder = self._centered(self, width)
        if scroll:
            area = QScrollArea()
            area.setWidgetResizable(True)
            area.setFrameShape(QFrame.Shape.NoFrame)
            area.setWidget(holder)
            outer.addWidget(area, 1)
        else:
            outer.addWidget(holder, 1)
        footer = QWidget()
        self.footer = QVBoxLayout(footer)
        self.footer.setContentsMargins(margin, 0, margin, 0)
        strip = self._centered(footer, width)
        outer.addWidget(strip)
        if scroll:
            bar = area.verticalScrollBar()
            bar.rangeChanged.connect(  # keep the edges in line when the scroll bar appears
                lambda _low, high: strip.setContentsMargins(
                    0, 0, bar.sizeHint().width() if high > 0 else 0, 0
                )
            )

    @staticmethod
    def _centered(content: QWidget, width: int) -> QWidget:
        holder = QWidget()
        row = QHBoxLayout(holder)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        row.addStretch(1)
        content.setMaximumWidth(width)
        content.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        row.addWidget(content, 100)
        row.addStretch(1)
        return holder

    def add_footer(self, *widgets: QWidget) -> None:
        """Put widgets in the footer."""
        self.footer.setContentsMargins(tokens.PAGE_MARGIN, 12, tokens.PAGE_MARGIN, 20)
        for widget in widgets:
            self.footer.addWidget(widget)


class Avatar(QWidget):
    """A colored circle with initials (the name is always shown next to it).

    ``ring`` adds a white edge, so every color stands out on the stage and the finale.
    """

    def __init__(
        self, initials: str = "", color: int = 0, size: int = 40, *, ring: bool = False
    ) -> None:
        super().__init__()
        self._ring = ring
        self._initials = initials
        self._color = color
        self._size = size
        self.setFixedSize(size, size)
        self.setAccessibleName("")

    def set_player(self, initials: str, color: int) -> None:
        """Change the initials and color."""
        self._initials, self._color = initials, color
        self.update()

    @override
    def sizeHint(self) -> QSize:
        return QSize(self._size, self._size)

    @override
    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(tokens.AVATAR_COLORS[self._color % len(tokens.AVATAR_COLORS)]))
        circle = QRectF(self.rect())
        if self._ring:
            width = max(3.0, self._size * 0.04)
            painter.setPen(QPen(QColor(tokens.AVATAR_TEXT), width))
            circle.adjust(width / 2, width / 2, -width / 2, -width / 2)
        painter.drawEllipse(circle)
        font = QFont(self.font())
        font.setPixelSize(max(10, int(self._size * 0.4)))
        font.setWeight(QFont.Weight.Bold)
        painter.setFont(font)
        painter.setPen(QColor(tokens.AVATAR_TEXT))
        painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self._initials)
        painter.end()


class ElidedLabel(QLabel):
    """One line of text that ends in "…" when the label is too narrow for it.

    ``text()`` and the accessible name keep the whole text; only the painting is cut,
    and then the tooltip shows the whole text. The label asks for no width of its own,
    so a long text never makes its row wider than the space it gets (a player's name in
    the lobby list).
    """

    def __init__(self, text: str = "", *, name: str | None = None) -> None:
        super().__init__(text)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setWordWrap(False)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        if name:
            self.setObjectName(name)
        self._update_tooltip()

    @property
    def shown_text(self) -> str:
        """The text as painted at the current width."""
        return self.fontMetrics().elidedText(
            self.text(), Qt.TextElideMode.ElideRight, max(0, self.contentsRect().width())
        )

    @override
    def setText(self, text: str) -> None:
        super().setText(text)
        self._update_tooltip()

    @override
    def minimumSizeHint(self) -> QSize:
        return QSize(0, super().minimumSizeHint().height())

    @override
    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._update_tooltip()

    @override
    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        self.style().drawItemText(
            painter,
            self.contentsRect(),
            int(self.alignment().value),
            self.palette(),
            self.isEnabled(),
            self.shown_text,
            self.foregroundRole(),
        )

    def _update_tooltip(self) -> None:
        self.setToolTip("" if self.shown_text == self.text() else self.text())


class FitLabel(QLabel):
    """A label whose font shrinks to fit its width (the reveal word, spec §14.2)."""

    def __init__(
        self,
        maximum: int = tokens.REVEAL_WORD_MAX,
        minimum: int = tokens.REVEAL_WORD_MIN,
        alignment: Qt.AlignmentFlag = Qt.AlignmentFlag.AlignCenter,
    ):
        super().__init__()
        self._max, self._min = maximum, minimum
        self.setAlignment(alignment)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setWordWrap(True)

    @override
    def setText(self, text: str) -> None:
        super().setText(text)
        self._fit()

    @override
    def minimumSizeHint(self) -> QSize:
        return QSize(0, super().minimumSizeHint().height())  # the text adapts, not the layout

    @override
    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._fit()

    def _fit(self) -> None:
        font = QFont(self.font())
        width = max(1, self.width() - 16)
        size = self._max
        while size > self._min:
            font.setPixelSize(size)
            longest = max(
                (QFontMetrics(font).horizontalAdvance(w) for w in self.text().split()), default=0
            )
            if longest <= width:
                break
            size -= 4
        font.setPixelSize(size)
        font.setWeight(QFont.Weight.ExtraBold)
        self.setFont(font)


class ProgressDots(QWidget):
    """``i of n`` as dots (the text is in the accessible name)."""

    def __init__(self) -> None:
        super().__init__()
        self._index, self._total = 0, 0
        self.setObjectName("dots")
        self.setFixedHeight(16)

    def set_progress(self, index: int, total: int) -> None:
        """Current 0-based index and total."""
        self._index, self._total = index, total
        self.setAccessibleName(tr("{i} of {n}").format(i=index + 1, n=total))
        self.update()

    @override
    def paintEvent(self, event: QPaintEvent) -> None:
        if self._total <= 0:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        done = self.palette().windowText().color()
        ahead = QColor(done)
        ahead.setAlphaF(0.35)
        step = min(20, max(8, (self.width() - 8) // self._total))
        start = (self.width() - step * self._total) / 2
        for i in range(self._total):
            painter.setBrush(done if i <= self._index else ahead)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(QRectF(start + i * step + step / 2 - 5, 3, 10, 10))
        painter.end()


class TimerRing(QWidget):
    """A ring showing the remaining fraction of the discussion timer."""

    def __init__(self, size: int = 180) -> None:
        super().__init__()
        self._fraction = 1.0
        self._pulse = False
        self.setFixedSize(size, size)

    def set_fraction(self, fraction: float, pulse: bool = False) -> None:
        """Remaining fraction (0–1); ``pulse`` thickens the ring in the last seconds."""
        self._fraction = max(0.0, min(1.0, fraction))
        self._pulse = pulse
        self.update()

    @override
    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        width = 14 if self._pulse else 10
        rect = QRectF(self.rect()).adjusted(width, width, -width, -width)
        palette = self.palette()
        painter.setPen(QPen(palette.mid().color(), width))
        painter.drawEllipse(rect)
        pen = QPen(palette.highlight().color(), width)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.drawArc(rect, 90 * 16, int(-360 * 16 * self._fraction))
        painter.end()


class NoticeBanner(QFrame):
    """A dismissible, non-blocking notice."""

    dismissed = Signal()

    def __init__(self, text: str, severity: Severity = Severity.INFO) -> None:
        super().__init__()
        self.setProperty("role", "banner")
        row = QHBoxLayout(self)
        row.setContentsMargins(16, 8, 8, 8)
        role = {Severity.ERROR: "error", Severity.WARNING: "warning"}.get(severity)
        self.text = label(text, role)
        row.addWidget(self.text, 1)
        close = button(tr("Dismiss"), "ghost", on_click=self._dismiss)
        row.addWidget(close)

    def _dismiss(self) -> None:
        self.hide()
        self.dismissed.emit()


class IssueList(QWidget):
    """Messages for a list of issues, errors first, with optional quick-fix buttons."""

    def __init__(self) -> None:
        super().__init__()
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(6)

    def set_issues(
        self,
        issues: Sequence[Issue],
        *,
        category_name: Callable[[str], str] | None = None,
        quick_fix: Callable[[Issue], tuple[str, Callable[[], None]] | None] | None = None,
        include_info: bool = False,
    ) -> None:
        """Replace the shown issues."""
        clear_layout(self._layout)
        order = {Severity.ERROR: 0, Severity.WARNING: 1, Severity.INFO: 2}
        for issue in sorted(issues, key=lambda i: order[i.severity]):
            if issue.severity is Severity.INFO and not include_info:
                continue
            row = QWidget()
            line = QHBoxLayout(row)
            line.setContentsMargins(0, 0, 0, 0)
            role = {Severity.ERROR: "error", Severity.WARNING: "warning"}.get(
                issue.severity, "muted"
            )
            text = label(issue_text(issue, category_name), role)
            text.setProperty("code", issue.code)
            line.addWidget(text, 1)
            fix = quick_fix(issue) if quick_fix is not None else None
            if fix is not None:
                line.addWidget(
                    button(fix[0], "secondary", on_click=fix[1], name=f"fix-{issue.code}")
                )
            self._layout.addWidget(row)
        self.setVisible(self._layout.count() > 0)

    def texts(self) -> list[str]:
        """The shown messages (for tests and accessibility)."""
        return [w.text() for w in self.findChildren(QLabel)]


class Toast(QFrame):
    """A short message at the bottom of the window, with an optional action (e.g. Undo)."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setProperty("role", "toast")
        row = QHBoxLayout(self)
        row.setContentsMargins(16, 8, 8, 8)
        self.message = label("", wrap=False)
        row.addWidget(self.message)
        self.action = button("", "secondary")
        row.addWidget(self.action)
        self._callback: Callable[[], None] | None = None
        self.action.clicked.connect(self._act)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)
        self.hide()

    def show_message(
        self,
        text: str,
        action: str | None = None,
        callback: Callable[[], None] | None = None,
        timeout_ms: int = 6000,
    ) -> None:
        """Show a message for a few seconds."""
        self.message.setText(text)
        self._callback = callback
        self.action.setVisible(bool(action))
        self.action.setText(action or "")
        self.action.setAccessibleName(action or "")
        self.adjustSize()
        self._place()
        self.show()
        self.raise_()
        self._timer.start(timeout_ms)

    @property
    def has_action(self) -> bool:
        """Whether an action (e.g. Undo) is on offer right now."""
        return self._callback is not None and self.isVisible()

    def dismiss(self) -> None:
        """Hide now and withdraw the action."""
        self._callback = None
        self._timer.stop()
        self.hide()

    def _act(self) -> None:
        callback, self._callback = self._callback, None
        self.hide()
        if callback is not None:
            callback()

    def _place(self) -> None:
        parent = self.parentWidget()
        if parent is None:
            return
        self.move((parent.width() - self.width()) // 2, parent.height() - self.height() - 24)


class ModeCard(ActionButton):
    """A large selectable card with a title and a wrapped one-line description."""

    def __init__(self, title: str, description: str) -> None:
        super().__init__("")
        self.setCheckable(True)
        self.setProperty("variant", "mode")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName(title)
        self.setAccessibleDescription(description)
        column = QVBoxLayout(self)
        column.setContentsMargins(20, 14, 20, 14)
        column.setSpacing(4)
        self.title = label(title, "mode-title")
        self.description = label(description, "muted")
        for text in (self.title, self.description):
            text.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            column.addWidget(text)
        column.addStretch(1)
        self.setMinimumHeight(112)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)


class Stepper(QWidget):
    """``−  value  +`` with large targets (spec §14.5: the imposter stepper).

    ``value_changed`` fires only for the user's steps, never for :meth:`set_value`.
    """

    value_changed = Signal(int)

    def __init__(self, name: str, step: int = 1) -> None:
        super().__init__()
        self.setObjectName(name)
        self._value, self._minimum, self._maximum, self._stepsize = 1, 1, 1, step
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        minus = "\N{MINUS SIGN}"
        self.minus = button(minus, name=f"{name}-minus", on_click=lambda: self._step(-1))
        self.value_label = label("", "stepper", wrap=False, name=f"{name}-value")
        self.value_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.value_label.setMinimumWidth(48)
        self.plus = button("+", name=f"{name}-plus", on_click=lambda: self._step(1))
        for widget in (self.minus, self.value_label, self.plus):
            row.addWidget(widget)
        self._update()

    def set_accessible_names(self, value: str, decrease: str, increase: str) -> None:
        """Names for screen readers."""
        self.value_label.setAccessibleName(value)
        self.minus.setAccessibleName(decrease)
        self.plus.setAccessibleName(increase)

    def value(self) -> int:
        """The shown value."""
        return self._value

    def set_range(self, minimum: int, maximum: int) -> None:
        """Bounds for the user's steps (a stored value outside them is still shown)."""
        self._minimum, self._maximum = minimum, max(minimum, maximum)
        self._update()

    def set_value(self, value: int) -> None:
        """Show a value without emitting ``valueChanged``."""
        self._value = value
        self._update()

    def _step(self, delta: int) -> None:
        target = min(self._maximum, max(self._minimum, self._value + delta * self._stepsize))
        if target != self._value:
            self._value = target
            self._update()
            self.value_changed.emit(target)

    def _update(self) -> None:
        self.value_label.setText(str(self._value))
        self.minus.setEnabled(self._value > self._minimum)
        self.plus.setEnabled(self._value < self._maximum)

"""Lobby (screen 2): the players at the left, the next round and Start at the right."""

from __future__ import annotations

from typing import Any, override

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QKeySequence, QResizeEvent, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
    QWidget,
)

from imposter.app.views import LobbyView, PlayerView
from imposter.core.config import GameConfig
from imposter.core.modes import get_mode
from imposter.core.modes.base import BoolOption, resolve_options
from imposter.core.rules import NAME_MAX_LENGTH
from imposter.shared.issues import Issue, Severity
from imposter.ui.messages import (
    clock_text,
    issue_text,
    mode_name,
    option_summary,
    strategy_text,
    tr,
)
from imposter.ui.navigator import Screen
from imposter.ui.screens.fixes import quick_fixes
from imposter.ui.theme import tokens
from imposter.ui.widgets.common import (
    Avatar,
    ElidedLabel,
    IssueList,
    Page,
    SidePanel,
    button,
    label,
    restyle,
)

PLAYER_ID = Qt.ItemDataRole.UserRole
NARROW_ROW = 440


def summary_text(config: GameConfig, enabled: int, total: int) -> str:
    """The round's settings, one per line: "Classic", "1 imposter", "4 categories" and so on."""
    parts = [mode_name(config.mode)]
    count = config.imposter_count
    parts.append(tr("1 imposter") if count == 1 else tr("{n} imposters").format(n=count))
    if config.categories.use_all or enabled == total:
        parts.append(tr("All categories"))
    else:
        parts.append(tr("1 category") if enabled == 1 else tr("{n} categories").format(n=enabled))
    mode = get_mode(config.mode)
    if mode is not None:
        options = resolve_options(mode, config.options_for(mode.id))
        for descriptor in mode.options:
            if isinstance(descriptor, BoolOption):
                text = option_summary(mode.id, descriptor.key, options.get(descriptor.key))
                if text is not None:
                    parts.append(text)
    parts.append(strategy_text(config.selection.strategy.value)[0])
    if config.timer.enabled:
        parts.append(tr("Timer {time}").format(time=clock_text(config.timer.seconds)))
    return "\n".join(parts)


def moved_player(before: list[str], after: list[str]) -> str | None:
    """The one player whose move turns ``before`` into ``after`` (``None`` if not one move)."""
    if before == after or sorted(before) != sorted(after):
        return None
    for player_id in before:
        if [p for p in before if p != player_id] == [p for p in after if p != player_id]:
            return player_id
    return None


class PlayerRow(QWidget):
    """Drag handle, avatar, name (or the rename field), Playing toggle, Rename, Remove."""

    def __init__(self, screen: LobbyScreen, player: PlayerView) -> None:
        super().__init__()
        self.lobby = screen
        self.player_id = player.id
        self.setProperty("player_id", player.id)
        self.setObjectName(f"player-{player.id}")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(4, 4, 4, 4)
        outer.setSpacing(2)
        line = QHBoxLayout()
        line.setSpacing(12)
        outer.addLayout(line)
        handle = QLabel()
        handle.setProperty("glyph", "grip")
        handle.setFixedSize(20, 24)
        handle.setToolTip(tr("Drag to change the order (or Alt+↑ / Alt+↓)"))
        handle.setCursor(Qt.CursorShape.OpenHandCursor)
        line.addWidget(handle)
        line.addWidget(Avatar(player.initials, player.color, 36))
        self.name = ElidedLabel(player.name, name="player-name")  # never widens the row
        if not player.active:
            self.name.setProperty("role", "muted")
        line.addWidget(self.name, 1)
        self.editor = QLineEdit(player.name)
        self.editor.setObjectName("rename")
        self.editor.setMaxLength(NAME_MAX_LENGTH)
        self.editor.setAccessibleName(tr("New name for {name}").format(name=player.name))
        self.editor.returnPressed.connect(self.commit_edit)
        self.editor.hide()
        line.addWidget(self.editor, 1)
        self.playing = QCheckBox(tr("Playing"))
        self.playing.setObjectName("playing")
        self.playing.setToolTip(tr("Playing"))
        self.playing.setChecked(player.active)
        self.playing.setAccessibleName(tr("{name} is playing").format(name=player.name))
        self.playing.toggled.connect(lambda on: screen.set_active(player.id, on))
        line.addWidget(self.playing)
        actions = QHBoxLayout()
        actions.setSpacing(0)
        line.addLayout(actions)
        self.edit = button("", "icon", on_click=self._edit_or_save, name="edit")
        self.edit.setProperty("glyph", "pencil")
        self.edit.setToolTip(tr("Rename"))
        self.edit.setAccessibleName(tr("Rename {name}").format(name=player.name))
        actions.addWidget(self.edit)
        self.remove = button("", "icon", on_click=lambda: screen.remove(player.id), name="remove")
        self.remove.setProperty("glyph", "trash")
        self.remove.setToolTip(tr("Remove"))
        self.remove.setAccessibleName(tr("Remove {name}").format(name=player.name))
        actions.addWidget(self.remove)
        self.error = label("", "error", name="rename-error")
        self.error.hide()
        outer.addWidget(self.error)

    @override
    def resizeEvent(self, event: QResizeEvent) -> None:
        """In a narrow row the name needs the room more than the checkbox's word does."""
        super().resizeEvent(event)
        self.playing.setText(tr("Playing") if event.size().width() >= NARROW_ROW else "")

    @property
    def editing(self) -> bool:
        """Whether the rename field is open."""
        return not self.editor.isHidden()

    def begin_edit(self) -> None:
        """Open the rename field."""
        self.name.hide()
        self.editor.show()
        self.edit.setProperty("glyph", "save")
        self.edit.setToolTip(tr("Save"))
        self.edit.setAccessibleName(tr("Save the name"))
        restyle(self.edit)
        self.editor.setFocus()
        self.editor.selectAll()

    def commit_edit(self) -> None:
        """Rename; errors stay inline with the field open."""
        issues = self.lobby.rename(self.player_id, self.editor.text())
        errors = [i for i in issues if i.severity is Severity.ERROR]
        if errors:
            self.error.setText(issue_text(errors[0]))
            self.error.show()
            self.editor.setFocus()

    def _edit_or_save(self) -> None:
        if self.editing:
            self.commit_edit()
        else:
            self.begin_edit()


class LobbyScreen(Screen):
    """Game setup: everything about who plays, plus the configuration summary."""

    name = "lobby"

    def __init__(self, window: Any) -> None:
        super().__init__(window)
        self._view: LobbyView | None = None
        self._undo_token: str | None = None
        self._building = False
        page = Page(self, width=tokens.WIDE_MAX_WIDTH)
        panes = QHBoxLayout()
        panes.setSpacing(28)
        page.column.addLayout(panes)
        column = QVBoxLayout()
        column.setSpacing(12)
        panes.addLayout(column, 1)
        header = QHBoxLayout()
        header.addStrut(tokens.CONTROL_HEIGHT + 4)  # as tall as "Main menu" beside it
        header.addWidget(label(tr("Players"), "title"))
        self.count = label("", "muted", name="count")  # beside the title, not on its own line
        header.addSpacing(8)
        header.addWidget(self.count, 1, Qt.AlignmentFlag.AlignBaseline)
        column.addLayout(header)

        add_row = QHBoxLayout()
        self.add_field = QLineEdit()
        self.add_field.setObjectName("add-player")
        self.add_field.setPlaceholderText(tr("Add a player…"))
        self.add_field.setAccessibleName(tr("Add a player"))
        self.add_field.setMaxLength(NAME_MAX_LENGTH)
        self.add_field.returnPressed.connect(self._add)
        add_row.addWidget(self.add_field, 1)
        self.add_button = button(tr("Add"), on_click=self._add, name="add")
        add_row.addWidget(self.add_button)
        column.addLayout(add_row)
        self.add_error = label("", "error", name="add-error")
        self.add_error.hide()
        self.add_field.textEdited.connect(lambda _text: self.add_error.hide())
        column.addWidget(self.add_error)
        self.empty = label(tr("Add at least 3 players to start"), "muted", name="empty")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        column.addWidget(self.empty, 1)  # takes the list's spare height while it is hidden

        self.list = QListWidget()
        self.list.setObjectName("players")
        self.list.setAccessibleName(tr("Players"))
        self.list.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.list.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        model = self.list.model()
        model.rowsMoved.connect(lambda *_args: self._schedule_sync())
        model.rowsInserted.connect(lambda *_args: self._schedule_sync())
        column.addWidget(self.list, 1)

        self.issues = IssueList()
        column.addWidget(self.issues)

        side = QVBoxLayout()
        side.setSpacing(12)
        panes.addLayout(side)
        menu = button(tr("Main menu"), "ghost", on_click=self.on_escape, name="menu")
        side.addWidget(menu, 0, Qt.AlignmentFlag.AlignRight)
        round_panel = SidePanel()
        round_panel.body.addWidget(label(tr("Next round"), "subtitle"))
        self.summary = label("", name="summary")
        round_panel.body.addWidget(self.summary)
        round_panel.body.addWidget(button(tr("Change"), on_click=self._options, name="change"))
        side.addWidget(round_panel)
        side.addStretch(1)
        self.custom = button(tr("Custom word…"), on_click=self._custom, name="custom-word")
        side.addWidget(self.custom)
        self.start = button(tr("Start round"), "primary", on_click=self._start, name="start")
        side.addWidget(self.start)

        shortcuts = (
            (QKeySequence(Qt.Key.Key_Delete), self._remove_focused),
            (QKeySequence(QKeySequence.StandardKey.Undo), self.undo),
            (QKeySequence(Qt.Modifier.ALT | Qt.Key.Key_Up), lambda: self._move_focused(-1)),
            (QKeySequence(Qt.Modifier.ALT | Qt.Key.Key_Down), lambda: self._move_focused(1)),
        )
        for sequence, action in shortcuts:
            shortcut = QShortcut(sequence, self)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.activated.connect(action)

    # ------------------------------------------------------------------ lifecycle
    @override
    def on_enter(self, **kwargs: Any) -> None:
        self.add_error.hide()
        self.refresh()
        if self._view is not None and not self._view.players:
            self.add_field.setFocus()
        else:
            self.start.setFocus()

    @override
    def on_escape(self) -> None:
        for row in self.rows():
            if row.editing:
                self.refresh()  # Esc cancels a rename first
                return
        self.window_.navigator.go("main_menu")

    # ------------------------------------------------------------------ rendering
    def refresh(self, focus_player: str | None = None) -> None:
        """Rebuild the screen from a fresh lobby view."""
        view = self.services.lobby_view()
        self._view = view
        self._building = True
        try:
            self.list.clear()
            for player in view.players:
                item = QListWidgetItem()
                item.setData(PLAYER_ID, player.id)
                row = PlayerRow(self, player)
                item.setSizeHint(row.sizeHint())
                self.list.addItem(item)
                self.list.setItemWidget(item, row)
                if player.id == focus_player:
                    self.list.setCurrentItem(item)
        finally:
            self._building = False
        has_players = bool(view.players)
        self.list.setVisible(has_players)
        self.empty.setVisible(not has_players)
        if view.sitting_out_count:
            self.count.setText(
                tr("{a} playing · {s} sitting out").format(
                    a=view.active_count, s=view.sitting_out_count
                )
            )
        else:
            self.count.setText(tr("{a} playing").format(a=view.active_count))
        self.count.setVisible(has_players)
        self.add_field.setEnabled(view.can_add)
        self.add_button.setEnabled(view.can_add)
        self.add_field.setPlaceholderText(
            tr("Add a player…") if view.can_add else tr("The player list is full")
        )
        summary = view.summary
        self.summary.setText(
            summary_text(summary.config, summary.enabled_categories, summary.total_categories)
        )
        shown = [*view.check.errors, *view.check.warnings] if has_players else []
        self.issues.set_issues(
            shown,
            category_name=self.category_name,
            quick_fix=quick_fixes(self.services, self.refresh),
        )
        self.start.setEnabled(view.can_start)
        if focus_player is not None:
            self.list.setFocus()

    def rows(self) -> list[PlayerRow]:
        """The player rows in seating order."""
        rows = []
        for index in range(self.list.count()):
            row = self.list.itemWidget(self.list.item(index))
            if isinstance(row, PlayerRow):
                rows.append(row)
        return rows

    def row(self, player_id: str) -> PlayerRow | None:
        """One player's row."""
        return next((r for r in self.rows() if r.player_id == player_id), None)

    # ------------------------------------------------------------------ player actions
    def _add(self) -> None:
        issues = self.services.add_player(self.add_field.text())
        errors = [i for i in issues if i.severity is Severity.ERROR]
        if errors:
            self.add_error.setText(issue_text(errors[0]))
            self.add_error.show()
            self.add_field.setFocus()
            return
        self.add_error.hide()
        self.add_field.clear()
        self.refresh()
        for issue in issues:  # e.g. P08: the new player sits out
            self.window_.show_toast(issue_text(issue))
        self.add_field.setFocus()

    def rename(self, player_id: str, name: str) -> list[Issue]:
        """Rename a player; re-renders on success."""
        issues = self.services.rename_player(player_id, name)
        if not any(i.severity is Severity.ERROR for i in issues):
            self.refresh(focus_player=player_id)
        return issues

    def set_active(self, player_id: str, active: bool) -> None:
        """Playing / sitting out."""
        if self._building:
            return
        issues = self.services.set_active(player_id, active)
        for issue in issues:
            self.window_.show_toast(issue_text(issue))
        self.refresh(focus_player=player_id)

    def remove(self, player_id: str) -> None:
        """Remove a player, with an Undo toast (spec §14.1: forgiving)."""
        player = self.services.player(player_id)
        token, issues = self.services.remove_player(player_id)
        if token is None:
            for issue in issues:
                self.window_.show_toast(issue_text(issue))
            return
        self._undo_token = token
        self.refresh()
        name = player.name if player is not None else ""
        self.window_.show_toast(tr("Removed {name}").format(name=name), tr("Undo"), self.undo)

    def undo(self) -> None:
        """Undo the last removal (Ctrl+Z); only between rounds, like every roster change."""
        if self._undo_token is None or self.services.phase is not None:
            return
        token, self._undo_token = self._undo_token, None
        self.window_.toast.dismiss()  # the offer is used up; a refusal replaces it below
        issues = self.services.undo_remove(token)
        for issue in issues:
            self.window_.show_toast(issue_text(issue))
        self.refresh()

    def move_player(self, player_id: str, index: int) -> None:
        """Move a player to a seat."""
        self.services.move_player(player_id, index)
        self.refresh(focus_player=player_id)

    def focused_player(self) -> str | None:
        """The player whose row (or list item) has keyboard focus."""
        widget = QApplication.focusWidget()
        while widget is not None and widget is not self:
            player_id = widget.property("player_id")
            if isinstance(player_id, str) and player_id:
                return player_id
            widget = widget.parentWidget()
        item = self.list.currentItem()
        if item is not None and self.list.hasFocus():
            value = item.data(PLAYER_ID)
            return value if isinstance(value, str) else None
        return None

    def _remove_focused(self) -> None:
        player_id = self.focused_player()
        if player_id is not None:
            self.remove(player_id)
            self.list.setFocus()

    def _move_focused(self, step: int) -> None:
        player_id = self.focused_player()
        if player_id is None or self._view is None:
            return
        order = [p.id for p in self._view.players]
        index = order.index(player_id) + step
        if 0 <= index < len(order):
            self.move_player(player_id, index)

    def _schedule_sync(self) -> None:
        if not self._building:
            QTimer.singleShot(0, self, self.sync_order_from_list)

    def sync_order_from_list(self) -> None:
        """After a drag and drop: apply the list's order to the roster."""
        if self._view is None:
            return
        after = []
        for index in range(self.list.count()):
            value = self.list.item(index).data(PLAYER_ID)
            if isinstance(value, str):
                after.append(value)
        before = [p.id for p in self._view.players]
        player_id = moved_player(before, after)
        if player_id is not None:
            self.move_player(player_id, after.index(player_id))
        elif after != before:
            self.refresh()

    # ------------------------------------------------------------------ navigation
    def _options(self) -> None:
        self.window_.navigator.go("game_options")

    def _custom(self) -> None:
        self.window_.navigator.go("custom_word", back="lobby")

    def _start(self) -> None:
        handoff, issues = self.services.start_round()
        if handoff is None:
            self.refresh()
            self.issues.set_issues(
                issues,
                category_name=self.category_name,
                quick_fix=quick_fixes(self.services, self.refresh),
            )
            return
        self.window_.navigator.go("reveal")

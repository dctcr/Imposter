"""Lobby: adding, renaming, removing (with undo), reordering and sitting out (spec §13.2)."""

from __future__ import annotations

from dataclasses import replace

from PySide6.QtCore import QModelIndex, Qt
from PySide6.QtGui import QFontInfo
from PySide6.QtWidgets import QApplication, QWidget

from imposter.core import codes
from imposter.core.rules import NAME_MAX_LENGTH
from imposter.shared.issues import error
from imposter.ui.messages import issue_text
from tests.app.helpers import NAMES
from tests.ui.conftest import Gui, settle


def names(gui: Gui) -> list[str]:
    return [p.name for p in gui.services.lobby_view().players]


def test_enter_adds_and_keeps_typing_in_the_field(gui: Gui) -> None:
    lobby = gui.to_lobby()
    assert lobby.empty.isVisible() and not lobby.list.isVisible()
    gui.type_into(lobby.add_field, "Avery")
    gui.type_into(lobby.add_field, "Blake")
    assert names(gui) == ["Avery", "Blake"]
    assert lobby.add_field.text() == ""
    assert QApplication.focusWidget() is lobby.add_field
    assert [r.name.text() for r in lobby.rows()] == ["Avery", "Blake"]
    assert not lobby.empty.isVisible() and lobby.list.isVisible()
    assert lobby.count.text() == "2 playing"
    assert not lobby.start.isEnabled()  # three players at least


def test_a_rejected_name_stays_in_the_field_with_the_reason(gui: Gui) -> None:
    lobby = gui.to_lobby()
    gui.type_into(lobby.add_field, "Avery")
    gui.type_into(lobby.add_field, "avery ")
    assert names(gui) == ["Avery"]
    assert lobby.add_error.isVisible() and lobby.add_error.text()
    assert lobby.add_field.text() == "avery "
    gui.qtbot.keyClicks(lobby.add_field, "x")  # editing hides the message
    assert not lobby.add_error.isVisible()
    assert lobby.add_field.maxLength() == NAME_MAX_LENGTH


def test_start_needs_three_active_players(gui: Gui) -> None:
    gui.add_players(3)
    assert gui.lobby.start.isEnabled()
    gui.click(gui.lobby.rows()[0].playing)  # sit out
    assert gui.lobby.count.text() == "2 playing · 1 sitting out"
    assert not gui.lobby.start.isEnabled()
    assert gui.lobby.issues.texts()
    gui.click(gui.lobby.rows()[0].playing)
    assert gui.lobby.start.isEnabled()


def test_inline_rename(gui: Gui) -> None:
    gui.add_players(3)
    lobby = gui.lobby
    row = lobby.rows()[1]
    gui.click(row.edit)
    assert row.editing and QApplication.focusWidget() is row.editor
    gui.type_into(row.editor, "Robin")
    assert names(gui)[1] == "Robin"
    assert not lobby.rows()[1].editing
    assert lobby.rows()[1].name.text() == "Robin"


def test_a_rename_conflict_keeps_the_field_open(gui: Gui) -> None:
    gui.add_players(3)
    row = gui.lobby.rows()[1]
    gui.click(row.edit)
    gui.type_into(row.editor, NAMES[0].upper())
    assert names(gui)[1] == NAMES[1]
    assert row.editing and row.error.isVisible() and row.error.text()


def test_escape_cancels_a_rename(gui: Gui) -> None:
    gui.add_players(3)
    row = gui.lobby.rows()[0]
    gui.click(row.edit)
    gui.type_into(row.editor, "Nobody", enter=False)
    gui.key(row.editor, Qt.Key.Key_Escape)
    assert gui.current == "lobby"
    assert not any(r.editing for r in gui.lobby.rows())
    assert names(gui)[0] == NAMES[0]


def test_remove_then_undo_from_the_toast(gui: Gui) -> None:
    gui.add_players(4)
    before = names(gui)
    gui.click(gui.lobby.rows()[1].remove)
    assert names(gui) == [before[0], *before[2:]]
    toast = gui.window.toast
    assert toast.isVisible() and before[1] in toast.message.text()
    gui.click(toast.action)
    assert names(gui) == before
    assert not toast.isVisible()


def test_the_undo_offer_stays_in_the_lobby(gui: Gui) -> None:
    """Regression (M5 random walk): Undo clicked during a round raised a phase error."""
    gui.add_players(5)
    gui.click(gui.lobby.rows()[0].remove)
    toast = gui.window.toast
    assert toast.has_action
    gui.start_round()
    assert not toast.isVisible() and not toast.has_action
    gui.key(gui.window, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
    assert gui.dialogs.errors == []
    assert len(gui.services.lobby_view().players) == 4  # still removed


def test_a_refused_undo_says_why(gui: Gui) -> None:
    """Regression (M5): the reason a removal cannot be undone was hidden at once."""
    gui.add_players(4)
    removed = names(gui)[0]
    gui.click(gui.lobby.rows()[0].remove)
    toast = gui.window.toast
    action = toast.action
    gui.type_into(gui.lobby.add_field, removed)  # someone else takes the name meanwhile
    assert names(gui).count(removed) == 1
    gui.lobby.list.setFocus()
    gui.key(gui.lobby.list, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
    assert toast.isVisible() and not toast.has_action and not action.isVisible()
    assert toast.message.text() == issue_text(error(codes.NAME_TAKEN))
    assert names(gui).count(removed) == 1


def test_delete_key_removes_and_ctrl_z_restores(gui: Gui) -> None:
    gui.add_players(4)
    before = names(gui)
    lobby = gui.lobby
    lobby.list.setCurrentRow(2)
    lobby.list.setFocus()
    gui.key(lobby.list, Qt.Key.Key_Delete)
    assert names(gui) == [*before[:2], before[3]]
    lobby.list.setFocus()
    gui.key(lobby.list, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
    assert names(gui) == before


def test_delete_in_the_name_field_edits_text_only(gui: Gui) -> None:
    gui.add_players(3)
    lobby = gui.lobby
    gui.type_into(lobby.add_field, "Dana", enter=False)
    lobby.add_field.home(False)
    gui.key(lobby.add_field, Qt.Key.Key_Delete)
    assert lobby.add_field.text() == "ana"
    assert len(names(gui)) == 3


def test_alt_arrows_move_the_focused_player(gui: Gui) -> None:
    gui.add_players(4)
    before = names(gui)
    lobby = gui.lobby
    lobby.list.setCurrentRow(0)
    lobby.list.setFocus()
    gui.key(lobby.list, Qt.Key.Key_Down, Qt.KeyboardModifier.AltModifier)
    assert names(gui) == [before[1], before[0], *before[2:]]
    gui.key(lobby.list, Qt.Key.Key_Down, Qt.KeyboardModifier.AltModifier)
    assert names(gui) == [before[1], before[2], before[0], before[3]]
    gui.key(lobby.list, Qt.Key.Key_Up, Qt.KeyboardModifier.AltModifier)
    assert names(gui) == [before[1], before[0], *before[2:]]


def test_drag_and_drop_order_is_saved(gui: Gui) -> None:
    gui.add_players(4)
    before = names(gui)
    model = gui.lobby.list.model()
    assert model.moveRows(QModelIndex(), 0, 1, QModelIndex(), 4)  # first to last
    gui.qtbot.waitUntil(lambda: names(gui) == [*before[1:], before[0]], timeout=2000)
    assert [r.name.text() for r in gui.lobby.rows()] == names(gui)


def test_too_many_imposters_offers_a_quick_fix(gui: Gui) -> None:
    gui.add_players(4)
    gui.services.update_config(replace(gui.services.config, imposter_count=3))
    gui.to_lobby().refresh()
    assert not gui.lobby.start.isEnabled()
    fix = gui.button("fix-G03", gui.lobby)
    assert fix.text() == "Use 1 imposter"
    gui.click(fix)
    assert gui.services.config.imposter_count == 1
    assert gui.lobby.start.isEnabled()


def test_summary_card_shows_the_configuration(gui: Gui) -> None:
    gui.add_players(3)
    text = gui.lobby.summary.text()
    assert text.startswith("Classic\n1 imposter\n")
    gui.click(gui.button("change"))
    assert gui.current == "game_options"


def test_players_and_order_survive_a_restart(make_gui, tmp_path) -> None:  # type: ignore[no-untyped-def]
    data = tmp_path / "shared"
    first = make_gui(data_dir=data)
    first.add_players(4)
    first.lobby.list.setCurrentRow(3)
    first.lobby.list.setFocus()
    first.key(first.lobby.list, Qt.Key.Key_Up, Qt.KeyboardModifier.AltModifier)
    first.click(first.lobby.rows()[0].playing)
    expected = [(p.name, p.active) for p in first.services.lobby_view().players]
    first.window.close()
    second = make_gui(data_dir=data)
    second.to_lobby()
    assert [(r.name.text(), r.playing.isChecked()) for r in second.lobby.rows()] == expected


def fully_visible_rows(gui: Gui) -> int:
    lobby = gui.lobby
    viewport = lobby.list.viewport().rect()
    return sum(
        viewport.contains(lobby.list.visualItemRect(lobby.list.item(i)))
        for i in range(lobby.list.count())
    )


def layout_report(gui: Gui) -> str:
    """Where the lobby's space went, for a failure message."""
    lobby, summary = gui.lobby, gui.lobby.summary
    font, metrics = QFontInfo(summary.font()), summary.fontMetrics()
    rows = [lobby.list.visualItemRect(lobby.list.item(i)) for i in range(lobby.list.count())]
    parts = [
        f"platform {QApplication.platformName()}, style {QApplication.style().name()!r}",
        f"font {font.family()!r} {font.pixelSize()}px, line {metrics.lineSpacing()}px",
        f"window {gui.window.size().toTuple()}, list {lobby.list.geometry().getRect()}",
        f"viewport {lobby.list.viewport().rect().getRect()}",
        "rows " + ", ".join(str(r.getRect()) for r in rows[:4]),
        f"summary {summary.geometry().getRect()} for {metrics.horizontalAdvance(summary.text())}px"
        f" of text, {summary.heightForWidth(summary.width())}px high at its width",
        "lobby children "
        + ", ".join(
            f"{w.objectName() or type(w).__name__}:{w.geometry().height()}"
            for w in lobby.findChildren(QWidget)
            if w.parent() is lobby.list.parent() and w.isVisible()
        ),
    ]
    return "; ".join(parts)


def test_the_minimum_window_still_shows_four_players(gui: Gui) -> None:
    """Audit U-2: at 720 × 540 the actions shared the height with only two rows."""
    gui.add_players(6)
    gui.window.resize(720, 540)
    settle()
    assert gui.window.height() == 540
    assert fully_visible_rows(gui) >= 4, layout_report(gui)


def test_long_names_never_make_the_list_scroll_sideways(gui: Gui) -> None:
    """Audit T-10: a row was as wide as its name. Long names (or Windows' wider font
    metrics, with short ones) pushed it past the list, and the horizontal scroll bar
    that appeared left no row fully visible at the smallest window size."""
    names = tuple(f"{i}" + "W" * (NAME_MAX_LENGTH - 1) for i in range(6))
    gui.add_players(6, names)
    gui.window.resize(720, 540)
    settle()
    assert not gui.lobby.list.horizontalScrollBar().isVisible(), layout_report(gui)
    assert fully_visible_rows(gui) >= 4, layout_report(gui)
    name = gui.lobby.rows()[0].name
    assert name.text() == names[0]  # the whole name stays the text (and accessible name)
    assert name.shown_text.endswith("…") and len(name.shown_text) < len(names[0])
    assert name.toolTip() == names[0]  # shown in full on hover while it is cut


def test_short_names_are_shown_whole_without_a_tooltip(gui: Gui) -> None:
    gui.add_players(3)
    for row in gui.lobby.rows():
        assert row.name.shown_text == row.name.text()
        assert row.name.toolTip() == ""


def test_the_empty_lobby_keeps_the_summary_compact(gui: Gui) -> None:
    """Audit U-1: with no list to stretch, the summary card took the spare height."""
    lobby = gui.to_lobby()
    settle()
    summary = lobby.summary.parentWidget()
    assert summary is not None
    assert summary.height() <= summary.sizeHint().height() + 8
    assert lobby.empty.height() > summary.height()


def test_the_minimum_window_shows_ordinary_names_whole(gui: Gui) -> None:
    """The two-pane lobby leaves the list less width: names win over the checkbox's word."""
    gui.add_players(6)
    gui.window.resize(720, 540)
    settle()
    for row in gui.lobby.rows():
        assert row.name.shown_text == row.name.text()

"""Settings (screen 8): appearance, data resets, content report, about."""

from __future__ import annotations

import platform
from collections.abc import Callable
from dataclasses import replace
from functools import partial
from typing import Any, override

import PySide6
from PySide6.QtCore import Qt, QUrl, qVersion
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QCheckBox,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QRadioButton,
    QTableWidget,
    QTableWidgetItem,
    QWidget,
)

from imposter import APP_DISPLAY_NAME, __version__
from imposter.app.views import ContentOverview
from imposter.content.model import Difficulty, Source
from imposter.persistence.model import Theme
from imposter.ui.messages import difficulty_name, issue_text, mode_name, tr
from imposter.ui.navigator import Screen
from imposter.ui.theme.tokens import SETTINGS_WIDTH
from imposter.ui.widgets.common import Page, Section, button, label

_THEMES = ((Theme.SYSTEM, "Match the system"), (Theme.LIGHT, "Light"), (Theme.DARK, "Dark"))


class SettingsScreen(Screen):
    """Reachable from the main menu only, so never during a round (spec §9.1)."""

    name = "settings"

    def __init__(self, window: Any) -> None:
        super().__init__(window)
        self.open_folder: Callable[[QUrl], bool] = QDesktopServices.openUrl
        page = Page(self, scroll=True, width=SETTINGS_WIDTH)
        column = page.column
        header = QHBoxLayout()
        header.addWidget(label(tr("Settings"), "title"), 1)
        header.addWidget(button(tr("Back"), "ghost", on_click=self.on_escape, name="back"))
        column.addLayout(header)

        appearance = Section(tr("Appearance"))
        themes = QHBoxLayout()
        themes.setSpacing(24)
        self.theme_group = QButtonGroup(self)
        self.theme_buttons: dict[Theme, QRadioButton] = {}
        for theme, text in _THEMES:
            radio = QRadioButton(tr(text))
            radio.setObjectName(f"theme-{theme.value}")
            radio.toggled.connect(lambda on, t=theme: self._set_theme(t) if on else None)
            self.theme_group.addButton(radio)
            self.theme_buttons[theme] = radio
            themes.addWidget(radio)
        themes.addStretch(1)
        appearance.body.addLayout(themes)
        self.reduced_motion = QCheckBox(tr("Reduce motion"))
        self.reduced_motion.setObjectName("reduced-motion")
        self.reduced_motion.toggled.connect(self._set_reduced_motion)
        appearance.body.addWidget(self.reduced_motion)
        column.addWidget(appearance)

        data = Section(tr("Data"))
        self.data_note = label("", "warning", name="data-note")
        data.body.addWidget(self.data_note)
        rows = QWidget()
        grid = QGridLayout(rows)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(20)
        grid.setVerticalSpacing(10)
        grid.setColumnStretch(0, 1)
        grid.addWidget(label(tr("Your players, history and word packs."), "muted"), 0, 0)
        grid.addWidget(
            button(tr("Open data folder"), on_click=self._open_folder, name="open-folder"), 0, 1
        )
        resets = (
            (
                "reset-imposters",
                tr("Reset imposter history"),
                tr("Everyone gets the same chance to be imposter again."),
                self.services.reset_imposter_history,
                tr("Imposter history reset"),
            ),
            (
                "reset-words",
                tr("Reset word history"),
                tr("Words you already played can come up again right away."),
                self.services.reset_word_history,
                tr("Word history reset"),
            ),
            (
                "reset-players",
                tr("Remove all players"),
                tr("The player list becomes empty."),
                self.services.reset_players,
                tr("All players removed"),
            ),
            (
                "reset-all",
                tr("Reset everything"),
                tr("Players, history, game options and appearance go back to the defaults."),
                self.services.reset_all,
                tr("Everything was reset"),
            ),
        )
        for row, (name, text, question, action, done) in enumerate(resets, start=1):
            grid.addWidget(label(question, "muted"), row, 0)
            grid.addWidget(
                button(  # the one red button comes last (audit U-3)
                    text,
                    "danger" if name == "reset-all" else None,
                    name=name,
                    on_click=partial(self._reset, text, question, action, done),
                ),
                row,
                1,
            )
        data.body.addWidget(rows)
        column.addWidget(data)

        content = Section(tr("Content"), stacked=True)
        self.content_summary = label("", "muted", name="content-summary")
        content.body.addWidget(self.content_summary)
        self.table = QTableWidget()
        self.table.setObjectName("content-table")
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setMinimumHeight(220)
        content.body.addWidget(self.table)
        self.content_issues = label("", "muted", name="content-issues")
        content.body.addWidget(self.content_issues)
        column.addWidget(content)

        about = Section(tr("About"))
        about.body.addWidget(
            label(
                tr("{app} {version}\nPython {python} · Qt {qt} · PySide6 {pyside}").format(
                    app=APP_DISPLAY_NAME,
                    version=__version__,
                    python=platform.python_version(),
                    qt=qVersion(),
                    pyside=PySide6.__version__,
                ),
                name="versions",
            )
        )
        about.body.addWidget(
            label(
                tr(
                    "Licensed under the Apache License 2.0. Uses Qt and Qt for Python (PySide6) "
                    "under the GNU LGPL v3, and the Gabarito and Nunito typefaces under the SIL "
                    "Open Font License 1.1. Works fully offline: nothing you enter leaves this "
                    "device."
                ),
                "muted",
            )
        )
        about.body.addWidget(
            label(
                tr(
                    "An independent project, not affiliated with or endorsed by Marvel, Disney "
                    "or their rights holders. Third-party names and trademarks belong to their "
                    "respective owners."
                ),
                "muted",
                name="trademarks",
            )
        )
        column.addWidget(about)
        column.addStretch(1)

    # ------------------------------------------------------------------ lifecycle
    @override
    def on_enter(self, **kwargs: Any) -> None:
        self.refresh()

    @override
    def on_escape(self) -> None:
        self.window_.navigator.go("main_menu")

    def refresh(self) -> None:
        """Show the stored preferences and the content report."""
        prefs = self.services.preferences
        for theme, radio in self.theme_buttons.items():
            radio.blockSignals(True)
            radio.setChecked(prefs.theme is theme)
            radio.blockSignals(False)
        self.reduced_motion.blockSignals(True)
        self.reduced_motion.setChecked(prefs.reduced_motion)
        self.reduced_motion.blockSignals(False)
        writable = self.services.writable
        self.data_note.setText(
            "" if writable else tr("The data folder is read-only: changes won't be kept.")
        )
        self.data_note.setVisible(not writable)
        self._render_content(self.services.content_overview())

    def _render_content(self, overview: ContentOverview) -> None:
        levels = [*Difficulty, None]
        modes = (
            [mode_id for mode_id, _n in overview.rows[0].eligible_by_mode] if overview.rows else []
        )
        headers = [tr("Category"), tr("Source"), tr("Words")]
        headers += [difficulty_name(d.value) if d is not None else tr("Unrated") for d in levels]
        headers += [tr("{mode} words").format(mode=mode_name(m)) for m in modes]
        self.table.clear()
        self.table.setColumnCount(len(headers))
        self.table.setHorizontalHeaderLabels(headers)
        self.table.setRowCount(len(overview.rows))
        for r, row in enumerate(overview.rows):
            counts = dict(row.by_difficulty)
            eligible = dict(row.eligible_by_mode)
            source = tr("Built-in") if row.source is Source.BUNDLED else tr("Your pack")
            values = [row.name, source, str(row.words)]
            values += [str(counts.get(d, 0)) for d in levels]
            values += [str(eligible.get(m, 0)) for m in modes]
            for c, value in enumerate(values):
                self.table.setItem(r, c, QTableWidgetItem(value))
        header = self.table.horizontalHeader()
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setStretchLastSection(True)
        words = sum(row.words for row in overview.rows)
        self.content_summary.setText(
            tr("{c} categories · {w} words · {s} files skipped").format(
                c=len(overview.rows), w=words, s=overview.files_skipped
            )
        )
        texts = [issue_text(issue, self.category_name) for issue in overview.issues]
        self.content_issues.setText(
            "\n".join(texts) if texts else tr("No problems found in the word lists.")
        )

    # ------------------------------------------------------------------ actions
    def _set_theme(self, theme: Theme) -> None:
        self.services.update_preferences(replace(self.services.preferences, theme=theme))
        self.window_.theme.set_preference(theme)

    def _set_reduced_motion(self, on: bool) -> None:
        self.services.update_preferences(replace(self.services.preferences, reduced_motion=on))

    def _reset(self, title: str, question: str, action: Callable[[], None], done: str) -> None:
        if not self.window_.confirm(title, question, tr("Reset")):
            return
        action()
        self.window_.theme.set_preference(self.services.preferences.theme)
        self.refresh()
        self.window_.show_toast(done)

    def _open_folder(self) -> None:
        self.open_folder(QUrl.fromLocalFile(str(self.services.data_dir)))

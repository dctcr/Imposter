"""Custom word setup (screen 4, spec §13.5): privacy prompt, then the setter's form."""

from __future__ import annotations

from typing import Any, override

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

from imposter.app.views import CustomWordContext, WordMatch
from imposter.core.custom import SETTER_OUTSIDE, CustomWordSpec
from imposter.core.modes.base import FieldRequirement
from imposter.core.rules import CATEGORY_LABEL_MAX_LENGTH, CUSTOM_TEXT_MAX_LENGTH
from imposter.shared.issues import Severity
from imposter.ui.messages import tr
from imposter.ui.navigator import Screen
from imposter.ui.widgets.common import Card, IssueList, Page, button, label


def _editable_combo(name: str, accessible: str) -> QComboBox:
    combo = QComboBox()
    combo.setEditable(True)
    combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
    combo.setObjectName(name)
    combo.setAccessibleName(accessible)
    line = combo.lineEdit()
    if line is not None:
        line.setMaxLength(CUSTOM_TEXT_MAX_LENGTH)
    return combo


class CustomWordScreen(Screen):
    """Only the setter looks; nothing typed here survives leaving the screen (RP8)."""

    name = "custom_word"

    def __init__(self, window: Any) -> None:
        super().__init__(window)
        self._back = "lobby"
        self._context: CustomWordContext | None = None
        self._matches: tuple[WordMatch, ...] = ()
        self._accepted: WordMatch | None = None
        self.set_ground("stage")
        page = Page(self, scroll=True)
        header = QHBoxLayout()
        header.addWidget(label(tr("Custom word"), "stage-title"), 1)
        header.addWidget(
            button(tr("Cancel"), "stage-ghost", on_click=self.on_escape, name="cancel")
        )
        page.column.addLayout(header)
        self.prompt = self._build_prompt()
        self.form = self._build_form()
        page.column.addWidget(self.prompt, 1)  # not a stack: it would be as tall as the form
        page.column.addWidget(self.form, 1)

    # ------------------------------------------------------------------ construction
    def _build_prompt(self) -> QWidget:
        panel = QWidget()
        column = QVBoxLayout(panel)
        column.addStretch(1)
        text = label(tr("Only the word setter should see the screen now."), "stage-title")
        text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        column.addWidget(text)
        more = label(
            tr("You pick the word, so you host this round and don't play it."), "stage-text"
        )
        more.setAlignment(Qt.AlignmentFlag.AlignCenter)
        column.addWidget(more)
        column.addStretch(2)
        self.continue_button = button(
            tr("I'm the word setter: continue"),
            "stage-primary",
            on_click=self._open_form,
            name="continue",
        )
        self.continue_button.setMinimumWidth(360)
        column.addWidget(self.continue_button, 0, Qt.AlignmentFlag.AlignHCenter)
        return panel

    def _build_form(self) -> QWidget:
        panel = QWidget()
        outer = QVBoxLayout(panel)
        outer.setContentsMargins(0, 0, 0, 0)
        card = Card(spacing=8, margins=28)
        outer.addWidget(card)
        outer.addStretch(1)
        column = card.body
        column.addWidget(label(tr("Who sets the word?"), "subtitle"))
        self.setter = QComboBox()
        self.setter.setObjectName("setter")
        self.setter.setAccessibleName(tr("Who sets the word"))
        self.setter.currentIndexChanged.connect(lambda _i: self._changed())
        column.addWidget(self.setter)

        column.addSpacing(10)
        column.addWidget(label(tr("Secret word"), "subtitle"))
        self.word = QLineEdit()
        self.word.setObjectName("secret-word")
        self.word.setAccessibleName(tr("Secret word"))
        self.word.setMaxLength(CUSTOM_TEXT_MAX_LENGTH)
        self.word.textEdited.connect(lambda _t: self._word_edited())
        column.addWidget(self.word)

        self.match_card = Card(role="banner", spacing=8, margins=12)
        self.match_text = label("", name="match-text")
        self.match_card.body.addWidget(self.match_text)
        match_row = QHBoxLayout()
        self.match_choice = QComboBox()
        self.match_choice.setObjectName("match-choice")
        self.match_choice.setAccessibleName(tr("Matching words"))
        match_row.addWidget(self.match_choice, 1)
        self.use_match = button(tr("Use it"), on_click=self._accept_match, name="use-match")
        match_row.addWidget(self.use_match)
        self.match_card.body.addLayout(match_row)
        column.addWidget(self.match_card)

        self.hint_box = QWidget()
        hint_column = QVBoxLayout(self.hint_box)
        hint_column.setContentsMargins(0, 10, 0, 0)
        hint_column.setSpacing(8)
        hint_column.addWidget(label(tr("Hint for the imposters"), "subtitle"))
        self.hint = _editable_combo("hint", tr("Hint for the imposters"))
        self.hint.editTextChanged.connect(lambda _t: self._changed())
        hint_column.addWidget(self.hint)
        self.no_hint = QCheckBox(tr("No hint"))
        self.no_hint.setObjectName("no-hint")
        self.no_hint.toggled.connect(self._no_hint_toggled)
        hint_column.addWidget(self.no_hint)
        column.addWidget(self.hint_box)

        self.alternate_box = QWidget()
        alt_column = QVBoxLayout(self.alternate_box)
        alt_column.setContentsMargins(0, 10, 0, 0)
        alt_column.setSpacing(8)
        alt_column.addWidget(label(tr("The imposters' word"), "subtitle"))
        alt_column.addWidget(label(tr("A similar word from the same topic."), "muted"))
        self.alternate = _editable_combo("alternate", tr("The imposters' word"))
        self.alternate.editTextChanged.connect(lambda _t: self._changed())
        alt_column.addWidget(self.alternate)
        column.addWidget(self.alternate_box)

        column.addSpacing(10)
        column.addWidget(label(tr("Category label (optional)"), "subtitle"))
        self.category = QLineEdit()
        self.category.setObjectName("category-label")
        self.category.setAccessibleName(tr("Category label"))
        self.category.setPlaceholderText(tr("Custom"))
        self.category.setMaxLength(CATEGORY_LABEL_MAX_LENGTH)
        self.category.textEdited.connect(lambda _t: self._changed())
        column.addWidget(self.category)

        self.issues = IssueList()
        column.addWidget(self.issues)
        column.addSpacing(10)
        self.start = button(tr("Start round"), "primary", on_click=self._start, name="start")
        column.addWidget(self.start)
        return panel

    # ------------------------------------------------------------------ lifecycle
    @override
    def on_enter(self, **kwargs: Any) -> None:
        self._back = str(kwargs.get("back", "lobby"))
        self._clear()
        self._show_panel(self.prompt)
        self.continue_button.setFocus()

    @override
    def on_leave(self) -> None:
        self._clear()

    @override
    def on_escape(self) -> None:
        self.window_.navigator.go(self._back)

    def _clear(self) -> None:
        """Forget everything typed (RP8)."""
        self._matches = ()
        self._accepted = None
        for widget in (self.word, self.category):
            widget.clear()
        for combo in (self.hint, self.alternate):
            combo.clear()
            combo.setEditText("")
        self.no_hint.setChecked(False)
        self.setter.clear()
        self.match_choice.clear()
        self.match_card.hide()
        self.issues.set_issues(())

    def _show_panel(self, panel: QWidget) -> None:
        """Show the prompt or the form."""
        for other in (self.prompt, self.form):
            other.setVisible(other is panel)

    def _open_form(self) -> None:
        context = self.services.custom_word_context()
        self._context = context
        self.setter.blockSignals(True)
        self.setter.clear()
        self.setter.addItem(tr("Choose who sets the word…"), None)
        for player in context.setters:
            self.setter.addItem(player.name, player.id)
        self.setter.addItem(tr("Someone who isn't playing"), SETTER_OUTSIDE)
        self.setter.setCurrentIndex(0)  # no preselection (§13.5)
        self.setter.blockSignals(False)
        fields = context.fields
        self.hint_box.setVisible(fields.hint is not FieldRequirement.HIDDEN)
        self.alternate_box.setVisible(fields.alternate is not FieldRequirement.HIDDEN)
        self._show_panel(self.form)
        self.setter.setFocus()
        self._changed()

    # ------------------------------------------------------------------ the form
    def spec(self) -> CustomWordSpec:
        """The custom word as currently entered."""
        context = self._context
        fields = context.fields if context is not None else None
        setter = self.setter.currentData()
        hint_on = fields is not None and fields.hint is not FieldRequirement.HIDDEN
        alt_on = fields is not None and fields.alternate is not FieldRequirement.HIDDEN
        no_hint = hint_on and self.no_hint.isChecked()
        return CustomWordSpec(
            setter=setter if isinstance(setter, str) else None,
            word=self.word.text(),
            hint=self.hint.currentText() if hint_on and not no_hint else None,
            no_hint=no_hint,
            alternate=self.alternate.currentText() if alt_on else None,
            category_label=self.category.text() or None,
            matched_entry_id=self._accepted.entry_id if self._accepted is not None else None,
        )

    def _changed(self) -> None:
        if self._context is None:
            return
        check = self.services.setup_check(self.spec())
        shown = [i for i in check.issues if i.severity is not Severity.INFO]
        self.issues.set_issues(shown, category_name=self.category_name)
        self.start.setEnabled(check.can_start)

    def _word_edited(self) -> None:
        self._accepted = None  # a different word no longer matches the accepted entry
        text = self.word.text()
        self._matches = self.services.match_custom_word(text) if text.strip() else ()
        self.match_choice.clear()
        for match in self._matches:
            self.match_choice.addItem(
                tr("{word} in {category}").format(word=match.word, category=match.category_name)
            )
        if self._matches:
            first = self._matches[0]
            if len(self._matches) == 1:
                self.match_text.setText(
                    tr(
                        "Found “{word}” in {category}: use its hints, related words and category?"
                    ).format(word=first.word, category=first.category_name)
                )
            else:
                self.match_text.setText(
                    tr(
                        "This word is in the word lists: pick one to use its hints, related "
                        "words and category."
                    )
                )
            self.match_choice.setVisible(len(self._matches) > 1)
        self.match_card.setVisible(bool(self._matches))
        self._changed()

    def _accept_match(self) -> None:
        index = self.match_choice.currentIndex() if len(self._matches) > 1 else 0
        if not 0 <= index < len(self._matches):
            return
        match = self._matches[index]
        self._accepted = match
        for combo, choices in ((self.hint, match.hints), (self.alternate, match.related)):
            combo.blockSignals(True)
            combo.clear()
            combo.addItems(list(choices))
            combo.setEditText(choices[0] if choices else "")
            combo.blockSignals(False)
        self.category.setText(match.category_name)
        self.match_card.hide()
        self._changed()

    def _no_hint_toggled(self, on: bool) -> None:
        self.hint.setEnabled(not on)
        self._changed()

    def _start(self) -> None:
        handoff, issues = self.services.start_round(self.spec())
        if handoff is None:
            self.issues.set_issues(issues, category_name=self.category_name)
            self.start.setEnabled(False)
            return
        self.window_.navigator.go("reveal")

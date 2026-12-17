"""Game configuration (screen 3). Every change is applied and saved immediately."""

from __future__ import annotations

from dataclasses import replace
from functools import partial
from typing import Any, override

from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QPushButton,
    QRadioButton,
    QWidget,
)

from imposter.app.views import ConfigView
from imposter.content.model import Difficulty
from imposter.core.config import (
    CategoryWeighting,
    GameConfig,
    OptionValue,
    Strategy,
    TimerConfig,
)
from imposter.core.modes.base import BoolOption, ChoiceOption, IntRangeOption, OptionDescriptor
from imposter.core.rules import TIMER_MAX_SECONDS, TIMER_MIN_SECONDS, TIMER_STEP_SECONDS
from imposter.ui.messages import (
    clock_text,
    difficulty_name,
    mode_description,
    mode_name,
    option_label,
    strategy_text,
    tr,
    weighting_text,
)
from imposter.ui.navigator import Screen
from imposter.ui.screens.fixes import quick_fixes
from imposter.ui.theme.tokens import SETTINGS_WIDTH
from imposter.ui.widgets.common import (
    IssueList,
    ModeCard,
    Page,
    Section,
    Stepper,
    button,
    clear_layout,
    label,
    restyle,
)

CHIP_COLUMNS = 2
_MODE_NOTES = {
    "hidden": "Hints don't apply in Hidden mode: the imposters get a similar word instead."
}


class GameOptionsScreen(Screen):
    """Mode, imposters, categories, word selection, mode options, cards, timer, advanced."""

    name = "game_options"

    def __init__(self, window: Any) -> None:
        super().__init__(window)
        self._view: ConfigView | None = None
        page = Page(self, scroll=True, width=SETTINGS_WIDTH)
        column = page.column
        header = QHBoxLayout()
        header.addWidget(label(tr("Game options"), "title"), 1)
        column.addLayout(header)

        mode = Section(tr("Mode"))
        modes = QHBoxLayout()
        modes.setSpacing(12)
        self.mode_group = QButtonGroup(self)
        self.mode_buttons: dict[str, QPushButton] = {}
        for info in self.services.config_view().modes:
            card = ModeCard(mode_name(info.id), mode_description(info.id))
            card.setObjectName(f"mode-{info.id}")
            card.clicked.connect(partial(self._set_mode, info.id))
            self.mode_group.addButton(card)
            self.mode_buttons[info.id] = card
            modes.addWidget(card)
        mode.body.addLayout(modes)
        # Options of every mode, under the modes they belong to (spec §13.4).
        self.options_box = QWidget()
        self.options_layout = QGridLayout(self.options_box)
        self.options_layout.setContentsMargins(0, 0, 0, 0)
        mode.body.addWidget(self.options_box)
        self.mode_note = label("", "muted", name="mode-note")
        mode.body.addWidget(self.mode_note)
        column.addWidget(mode)

        count = Section(tr("Imposters"))
        imposters = QHBoxLayout()
        imposters.setSpacing(16)
        self.imposters = Stepper("imposters")
        self.imposters.set_accessible_names(
            tr("Number of imposters"), tr("Fewer imposters"), tr("More imposters")
        )
        self.imposters.value_changed.connect(self._set_imposters)
        imposters.addWidget(self.imposters)
        self.imposter_info = label("", "muted", name="imposter-info")
        imposters.addWidget(self.imposter_info, 1)
        count.body.addLayout(imposters)
        column.addWidget(count)

        categories = Section(tr("Categories"))
        self.all_categories = QCheckBox(tr("All categories"))
        self.all_categories.setObjectName("all-categories")
        self.all_categories.toggled.connect(self._set_use_all)
        categories.body.addWidget(self.all_categories)
        self.chips_box = QWidget()
        self.chips = QGridLayout(self.chips_box)
        self.chips.setContentsMargins(0, 0, 0, 0)
        self.chips.setSpacing(8)
        categories.body.addWidget(self.chips_box)
        self.category_buttons: dict[str, QPushButton] = {}
        self.pool_note = label("", "muted", name="pool-note")
        categories.body.addWidget(self.pool_note)
        column.addWidget(categories)

        difficulty = Section(tr("Difficulty"))
        difficulties = QHBoxLayout()
        difficulties.setSpacing(8)
        self.difficulty_buttons: dict[Difficulty, QPushButton] = {}
        for level in Difficulty:
            chip = button(difficulty_name(level.value), "chip", name=f"difficulty-{level.value}")
            chip.setCheckable(True)
            chip.clicked.connect(lambda checked, d=level: self._set_difficulty(d, checked))
            self.difficulty_buttons[level] = chip
            difficulties.addWidget(chip)
        difficulties.addStretch(1)
        difficulty.body.addLayout(difficulties)
        column.addWidget(difficulty)

        words = Section(tr("Word selection"))
        self.weighting_group = QButtonGroup(self)
        self.weighting_buttons: dict[CategoryWeighting, QRadioButton] = {}
        for weighting in CategoryWeighting:
            name, explanation = weighting_text(weighting.value)
            radio = QRadioButton(name)
            radio.setObjectName(f"weighting-{weighting.value}")
            radio.toggled.connect(lambda on, w=weighting: self._set_weighting(w) if on else None)
            self.weighting_group.addButton(radio)
            self.weighting_buttons[weighting] = radio
            words.add_choice(radio, explanation)
        column.addWidget(words)

        cards = Section(tr("Cards"))
        self.show_category = QCheckBox(tr("Show the category on the cards"))
        self.show_category.setObjectName("show-category")
        self.show_category.toggled.connect(self._set_show_category)
        cards.body.addWidget(self.show_category)
        column.addWidget(cards)

        discussion = Section(tr("Discussion timer"))
        timer = QHBoxLayout()
        timer.setSpacing(16)
        self.timer_on = QCheckBox(tr("Use a timer"))
        self.timer_on.setObjectName("timer-on")
        self.timer_on.toggled.connect(self._set_timer_enabled)
        timer.addWidget(self.timer_on)
        self.timer_length = QComboBox()
        self.timer_length.setObjectName("timer-length")
        self.timer_length.setAccessibleName(tr("Timer length"))
        for seconds in range(TIMER_MIN_SECONDS, TIMER_MAX_SECONDS + 1, TIMER_STEP_SECONDS):
            self.timer_length.addItem(clock_text(seconds), seconds)
        self.timer_length.currentIndexChanged.connect(self._set_timer_length)
        timer.addWidget(self.timer_length)
        timer.addStretch(1)
        discussion.body.addLayout(timer)
        column.addWidget(discussion)

        choosing = Section(tr("Choosing the imposters"))
        self.strategy_group = QButtonGroup(self)
        self.strategy_buttons: dict[Strategy, QRadioButton] = {}
        for strategy in Strategy:
            name, explanation = strategy_text(strategy.value)
            radio = QRadioButton(name)
            radio.setObjectName(f"strategy-{strategy.value}")
            radio.toggled.connect(lambda on, s=strategy: self._set_strategy(s) if on else None)
            self.strategy_group.addButton(radio)
            self.strategy_buttons[strategy] = radio
            choosing.add_choice(radio, explanation)
        column.addWidget(choosing)
        column.addStretch(1)

        self.issues = IssueList()
        self.done = button(tr("Done"), "primary", on_click=self.on_escape, name="done")
        self.done.setMinimumWidth(240)
        page.add_footer(self.issues)
        page.footer.addWidget(self.done, 0, Qt.AlignmentFlag.AlignRight)

    # ------------------------------------------------------------------ lifecycle
    @override
    def on_enter(self, **kwargs: Any) -> None:
        self.refresh()
        self.done.setFocus()

    @override
    def on_escape(self) -> None:
        self.window_.navigator.go("lobby")

    # ------------------------------------------------------------------ rendering
    def refresh(self) -> None:
        """Show the stored configuration (signals blocked: rendering never saves)."""
        view = self.services.config_view()
        self._view = view
        config = view.config
        blockers = [QSignalBlocker(w) for w in self._inputs()]
        try:
            for mode_id, card in self.mode_buttons.items():
                card.setChecked(mode_id == config.mode)
            self.imposters.set_range(1, max(1, view.max_imposters))
            self.imposters.set_value(config.imposter_count)
            self.imposter_info.setText(
                tr("Maximum {m} · Recommended: {r}").format(
                    m=view.max_imposters, r=view.recommended_imposters
                )
                if view.participants >= 3
                else tr("Add players to see the maximum.")
            )
            self.all_categories.setChecked(config.categories.use_all)
            self._render_chips(view)
            for weighting, radio in self.weighting_buttons.items():
                radio.setChecked(config.weighting is weighting)
            for level, chip in self.difficulty_buttons.items():
                chip.setChecked(level in config.difficulties)
            self._render_mode_options(view)
            self.show_category.setChecked(config.show_category)
            self.timer_on.setChecked(config.timer.enabled)
            index = self.timer_length.findData(config.timer.seconds)
            self.timer_length.setCurrentIndex(max(0, index))
            self.timer_length.setEnabled(config.timer.enabled)
            for strategy, radio in self.strategy_buttons.items():
                radio.setChecked(config.selection.strategy is strategy)
        finally:
            del blockers
        self.issues.set_issues(
            view.issues,
            category_name=self.category_name,
            quick_fix=quick_fixes(self.services, self.refresh),
            include_info=True,
        )

    def _inputs(self) -> list[QWidget]:
        return [
            *self.mode_buttons.values(),
            self.all_categories,
            *self.category_buttons.values(),
            *self.weighting_buttons.values(),
            *self.difficulty_buttons.values(),
            self.show_category,
            self.timer_on,
            self.timer_length,
            *self.strategy_buttons.values(),
        ]

    def _render_chips(self, view: ConfigView) -> None:
        clear_layout(self.chips)
        self.category_buttons = {}
        use_all = view.config.categories.use_all
        empty = 0
        for index, pool in enumerate(view.pools):
            chip = button(
                f"{pool.name} · {pool.eligible}", "chip", name=f"category-{pool.category_id}"
            )
            chip.setCheckable(True)
            chip.setChecked(pool.enabled)
            chip.setEnabled(not use_all)
            chip.setAccessibleName(tr("{name}, {n} words").format(name=pool.name, n=pool.eligible))
            chip.setProperty("empty", pool.eligible == 0)
            if pool.eligible == 0:
                chip.setToolTip(tr("No words in this category fit these settings."))
                empty += pool.enabled
            restyle(chip)
            chip.clicked.connect(lambda checked, c=pool.category_id: self._set_category(c, checked))
            self.category_buttons[pool.category_id] = chip
            self.chips.addWidget(chip, index // CHIP_COLUMNS, index % CHIP_COLUMNS)
        total = view.total_eligible
        self.pool_note.setText(
            tr("{n} words available").format(n=total) if total != 1 else tr("1 word available")
        )
        self.chips_box.setVisible(bool(view.pools))

    def _render_mode_options(self, view: ConfigView) -> None:
        clear_layout(self.options_layout)
        config = view.config
        current = next((m for m in view.modes if m.id == config.mode), None)
        # Options of every mode are shown; those of other modes are disabled (spec §13.4).
        seen: set[str] = set()
        row = 0
        for info in sorted(view.modes, key=lambda m: m.id != config.mode):
            for descriptor in info.options:
                if descriptor.key in seen:
                    continue
                seen.add(descriptor.key)
                active = current is not None and descriptor in current.options
                stored = config.options_for(info.id).get(descriptor.key, descriptor.default)
                widget = self._option_widget(info.id, descriptor, stored, active)
                self.options_layout.addWidget(widget, row, 0)
                row += 1
        note = _MODE_NOTES.get(config.mode, "")
        self.mode_note.setText(tr(note) if note else "")
        self.mode_note.setVisible(bool(note))
        self.options_box.setVisible(row > 0)

    def _option_widget(
        self, mode_id: str, descriptor: OptionDescriptor, value: OptionValue, active: bool
    ) -> QWidget:
        text = option_label(mode_id, descriptor.key)
        widget: QWidget
        match descriptor:
            case BoolOption():
                box = QCheckBox(text)
                box.setChecked(value is True and active)
                box.toggled.connect(lambda on: self._set_option(mode_id, descriptor.key, on))
                widget = box
            case ChoiceOption(choices=choices):
                combo = QComboBox()
                combo.setAccessibleName(text)
                for choice in choices:
                    combo.addItem(tr(choice), choice)
                combo.setCurrentIndex(max(0, combo.findData(value)))
                combo.currentIndexChanged.connect(
                    lambda _i: self._set_option(mode_id, descriptor.key, str(combo.currentData()))
                )
                widget = combo
            case IntRangeOption(minimum=lo, maximum=hi, step=step):
                stepper = Stepper(f"option-{descriptor.key}", step)
                stepper.set_accessible_names(text, tr("Less"), tr("More"))
                stepper.set_range(lo, hi)
                stepper.set_value(value if isinstance(value, int) else descriptor.default)
                stepper.value_changed.connect(
                    lambda v: self._set_option(mode_id, descriptor.key, v)
                )
                widget = stepper
        widget.setObjectName(f"option-{descriptor.key}")
        widget.setEnabled(active)
        return widget

    # ------------------------------------------------------------------ changes
    def _apply(self, config: GameConfig) -> None:
        self.services.update_config(config)
        self.refresh()

    @property
    def config(self) -> GameConfig:
        """The stored configuration."""
        return self.services.config

    def _set_mode(self, mode_id: str) -> None:
        self._apply(replace(self.config, mode=mode_id))

    def _set_imposters(self, count: int) -> None:
        self._apply(replace(self.config, imposter_count=count))

    def _set_use_all(self, on: bool) -> None:
        categories = self.config.categories
        selected = categories.selected
        if not on and not selected:
            selected = self.services.catalog.category_ids  # start from "everything on"
        self._apply(
            replace(
                self.config, categories=replace(categories, use_all=on, selected=tuple(selected))
            )
        )

    def _set_category(self, category_id: str, on: bool) -> None:
        categories = self.config.categories
        chosen = [c for c in categories.selected if c != category_id]
        if on:
            chosen.append(category_id)
        order = {cid: i for i, cid in enumerate(self.services.catalog.category_ids)}
        chosen.sort(key=lambda c: order.get(c, len(order)))
        self._apply(replace(self.config, categories=replace(categories, selected=tuple(chosen))))

    def _set_weighting(self, weighting: CategoryWeighting) -> None:
        self._apply(replace(self.config, weighting=weighting))

    def _set_difficulty(self, level: Difficulty, on: bool) -> None:
        levels = set(self.config.difficulties)
        if on:
            levels.add(level)
        else:
            levels.discard(level)
        self._apply(replace(self.config, difficulties=frozenset(levels)))

    def _set_option(self, mode_id: str, key: str, value: OptionValue) -> None:
        self._apply(self.config.with_mode_option(mode_id, key, value))

    def _set_show_category(self, on: bool) -> None:
        self._apply(replace(self.config, show_category=on))

    def _set_timer_enabled(self, on: bool) -> None:
        self._apply(replace(self.config, timer=replace(self.config.timer, enabled=on)))

    def _set_timer_length(self, index: int) -> None:
        seconds = self.timer_length.itemData(index)
        if isinstance(seconds, int):
            timer: TimerConfig = replace(self.config.timer, seconds=seconds)
            self._apply(replace(self.config, timer=timer))

    def _set_strategy(self, strategy: Strategy) -> None:
        selection = replace(self.config.selection, strategy=strategy)
        self._apply(replace(self.config, selection=selection))

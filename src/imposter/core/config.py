"""Game configuration values (spec §3.2, §10.5).

``GameConfig`` is a frozen, self-contained snapshot: a round copies it at deal time, so
editing settings mid-round cannot affect the round, and a saved preset (Later) is simply a
named ``GameConfig``. Validation against the roster, catalog and mode lives in
:mod:`imposter.core.validation`.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from enum import StrEnum
from types import MappingProxyType

from imposter.content.catalog import ContentCatalog
from imposter.content.model import ALL_DIFFICULTIES, Difficulty
from imposter.core.rules import TIMER_DEFAULT_SECONDS

type OptionValue = bool | int | str
"""Value of a declarative mode option."""

type ModeOptions = Mapping[str, Mapping[str, OptionValue]]
"""Options per mode ID, kept separately so switching modes never loses another's options."""


class Strategy(StrEnum):
    """Imposter-selection strategy (spec §11.5)."""

    BALANCED = "balanced"
    RANDOM = "random"


class CategoryWeighting(StrEnum):
    """How the category of a database round is chosen (spec §12.3, D-19)."""

    EQUAL_CATEGORY = "equal_category"
    """Uniform over the active categories."""
    EQUAL_WORD = "equal_word"
    """In proportion to each active category's eligible pool size."""


@dataclass(frozen=True, slots=True)
class SelectionParams:
    """Parameters of the Balanced weight formula (spec §11.3)."""

    penalty: float
    decay: float
    min_weight: float


BALANCED_PARAMS = SelectionParams(penalty=0.50, decay=0.60, min_weight=0.15)
"""The Balanced preset (D-16)."""

PARAM_RANGES: Mapping[str, tuple[float, float]] = MappingProxyType(
    {"penalty": (0.0, 0.9), "decay": (0.0, 0.95), "min_weight": (0.05, 1.0)}
)
"""Allowed ranges for the advanced values in ``settings.json`` (spec §10.5)."""


@dataclass(frozen=True, slots=True)
class SelectionConfig:
    """Strategy plus the (advanced) Balanced parameters."""

    strategy: Strategy = Strategy.BALANCED
    params: SelectionParams = BALANCED_PARAMS

    def effective_params(self) -> SelectionParams | None:
        """Balanced parameters, or ``None`` for the Random strategy (all weights 1)."""
        return self.params if self.strategy is Strategy.BALANCED else None


@dataclass(frozen=True, slots=True)
class CategorySelection:
    """Enabled categories.

    ``use_all`` means every loaded category, including ones added by future content updates.
    Otherwise exactly ``selected``, with unknown IDs ignored (spec §10.5).
    """

    use_all: bool = True
    selected: tuple[str, ...] = ()

    def enabled_ids(self, catalog: ContentCatalog) -> tuple[str, ...]:
        """Enabled category IDs that exist in the catalog, in catalog order."""
        if self.use_all:
            return catalog.category_ids
        chosen = set(self.selected)
        return tuple(cid for cid in catalog.category_ids if cid in chosen)


@dataclass(frozen=True, slots=True)
class TimerConfig:
    """Optional discussion timer."""

    enabled: bool = False
    seconds: int = TIMER_DEFAULT_SECONDS


def _default_mode_options() -> ModeOptions:
    return freeze_mode_options({"classic": {"hints": False}, "hidden": {}})


@dataclass(frozen=True, slots=True)
class GameConfig:
    """Everything that defines how the next round is played."""

    mode: str = "classic"
    imposter_count: int = 1
    selection: SelectionConfig = SelectionConfig()
    categories: CategorySelection = CategorySelection()
    weighting: CategoryWeighting = CategoryWeighting.EQUAL_CATEGORY
    difficulties: frozenset[Difficulty] = ALL_DIFFICULTIES
    show_category: bool = True
    mode_options: ModeOptions = field(default_factory=_default_mode_options)
    timer: TimerConfig = TimerConfig()

    def options_for(self, mode_id: str) -> Mapping[str, OptionValue]:
        """The stored options of one mode (possibly empty)."""
        return self.mode_options.get(mode_id, MappingProxyType({}))

    def with_mode_option(self, mode_id: str, key: str, value: OptionValue) -> GameConfig:
        """Return a copy with one mode option changed."""
        options = {m: dict(o) for m, o in self.mode_options.items()}
        options.setdefault(mode_id, {})[key] = value
        return replace(self, mode_options=freeze_mode_options(options))


def freeze_mode_options(options: Mapping[str, Mapping[str, OptionValue]]) -> ModeOptions:
    """Return a read-only deep copy of per-mode options."""
    return MappingProxyType(
        {mode: MappingProxyType(dict(values)) for mode, values in sorted(options.items())}
    )

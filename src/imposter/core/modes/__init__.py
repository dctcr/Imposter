"""Game modes and their explicit registry (spec §13.1: no dynamic plugin discovery)."""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType

from imposter.core.modes.base import GameMode
from imposter.core.modes.classic import ClassicMode
from imposter.core.modes.hidden import HiddenMode

MODES: Mapping[str, GameMode] = MappingProxyType({"classic": ClassicMode(), "hidden": HiddenMode()})
"""Every available mode by ID, in display order."""

DEFAULT_MODE_ID = "classic"


def get_mode(mode_id: str) -> GameMode | None:
    """Return the mode with this ID, or ``None``."""
    return MODES.get(mode_id)

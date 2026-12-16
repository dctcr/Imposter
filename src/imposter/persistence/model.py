"""Persisted value types that are not game rules: app preferences and the settings file."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

from imposter.core.config import GameConfig
from imposter.core.selection import SelectionHistory
from imposter.core.wordbag import WordHistory

WINDOW_DEFAULT_WIDTH = 1100
WINDOW_DEFAULT_HEIGHT = 760
WINDOW_MIN_WIDTH = 720
WINDOW_MIN_HEIGHT = 540
WINDOW_MAX_DIMENSION = 16384


class Theme(StrEnum):
    """Color scheme preference (FR-A2)."""

    SYSTEM = "system"
    LIGHT = "light"
    DARK = "dark"


@dataclass(frozen=True, slots=True)
class WindowState:
    """Last window geometry (restored at startup)."""

    width: int = WINDOW_DEFAULT_WIDTH
    height: int = WINDOW_DEFAULT_HEIGHT
    maximized: bool = False
    fullscreen: bool = False


@dataclass(frozen=True, slots=True)
class AppPreferences:
    """Appearance and window preferences (``settings.json`` → ``app``)."""

    theme: Theme = Theme.SYSTEM
    reduced_motion: bool = False
    window: WindowState = WindowState()


@dataclass(frozen=True, slots=True)
class Settings:
    """Everything in ``settings.json``."""

    app: AppPreferences = AppPreferences()
    game: GameConfig = field(default_factory=GameConfig)


@dataclass(slots=True)
class HistoryState:
    """Everything in ``history.json``: the containers the game session updates in place."""

    selection: SelectionHistory = field(default_factory=SelectionHistory)
    words: WordHistory = field(default_factory=WordHistory)

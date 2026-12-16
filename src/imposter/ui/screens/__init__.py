"""The screens of spec §14.5."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from imposter.ui.navigator import Screen
    from imposter.ui.window import MainWindow


def build_screens(window: MainWindow) -> list[Screen]:
    """Create every screen for a window."""
    from imposter.ui.screens.custom_word import CustomWordScreen
    from imposter.ui.screens.discussion import DiscussionScreen
    from imposter.ui.screens.game_options import GameOptionsScreen
    from imposter.ui.screens.how_to_play import HowToPlayScreen
    from imposter.ui.screens.lobby import LobbyScreen
    from imposter.ui.screens.main_menu import MainMenuScreen
    from imposter.ui.screens.results import ResultsScreen
    from imposter.ui.screens.reveal import RevealScreen
    from imposter.ui.screens.settings import SettingsScreen

    return [
        cls(window)
        for cls in (
            MainMenuScreen,
            LobbyScreen,
            GameOptionsScreen,
            CustomWordScreen,
            RevealScreen,
            DiscussionScreen,
            ResultsScreen,
            SettingsScreen,
            HowToPlayScreen,
        )
    ]

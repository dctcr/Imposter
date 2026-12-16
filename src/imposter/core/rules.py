"""Game limits and constants (spec §13.2, §15.1, D-14, D-15).

Limits are code constants, not user settings.
"""

from __future__ import annotations

MIN_PLAYERS = 3
"""Fewest participants in a round."""
MAX_PLAYERS = 20
"""Most participants in a round, and most active players in the roster."""
MAX_ROSTER = 50
"""Most players in the roster, including those sitting out."""
NAME_MAX_LENGTH = 20
"""Player names are 1 to 20 characters (code points) after cleanup."""

CUSTOM_TEXT_MAX_LENGTH = 40
"""Custom secret words, hints and alternate words are 1 to 40 characters."""
CATEGORY_LABEL_MAX_LENGTH = 30
"""Optional custom-round category label."""
DEFAULT_CUSTOM_CATEGORY_LABEL = "Custom"
"""Category shown for custom rounds without a label (content-language data, like names)."""

HISTORY_WINDOW = 20
"""Committed rounds kept for imposter selection (spec §11.2)."""
SMALL_POOL_THRESHOLD = 10
"""Pools below this size cycle often (C03)."""
POOL_RESET_CARRY_OVER = 3
"""Most recent exposures kept across a pool-scoped reset (spec §12.3)."""

TIMER_MIN_SECONDS = 30
TIMER_MAX_SECONDS = 900
TIMER_STEP_SECONDS = 30
TIMER_DEFAULT_SECONDS = 180

AVATAR_PALETTE_SIZE = 12


def max_imposters(players: int) -> int:
    """Largest allowed imposter count: imposters are a strict minority, ⌊(N−1)/2⌋."""
    return max(0, (players - 1) // 2)


def recommended_imposters(players: int) -> int:
    """Non-binding recommendation: 1 for 3–7 players, 2 for 8–12, 3 for 13–20."""
    if players <= 7:
        return 1
    if players <= 12:
        return 2
    return 3


def is_valid_timer_seconds(seconds: int) -> bool:
    """Whether a discussion-timer duration is in range and on a 30-second step."""
    return TIMER_MIN_SECONDS <= seconds <= TIMER_MAX_SECONDS and seconds % TIMER_STEP_SECONDS == 0

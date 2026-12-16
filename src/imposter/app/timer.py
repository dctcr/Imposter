"""``DiscussionTimer``: an optional countdown for the discussion (FR-C9).

Time comes from an injected monotonic clock, so tests are instant and exact; the UI polls
``remaining()`` from a Qt timer.
"""

from __future__ import annotations

import time
from collections.abc import Callable


class DiscussionTimer:
    """Start, pause, resume and reset a countdown."""

    def __init__(self, seconds: int, clock: Callable[[], float] = time.monotonic) -> None:
        if seconds <= 0:
            raise ValueError("the timer needs a positive duration")
        self._duration = float(seconds)
        self._clock = clock
        self._elapsed = 0.0
        self._started_at: float | None = None

    @property
    def duration(self) -> float:
        """The full duration in seconds."""
        return self._duration

    @property
    def running(self) -> bool:
        """Whether the countdown is running."""
        return self._started_at is not None and not self.expired

    @property
    def expired(self) -> bool:
        """Whether the time is up."""
        return self.remaining() <= 0.0

    def elapsed(self) -> float:
        """Seconds counted so far (at most the duration)."""
        running = 0.0 if self._started_at is None else self._clock() - self._started_at
        return min(self._duration, self._elapsed + running)

    def remaining(self) -> float:
        """Seconds left (never negative)."""
        return max(0.0, self._duration - self.elapsed())

    def start(self) -> None:
        """Start or resume; no effect while running or once expired."""
        if self._started_at is None and self.remaining() > 0.0:
            self._started_at = self._clock()

    resume = start

    def pause(self) -> None:
        """Pause; no effect unless running."""
        if self._started_at is not None:
            self._elapsed = self.elapsed()
            self._started_at = None

    def reset(self) -> None:
        """Back to the full duration, paused."""
        self._elapsed = 0.0
        self._started_at = None

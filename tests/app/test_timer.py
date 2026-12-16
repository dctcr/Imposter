"""Discussion timer with an injected monotonic clock (FR-C9)."""

from __future__ import annotations

import pytest

from imposter.app.timer import DiscussionTimer
from tests.conftest import FakeMonotonic


def test_countdown_pause_resume_reset(fake_monotonic: FakeMonotonic) -> None:
    timer = DiscussionTimer(180, clock=fake_monotonic)
    assert timer.remaining() == 180 and not timer.running
    timer.start()
    fake_monotonic.advance(30)
    assert timer.remaining() == 150 and timer.running
    timer.pause()
    fake_monotonic.advance(100)
    assert timer.remaining() == 150 and not timer.running
    timer.resume()
    fake_monotonic.advance(10)
    assert timer.elapsed() == 40
    timer.reset()
    assert timer.remaining() == 180 and not timer.running


def test_expiry_is_clamped(fake_monotonic: FakeMonotonic) -> None:
    timer = DiscussionTimer(30, clock=fake_monotonic)
    timer.start()
    fake_monotonic.advance(45)
    assert timer.remaining() == 0 and timer.expired and not timer.running
    timer.start()  # no effect once expired
    assert timer.remaining() == 0


def test_double_start_does_not_restart(fake_monotonic: FakeMonotonic) -> None:
    timer = DiscussionTimer(60, clock=fake_monotonic)
    timer.start()
    fake_monotonic.advance(20)
    timer.start()
    assert timer.remaining() == 40


def test_rejects_non_positive_duration() -> None:
    with pytest.raises(ValueError):
        DiscussionTimer(0)

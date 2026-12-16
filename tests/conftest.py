"""Shared fixtures: seeded RNGs, fake clocks, sequential IDs, data dirs and content."""

from __future__ import annotations

import os
import random
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

# GUI tests run offscreen (spec §16.4); set before anything imports Qt.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from imposter.content.catalog import ContentCatalog
from imposter.content.load import ContentRoot, LoadResult, load_content
from imposter.content.model import Source
from imposter.shared.ids import SequentialIds

FIXTURES = Path(__file__).parent / "fixtures"
CONTENT_FIXTURES = FIXTURES / "content"
VALID_CONTENT = CONTENT_FIXTURES / "valid"
RULE_FIXTURES = CONTENT_FIXTURES / "rules"


class FakeMonotonic:
    """A manually advanced monotonic clock."""

    def __init__(self, start: float = 1000.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class FakeWallClock:
    """A manually advanced UTC wall clock."""

    def __init__(self) -> None:
        self.now = datetime(2026, 12, 15, 20, 0, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        self.now += timedelta(minutes=5)
        return self.now


@pytest.fixture
def rng() -> Callable[[int], random.Random]:
    """Factory for seeded RNGs: ``rng(42)``."""
    return random.Random


@pytest.fixture
def seq_ids() -> SequentialIds:
    return SequentialIds()


@pytest.fixture
def fake_monotonic() -> FakeMonotonic:
    return FakeMonotonic()


@pytest.fixture
def wall_clock() -> FakeWallClock:
    return FakeWallClock()


@pytest.fixture
def data_dir(tmp_path: Path) -> Path:
    path = tmp_path / "data"
    path.mkdir()
    return path


def load_valid() -> LoadResult:
    return load_content([ContentRoot(VALID_CONTENT, Source.BUNDLED, "bundled")])


@pytest.fixture
def valid_catalog() -> ContentCatalog:
    """The small, issue-free fixture catalog (fruit: 6 words, tools: 4 words)."""
    return load_valid().catalog
